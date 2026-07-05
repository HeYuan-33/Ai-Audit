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

from dataclasses import dataclass, field
from pathlib import Path

from .engine import AuditEngine
from .finding import Finding
from .merge import MergedFinding, merge_findings


@dataclass
class AuditReport:
    contract_path: str
    findings: list[MergedFinding]
    tools_run: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)
    llm_used: bool = False
    notes: list[str] = field(default_factory=list)


def audit(
    contract_path: str,
    solc_version: str | None = None,
    use_llm: bool = False,
    use_rag: bool = True,
    llm_comprehensive: bool = False,
) -> AuditReport:
    # --- 静态分析核心 ---
    engine = AuditEngine.default(solc_version=solc_version)
    scan = engine.scan(contract_path)
    notes: list[str] = [f"{t}: {e.splitlines()[0]}" for t, e in scan.errors.items()]

    # 合并前先把确定性 finding 摊平（merge 返回的是 MergedFinding，含原始明细）
    all_findings: list[Finding] = [f for m in scan.findings for f in m.findings]
    llm_used = False

    # --- 深度智能分析（可选） ---
    if use_llm:
        llm_findings, note = _run_llm(
            contract_path, scan.findings, use_rag=use_rag, comprehensive=llm_comprehensive
        )
        if note:
            notes.append(note)
        if llm_findings:
            all_findings.extend(llm_findings)
            llm_used = True

    return AuditReport(
        contract_path=contract_path,
        findings=merge_findings(all_findings),
        tools_run=scan.tools_run + (["llm"] if llm_used else []),
        tools_skipped=scan.tools_skipped,
        llm_used=llm_used,
        notes=notes,
    )


def _run_llm(
    contract_path: str,
    anchors: list[MergedFinding],
    use_rag: bool = True,
    comprehensive: bool = False,
) -> tuple[list[Finding], str]:
    """跑 LLM 层；任何缺失/失败都优雅降级为空结果 + 一条说明。"""
    try:
        from .config import load_llm_config
        from .llm_analyzer import LLMAnalyzer
    except ImportError:
        return [], "LLM 依赖未安装（pip install openai），已跳过 LLM 层。"

    config = load_llm_config()
    if not config.is_ready:
        return [], "未配置 LLM API key（复制 .env.example 为 .env 填入），已跳过 LLM 层。"

    # RAG 检索器可选：use_rag=True 且装了 chromadb 且有 SWC 知识库才启用
    retriever = None
    if use_rag:
        try:
            from .rag import SwcRetriever

            retriever = SwcRetriever()
            retriever.build_index()
        except Exception:  # RAG 不可用不影响 LLM 主流程
            pass

    try:
        source = Path(contract_path).read_text(encoding="utf-8", errors="replace")
        analyzer = LLMAnalyzer(config=config, retriever=retriever, comprehensive=comprehensive)
        findings = analyzer.analyze(contract_path, source, anchors)
        rag_note = "（含 RAG）" if retriever else "（无 RAG）"
        return findings, f"LLM 层已运行{rag_note}，新增 {len(findings)} 条候选。"
    except Exception as exc:
        return [], f"LLM 层出错，已降级为纯确定性结果：{exc}"
