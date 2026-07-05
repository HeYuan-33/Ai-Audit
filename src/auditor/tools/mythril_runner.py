"""Mythril 集成（符号执行）。

Mythril 用符号执行探索合约的执行路径，能发现一些静态分析漏掉的深层问题
（如特定输入下才触发的整数溢出、可达的 selfdestruct 等），与 Slither 互补。

集成方式：调用 `myth analyze <target> -o json`，解析 JSON。
    - Mythril 以 SWC 编号组织结果，天然比较规范；
    - 同样用子进程隔离，避免它跑飞影响主程序。

Windows 提示：Mythril 在原生 Windows 上安装常因底层依赖失败。
若本机装不上，可把 execution 指向 Docker 镜像 mythril/myth（见 use_docker 参数），
其他部分照常在 Windows 运行。引擎在 Mythril 不可用时会自动跳过。
"""

from __future__ import annotations

import json
import shutil
import subprocess

from ..finding import Confidence, Finding, Severity, SourceLocation
from ..taxonomy import normalize_mythril_swc
from .base import ToolNotAvailable, ToolRunner

_SEVERITY_MAP = {
    "High": Severity.HIGH,
    "Medium": Severity.MEDIUM,
    "Low": Severity.LOW,
}


class MythrilRunner(ToolRunner):
    name = "mythril"

    def __init__(
        self,
        solc_version: str | None = None,
        timeout: int = 600,
        use_docker: bool = False,
        execution_timeout: int = 120,
    ):
        self.solc_version = solc_version
        self.timeout = timeout
        self.use_docker = use_docker
        self.execution_timeout = execution_timeout

    def is_available(self) -> bool:
        if self.use_docker:
            return shutil.which("docker") is not None
        return shutil.which("myth") is not None

    def _base_cmd(self, contract_path: str) -> list[str]:
        if self.use_docker:
            # 把合约所在目录挂进容器，容器内路径固定为 /work
            import os

            abs_path = os.path.abspath(contract_path)
            directory = os.path.dirname(abs_path)
            filename = os.path.basename(abs_path)
            return [
                "docker", "run", "--rm", "-v", f"{directory}:/work",
                "mythril/myth", "analyze", f"/work/{filename}",
                "-o", "json", "--execution-timeout", str(self.execution_timeout),
            ]
        cmd = [
            "myth", "analyze", contract_path,
            "-o", "json", "--execution-timeout", str(self.execution_timeout),
        ]
        if self.solc_version:
            cmd += ["--solv", self.solc_version]
        return cmd

    def run(self, contract_path: str) -> list[Finding]:
        if not self.is_available():
            raise ToolNotAvailable("mythril 未安装（pip install mythril，或用 use_docker=True）")

        proc = subprocess.run(
            self._base_cmd(contract_path),
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )

        payload = self._extract_json(proc.stdout)
        if payload is None:
            raise RuntimeError(
                "无法解析 mythril 输出。stderr:\n" + proc.stderr[-2000:]
            )
        if payload.get("error"):
            raise RuntimeError(f"mythril 分析出错：{payload['error']}")

        issues = payload.get("issues") or []
        return [self._to_finding(i, contract_path) for i in issues]

    @staticmethod
    def _extract_json(stdout: str) -> dict | None:
        stdout = stdout.strip()
        if not stdout:
            return None
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            start, end = stdout.find("{"), stdout.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(stdout[start : end + 1])
                except json.JSONDecodeError:
                    return None
            return None

    def _to_finding(self, issue: dict, contract_path: str) -> Finding:
        swc_raw = str(issue.get("swc-id") or issue.get("swcID") or "")
        vuln_type, swc_id = normalize_mythril_swc(swc_raw)
        severity = _SEVERITY_MAP.get(issue.get("severity", ""), Severity.MEDIUM)

        line = issue.get("lineno")
        location = SourceLocation(
            file=issue.get("filename") or contract_path,
            start_line=line,
            end_line=line,
            function=issue.get("function"),
            code_snippet=issue.get("code"),
        )
        title = issue.get("title") or vuln_type
        description = (issue.get("description") or "").strip()

        return Finding(
            title=title[:120],
            vulnerability_type=vuln_type,
            severity=severity,
            confidence=Confidence.MEDIUM,  # 符号执行结果通常置信度中等（依赖路径可达性）
            description=description,
            location=location,
            source_tool=self.name,
            swc_id=swc_id,
            check_id=swc_raw or None,
            references=[f"https://swcregistry.io/docs/SWC-{swc_raw}"] if swc_raw.isdigit() else [],
            raw=issue,
        )
