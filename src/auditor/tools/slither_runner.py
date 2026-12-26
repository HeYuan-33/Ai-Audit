"""Slither 集成。

Slither 是 Trail of Bits 出品的静态分析器（Python 库 + CLI）。
集成方式：将结构化 JSON 与编译诊断分开接收，再解析成 Finding。

为什么用 JSON 输出而不是直接 import slither 跑 detector？
    - JSON 格式跨版本稳定，slither 内部 API 会变；
    - JSON 里每条 detector 结果都带 impact / confidence / 源码行号，信息最全；
    - 子进程隔离，slither 编译崩溃不会拖垮我们主程序。
这是一个务实的工程取舍。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..finding import Confidence, Finding, Severity, SourceLocation
from ..taxonomy import normalize_slither_check
from .base import ToolNotAvailable, ToolRunner

# Slither 的 impact 字段 → 我们的 Severity
_IMPACT_TO_SEVERITY = {
    "High": Severity.HIGH,
    "Medium": Severity.MEDIUM,
    "Low": Severity.LOW,
    "Informational": Severity.INFORMATIONAL,
    "Optimization": Severity.OPTIMIZATION,
}

_CONFIDENCE_MAP = {
    "High": Confidence.HIGH,
    "Medium": Confidence.MEDIUM,
    "Low": Confidence.LOW,
}


class SlitherRunner(ToolRunner):
    name = "slither"

    def __init__(self, solc_version: str | None = None, timeout: int = 300):
        # solc_version 若指定，则通过环境让 crytic-compile 使用对应编译器
        self.solc_version = solc_version
        self.timeout = timeout

    def is_available(self) -> bool:
        return shutil.which("slither") is not None

    def run(self, contract_path: str) -> list[Finding]:
        if not self.is_available():
            raise ToolNotAvailable("slither 未安装（pip install slither-analyzer）")

        # Windows 坑：若把含非 ASCII（如中文“桌面”）的**绝对路径**作为参数传给
        # slither.exe，子进程参数编码会把路径搞坏，导致 slither 输出为空。
        # 解决：切到合约所在目录，只把（ASCII 的）文件名当参数传。
        abs_contract = os.path.abspath(contract_path)
        workdir = os.path.dirname(abs_contract)
        filename = os.path.basename(abs_contract)

        # 用 solc-select 认识的 SOLC_VERSION 环境变量来选编译器版本：
        # slither 调用的 `solc` 是 solc-select 的 shim，会读这个变量自动切版本。
        # 这比 --solc-solcs-select 稳（后者会跑多遍并改变输出结构）。
        env = os.environ.copy()
        if self.solc_version:
            env["SOLC_VERSION"] = self.solc_version

        # --json - 会在一些编译异常时同时吞掉 stdout 和 stderr。
        # 独立临时目录避免覆盖用户文件，并保留 stderr 供错误分类。
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            proc = subprocess.run(
                ["slither", filename, "--json", str(output)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                timeout=self.timeout, env=env, cwd=workdir,
            )
            payload = json.loads(output.read_bytes()) if output.is_file() else None

        # 非零退出码也可能伴随有效报告，以 JSON 中的成功标志为准。
        if not isinstance(payload, dict) or payload.get("success") is not True:
            error = payload.get("error") if isinstance(payload, dict) else None
            raise RuntimeError(str(error or proc.stderr[-16000:].decode("utf-8", "replace")))

        detectors = (payload.get("results") or {}).get("detectors") or []
        return [self._to_finding(d) for d in detectors]

    # ---- 内部辅助 ----

    def _to_finding(self, det: dict) -> Finding:
        check = det.get("check", "unknown")
        vuln_type, swc_id = normalize_slither_check(check)
        severity = _IMPACT_TO_SEVERITY.get(det.get("impact", ""), Severity.INFORMATIONAL)
        confidence = _CONFIDENCE_MAP.get(det.get("confidence", ""), Confidence.MEDIUM)
        location = self._extract_location(det)

        description = (det.get("description") or "").strip()
        title = description.split("\n", 1)[0][:120] if description else check

        return Finding(
            title=title,
            vulnerability_type=vuln_type,
            severity=severity,
            confidence=confidence,
            description=description,
            location=location,
            source_tool=self.name,
            swc_id=swc_id,
            check_id=check,
            references=[
                f"https://github.com/crytic/slither/wiki/Detector-Documentation#{check}"
            ],
            raw=det,
        )

    @staticmethod
    def _extract_location(det: dict) -> SourceLocation:
        """从 detector 的 elements[].source_mapping 里取文件 + 行号。"""
        elements = det.get("elements") or []
        for el in elements:
            sm = el.get("source_mapping") or {}
            lines = sm.get("lines") or []
            filename = sm.get("filename_relative") or sm.get("filename_short") or ""
            if filename or lines:
                return SourceLocation(
                    file=filename or "<unknown>",
                    start_line=min(lines) if lines else None,
                    end_line=max(lines) if lines else None,
                    contract=_first_of_type(elements, "contract"),
                    function=_first_of_type(elements, "function"),
                )
        return SourceLocation(file="<unknown>")


def _first_of_type(elements: list[dict], type_name: str) -> str | None:
    for el in elements:
        if el.get("type") == type_name:
            return el.get("name")
    return None
