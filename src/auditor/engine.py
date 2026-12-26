"""审计引擎 —— 协调多个工具、汇总结果。

这是“扫描协调器”：它持有一组 ToolRunner，依次运行、收集 Finding，
再交给 merge 去重合并。上层（CLI / API）只跟这个引擎打交道。

优雅降级：某个工具没装（ToolNotAvailable）或单独崩溃，只记录警告并跳过，
不影响其他工具 —— 生产级工具不能因为一个组件缺失就整体失败。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .finding import Finding
from .merge import MergedFinding, merge_findings
from .tools.base import ToolNotAvailable, ToolRunner


@dataclass
class ScanResult:
    contract_path: str
    findings: list[MergedFinding]
    tools_run: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # 工具名 -> 错误信息


class AuditEngine:
    def __init__(self, runners: list[ToolRunner]):
        self.runners = runners

    def scan(self, contract_path: str) -> ScanResult:
        all_findings: list[Finding] = []
        tools_run: list[str] = []
        tools_skipped: list[str] = []
        errors: dict[str, str] = {}

        for runner in self.runners:
            if not runner.is_available():
                tools_skipped.append(runner.name)
                continue
            try:
                all_findings.extend(runner.run(contract_path))
                tools_run.append(runner.name)
            except ToolNotAvailable:
                tools_skipped.append(runner.name)
            except Exception as exc:  # 单个工具失败不拖垮整体
                errors[runner.name] = str(exc)

        return ScanResult(
            contract_path=contract_path,
            findings=merge_findings(all_findings),
            tools_run=tools_run,
            tools_skipped=tools_skipped,
            errors=errors,
        )

    @classmethod
    def default(cls, solc_version: str | None = None, *, slither_only: bool = False) -> "AuditEngine":
        """默认引擎：Slither + Mythril。Mythril 未装时会自动跳过。"""
        from .tools.slither_runner import SlitherRunner

        runners: list[ToolRunner] = [SlitherRunner(solc_version=solc_version)]
        if slither_only:
            return cls(runners)
        try:
            from .tools.mythril_runner import MythrilRunner

            runners.append(MythrilRunner(solc_version=solc_version))
        except ImportError:
            pass
        return cls(runners)
