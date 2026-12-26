"""命令行入口。

用法：
    python -m auditor.cli scan path/to/Contract.sol
    python -m auditor.cli scan path/to/Contract.sol --json report.json
    python -m auditor.cli scan path/to/Contract.sol --solc 0.8.19

命令行工具：喂进一个合约，吐出结构化漏洞清单。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from .merge import MergedFinding

console = Console()

_SEV_COLOR = {
    "critical": "bold white on red",
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "informational": "dim",
    "optimization": "dim green",
}


def _render_table(findings: list[MergedFinding]) -> Table:
    table = Table(title="漏洞发现", show_lines=True)
    table.add_column("#", justify="right", style="dim")
    table.add_column("严重度")
    table.add_column("类别")
    table.add_column("位置")
    table.add_column("SWC")
    table.add_column("来源工具")
    table.add_column("标题", max_width=50)

    for i, f in enumerate(findings, 1):
        sev = f.severity.value
        style = _SEV_COLOR.get(sev, "")
        sources = ",".join(f.sources)
        if f.cross_confirmed:
            sources += " ✓"
        table.add_row(
            str(i),
            f"[{style}]{sev.upper()}[/]" if style else sev.upper(),
            f.vulnerability_type,
            f.location_ref,
            f.swc_id or "-",
            sources,
            f.title,
        )
    return table


def cmd_scan(args: argparse.Namespace) -> int:
    contract = Path(args.contract)
    if not contract.exists():
        console.print(f"[red]找不到文件：{contract}[/]")
        return 2

    from .pipeline import audit

    console.print(f"[bold]正在分析：[/] {contract}")
    status_msg = "运行确定性工具 + LLM 分析中…" if args.llm else "运行确定性工具中…"
    with console.status(status_msg):
        result = audit(str(contract), solc_version=args.solc, use_llm=args.llm)

    # 状态汇报
    if result.tools_run:
        console.print(f"[green]已运行：[/] {', '.join(result.tools_run)}")
    if result.tools_skipped:
        console.print(f"[yellow]已跳过（未安装）：[/] {', '.join(result.tools_skipped)}")
    for note in result.notes:
        console.print(f"[dim]· {note}[/]")

    complete = "slither" in result.tools_run
    if not complete:
        console.print("[red]静态分析未完成，无法给出完整结论。[/]")
    elif not result.findings:
        console.print("\n[green]本次分析范围内没有警告。[/]")
    else:
        console.print(f"\n共发现 [bold]{len(result.findings)}[/] 条：")
        console.print(_render_table(result.findings))

    # JSON 导出（供基准评测、API 复用）
    if args.json:
        payload = {
            "contract": str(contract),
            "tools_run": result.tools_run,
            "tools_skipped": result.tools_skipped,
            "llm_used": result.llm_used,
            "rag_used": result.rag_used,
            "status": "completed" if complete else "failed",
            "notes": result.notes,
            "findings": [json.loads(f.model_dump_json()) for f in result.findings],
        }
        Path(args.json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        console.print(f"\n[dim]已写出 JSON：{args.json}[/]")

    # Markdown 报告导出
    if args.report:
        from .report import render_markdown

        md = render_markdown(str(contract), result.findings, result.tools_run,
                             notes=result.notes, status="completed" if complete else "failed")
        Path(args.report).write_text(md, encoding="utf-8")
        console.print(f"[dim]已写出报告：{args.report}[/]")

    return 0 if complete else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="auditor",
        description="AuditAI 智能合约安全审计 —— 命令行工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="分析一个合约文件")
    scan.add_argument("contract", help="Solidity 合约文件路径 (.sol)")
    scan.add_argument("--json", help="把结果写入指定 JSON 文件")
    scan.add_argument("--report", help="把 Markdown 审计报告写入指定文件")
    scan.add_argument("--solc", help="指定 solc 版本，如 0.8.19（需先 solc-select install）")
    scan.add_argument("--llm", action="store_true", help="启用深度智能分析（需配置 .env）")
    scan.set_defaults(func=cmd_scan)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认可能是 GBK，强制 UTF-8 避免中文/表格乱码
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
