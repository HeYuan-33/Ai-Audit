"""审计总流水线：串联静态分析 + 深度智能分析。

这是整个平台的顶层入口，CLI 和 API 都调它：

    合约 ──► 静态分析工具(Slither...) ──► 确定性 findings
                                         │（当锚点）
                                         ▼
           深度智能分析(RAG + 行约束) ──► 补充 findings
                                         │
                   全部 findings ──► 去重合并 ──► 报告

深度智能分析是**可选增量**：没配密钥或没装依赖时，自动退化为纯静态分析，
整体不失败 —— 呼应“静态分析兜底、智能分析只做补充”的设计原则。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .engine import AuditEngine
from .llm_analyzer import LLMAnalyzer, ModelOutput
from .config import load_llm_config
from .merge import MergedFinding, merge_findings


@dataclass
class AuditReport:
    contract_path: str
    findings: list[MergedFinding]
    tools_run: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)
    llm_used: bool = False
    rag_used: bool = False
    notes: list[str] = field(default_factory=list)


def _failure_note(error: str, filename: str) -> str:
    """仅返回已识别的错误类别与安全位置。原始异常可能含路径、堆栈和源码。"""
    position = re.search(
        r"--> (?:\./)?" + re.escape(filename) + r":(\d{1,8}):(\d{1,8}):", error
    )
    where = f"第 {position[1]} 行，第 {position[2]} 列 · " if position else ""
    missing = re.findall(r'Source "([^"\r\n]{1,512})" not found', error)
    if missing:
        names = [re.split(r"[/\\]", path)[-1] for path in missing]
        names = list(dict.fromkeys(n for n in names if re.fullmatch(r"[\w.-]{1,100}\.sol", n)))
        label = "、".join(names[:3])
        return where + (f"编译器未能读取导入文件 {label}。" if label else "编译器未能读取导入文件。")
    if "requires different compiler version" in error.lower():
        return where + "源码声明的版本与当前编译器不兼容。"
    if "timed out after" in error:
        return "工具运行超时。"
    if "Stack too deep" in error:
        return where + "编译器报告栈深度超限。"
    if "ParserError" in error or "Error: Expected" in error:
        return where + "编译器无法解析此处的语法。"
    if "Undeclared identifier" in error:
        return where + "使用了未声明的标识符。"
    if "TypeError:" in error and position:
        return where + "编译器报告类型错误。"
    if "InvalidCompilation" in error or position:
        return where + "编译失败，无法进一步确定原因。"
    return "工具未返回有效结果，原因尚未确定。"


def audit(
    contract_path: str,
    solc_version: str | None = None,
    use_llm: bool = False,
    use_rag: bool = True,
    llm_comprehensive: bool = False,
    slither_only: bool = False,
) -> AuditReport:
    # --- 静态分析核心 ---
    engine = AuditEngine.default(solc_version=solc_version, slither_only=slither_only)
    scan = engine.scan(contract_path)
    report = AuditReport(contract_path, scan.findings, scan.tools_run, scan.tools_skipped)
    for tool, error in scan.errors.items():
        report.notes.append(f"{tool} 未完成 · {_failure_note(error, Path(contract_path).name)}")
    if "slither" in scan.tools_skipped:
        report.notes.append("未找到 Slither，静态分析未完成。")

    if not use_llm or "slither" not in scan.tools_run:
        return report

    try:
        output = _run_llm(contract_path, scan.findings, use_rag, llm_comprehensive)
    except (ValueError, TypeError):
        report.notes.append("模型配置或返回内容未通过校验，已保留静态结果。")
        return report
    except Exception:
        report.notes.append("模型服务调用失败，已保留静态结果。请检查网络和服务配置。")
        return report
    if output is None:
        report.notes.append("未配置模型服务，本次仅使用静态分析。")
        return report

    report.llm_used = True
    report.rag_used = output.rag_used
    report.tools_run = [*scan.tools_run, "llm"]
    if use_rag and not output.rag_used:
        report.notes.append("本次未取得知识库参考条目，模型仅使用源码和静态结果。")
    originals = [f for group in scan.findings for f in group.findings]
    reviews = {scan.findings[i].findings[0].fingerprint: review for i, review in output.reviews.items()}
    report.findings = merge_findings(originals + output.findings)
    for group in report.findings:
        group.review = reviews.get(group.findings[0].fingerprint)
    added = len(report.findings) - len(scan.findings)
    disputed = sum(r.verdict == "false_positive" for r in reviews.values())
    report.notes.append(
        f"已复核 {len(reviews)}/{len(scan.findings)} 条静态警告，合并后新增 {added} 条。"
        f"疑似误报 {disputed} 条，保留原警告供人工确认。"
    )
    if output.rejected:
        report.notes.append(f"另有 {output.rejected} 条模型输出因格式或证据不符未采纳。")
    return report


def _run_llm(path: str, anchors: list[MergedFinding], use_rag: bool,
             comprehensive: bool) -> ModelOutput | None:
    config = load_llm_config()
    if not config.is_ready:
        return None
    retriever = None
    if use_rag:
        try:
            from .rag import SwcRetriever

            retriever = SwcRetriever()
            retriever.build_index()
        except Exception:
            retriever = None

    source = Path(path).read_text(encoding="utf-8-sig")
    analyzer = LLMAnalyzer(config=config, retriever=retriever, comprehensive=comprehensive)
    return analyzer.analyze_with_review(path, source, anchors)
