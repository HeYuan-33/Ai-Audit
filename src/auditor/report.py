"""人类可读审计报告生成（Markdown）。

把结构化的 MergedFinding 列表渲染成一份专业的审计报告：
概览统计 + 按严重度分组的详细条目（含位置、来源、SWC、推理、修复建议）。
这既是给用户看的产物，也是前端展示的内容来源。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from html import escape
import re

from .merge import MergedFinding
from .taxonomy import display_name

_SEV_ORDER = ["critical", "high", "medium", "low", "informational", "optimization"]
_SEV_LABEL = {
    "critical": "🔴 严重 (Critical)",
    "high": "🟠 高危 (High)",
    "medium": "🟡 中危 (Medium)",
    "low": "🔵 低危 (Low)",
    "informational": "⚪ 提示 (Informational)",
    "optimization": "🟢 优化 (Optimization)",
}


def _text(value: str) -> str:
    return re.sub(r"([\\\x60*_\[\]|~])", r"\\\1", escape(" ".join(value.splitlines()), quote=False))


def _code(snippet: str) -> str:
    return "\n" + "\n".join(f"    {line}" for line in snippet.splitlines()) + "\n"


def render_markdown(
    contract: str,
    findings: list[MergedFinding],
    tools_run: list[str] | None = None,
    *,
    notes: list[str] | None = None,
    status: str | None = None,
    files: list[dict] | None = None,
) -> str:
    tools_run = tools_run or []
    status = status or ("completed" if "slither" in tools_run else "failed")
    label = {"completed": "已完成", "partial": "部分完成", "failed": "未完成"}[status]
    counts = Counter(f.severity.value for f in findings)
    lines = [
        "# 智能合约审计报告\n",
        f"- **审计对象** {_text(contract)}",
        f"- **生成时间** {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %z}",
        f"- **静态分析** {label}",
        f"- **实际运行工具** {', '.join(tools_run) or '无'}",
        f"- **警告总数** {len(findings)}（含提示和优化）\n",
    ]
    if status != "completed":
        lines.append("> 此报告仅包含已完成文件的结果，不能据此判断整个项目。\n")
    if files:
        completed = sum(item["status"] == "completed" for item in files)
        lines.append(f"- **文件完成率** {completed}/{len(files)}（{completed / len(files):.1%}），"
                     f"未完成 {len(files) - completed} 个文件。\n")
    if notes:
        lines.extend(f"- {_text(note)}" for note in notes)
        lines.append("")
    if files:
        lines.extend(["## 文件覆盖情况\n", "| 文件 | 目标 solc | 静态分析 | 模型 | 知识库 | 未完成原因 |",
                      "|---|---|---|---|---|---|"])
        for item in files:
            done = "完成" if item["status"] == "completed" else "未完成"
            lines.append(f"| {_text(item['path'])} | {item.get('solc', '—')} | {done} | "
                         f"{'是' if item['llm_used'] else '否'} | {'是' if item['rag_used'] else '否'} | "
                         f"{_text(item.get('reason') or '—')} |")
        lines.append("")
    if not findings:
        lines.append("本次分析范围内没有警告。" if status == "completed" else "审计不完整，无法给出整体结论。")
        return "\n".join(lines)
    lines.extend(["## 严重度分布\n", "| 严重度 | 数量 |", "|---|---:|"])
    lines.extend(f"| {_SEV_LABEL[key]} | {counts[key]} |" for key in _SEV_ORDER)
    lines.append("\n## 详细发现\n")
    confidence = {"high": "高", "medium": "中", "low": "低"}
    verdict = {"valid": "支持原警告", "uncertain": "证据不足", "false_positive": "疑似误报，需人工确认"}
    for i, f in enumerate(sorted(findings, key=lambda item: item.severity.rank), 1):
        lines.extend([
            f"### {i}. {_text(f.title)}\n",
            f"- **严重度** {_SEV_LABEL[f.severity.value]}",
            f"- **类别** {_text(display_name(f.vulnerability_type))}",
            f"- **位置** {_text(f.location_ref)}",
            f"- **来源** {', '.join(f.sources)}",
            f"- **置信度** {confidence[f.confidence.value]}",
        ])
        if f.swc_id:
            lines.append(f"- **SWC** {_text(f.swc_id)}")
        summary = f.summary or f"{display_name(f.vulnerability_type)} · {f.location_ref}"
        lines.extend([
            f"\n**总结** {_text(summary)}\n",
            f"**描述** {_text(f.description or '暂无详细描述。')}\n",
            f"**影响** {_text(f.impact or '报告未单独说明影响，待复核。')}\n",
        ])
        if f.evidence:
            lines.extend(["**引用源码**", _code(f.evidence)])
        if f.review:
            lines.extend([f"**模型复核 · {verdict[f.review.verdict]}** {_text(f.review.reasoning)}",
                          _code(f.review.evidence)])
        advice = f.recommendation or "尚无专项建议，请结合实际业务约束核对该警告及规则说明。"
        lines.append(f"**修复建议** {_text(advice)}\n")
        for ref in f.references:
            if re.fullmatch(r"https?://[^\s<>]+", ref):
                lines.append(f"- 参考资料 <{ref}>")
        lines.append("")
    return "\n".join(lines)
