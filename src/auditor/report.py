"""人类可读审计报告生成（Markdown）。

把结构化的 MergedFinding 列表渲染成一份专业的审计报告：
概览统计 + 按严重度分组的详细条目（含位置、来源、SWC、推理、修复建议）。
这既是给用户看的产物，也是前端展示的内容来源。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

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


def render_markdown(
    contract: str,
    findings: list[MergedFinding],
    tools_run: list[str] | None = None,
) -> str:
    tools_run = tools_run or []
    counts = Counter(f.severity.value for f in findings)
    lines: list[str] = []

    lines.append(f"# 智能合约审计报告\n")
    lines.append(f"- **合约**：`{contract}`")
    lines.append(f"- **时间**：{datetime.now():%Y-%m-%d %H:%M}")
    lines.append(f"- **分析引擎**：{', '.join(tools_run) if tools_run else '—'}")
    lines.append(f"- **发现总数**：{len(findings)}\n")

    # 概览表
    lines.append("## 概览\n")
    lines.append("| 严重度 | 数量 |")
    lines.append("|--------|------|")
    for sev in _SEV_ORDER:
        if counts.get(sev):
            lines.append(f"| {_SEV_LABEL[sev]} | {counts[sev]} |")
    lines.append("")

    if not findings:
        lines.append("✅ 未发现问题。\n")
        return "\n".join(lines)

    # 详细条目，按严重度分组
    lines.append("## 详细发现\n")
    idx = 0
    for sev in _SEV_ORDER:
        group = [f for f in findings if f.severity.value == sev]
        if not group:
            continue
        lines.append(f"### {_SEV_LABEL[sev]}\n")
        for f in group:
            idx += 1
            confirmed = "（多工具确认 ✓）" if f.cross_confirmed else ""
            lines.append(f"#### {idx}. {f.title}{confirmed}\n")
            lines.append(f"- **类别**：{display_name(f.vulnerability_type)}")
            lines.append(f"- **位置**：`{f.location_ref}`")
            if f.swc_id:
                lines.append(f"- **SWC**：{f.swc_id}")
            lines.append(f"- **来源**：{', '.join(f.sources)}")
            if f.description:
                desc = f.description.strip()
                lines.append(f"\n{desc}\n")
    return "\n".join(lines)
