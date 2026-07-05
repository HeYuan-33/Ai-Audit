"""Slither 集成。

Slither 是 Trail of Bits 出品的静态分析器（Python 库 + CLI）。
集成方式：调用 `slither <target> --json -`，拿到结构化 JSON，再解析成 Finding。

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
        cmd = ["slither", filename, "--json", "-"]

        # 用 solc-select 认识的 SOLC_VERSION 环境变量来选编译器版本：
        # slither 调用的 `solc` 是 solc-select 的 shim，会读这个变量自动切版本。
        # 这比 --solc-solcs-select 稳（后者会跑多遍并改变输出结构）。
        env = os.environ.copy()
        if self.solc_version:
            env["SOLC_VERSION"] = self.solc_version

        # slither 发现问题时返回非零退出码，这属于正常情况，不能当失败处理。
        # 真正的失败（编译错误）体现在 JSON 的 success=false 字段里。
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=self.timeout,
            env=env,
            cwd=workdir,
        )

        payload = self._extract_json(proc.stdout)
        if payload is None:
            raise RuntimeError(
                "无法解析 slither 输出，可能是编译失败。stderr:\n"
                + proc.stderr[-2000:]
            )

        if not payload.get("success", False):
            err = payload.get("error") or proc.stderr[-2000:]
            raise RuntimeError(f"slither 分析失败（多为 solc 版本或编译问题）：{err}")

        detectors = (payload.get("results") or {}).get("detectors") or []
        return [self._to_finding(d) for d in detectors]

    # ---- 内部辅助 ----

    @staticmethod
    def _extract_json(stdout: str) -> dict | None:
        """从 stdout 里提取 JSON 对象。slither --json - 会把 JSON 打到 stdout。"""
        stdout = stdout.strip()
        if not stdout:
            return None
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            # 保险起见：截取第一个 '{' 到最后一个 '}' 之间的内容再解析
            start, end = stdout.find("{"), stdout.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(stdout[start : end + 1])
                except json.JSONDecodeError:
                    return None
            return None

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
