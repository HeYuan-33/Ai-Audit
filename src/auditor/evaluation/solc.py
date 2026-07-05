"""solc 版本自动管理。

数据集里的合约横跨 0.4 ~ 0.8 多个 Solidity 版本，Slither 必须用匹配的编译器
才能成功分析。本模块负责：
    1. 从源码检测 pragma；
    2. 解析出一个具体、可用的 solc 版本（取该大版本的最新补丁版）；
    3. 用 solc-select 确保它已安装（缺就装，装过则缓存）。

批量评估前会先把用到的版本一次性装好，评估时每个合约按需选版本。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

# 各大版本的最新补丁版（0.8 用我们已装的 0.8.19）
_LATEST_PATCH = {
    "0.4": "0.4.26",
    "0.5": "0.5.17",
    "0.6": "0.6.12",
    "0.7": "0.7.6",
    "0.8": "0.8.19",
}
_DEFAULT = "0.8.19"

_PRAGMA_RE = re.compile(r"pragma\s+solidity\s+([^;]+);")
_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")

_installed_cache: set[str] | None = None


def detect_pragma(source: str) -> str | None:
    m = _PRAGMA_RE.search(source)
    return m.group(1).strip() if m else None


def resolve_version(pragma: str | None) -> str:
    """把 pragma 约束解析成一个具体 solc 版本（该大版本的最新补丁）。"""
    if not pragma:
        return _DEFAULT

    # 处理形如 >=0.4.22 <0.6.0：上界 <0.6 → 允许的最高大版本是 0.5
    upper = re.search(r"<\s*0\.(\d+)\.", pragma)
    if upper:
        max_minor = int(upper.group(1)) - 1
        key = f"0.{max_minor}"
        if key in _LATEST_PATCH:
            return _LATEST_PATCH[key]

    versions = _VERSION_RE.findall(pragma)
    if not versions:
        return _DEFAULT
    # 取出现的最高大版本
    minors = sorted({f"{maj}.{minor}" for maj, minor, _ in versions})
    key = minors[-1]
    return _LATEST_PATCH.get(key, _DEFAULT)


def resolve_for_file(path: str | Path) -> str:
    source = Path(path).read_text(encoding="utf-8", errors="replace")
    return resolve_version(detect_pragma(source))


def _solc_select(*args: str) -> subprocess.CompletedProcess:
    exe = Path(sys.executable).parent / "solc-select"
    cmd = [str(exe), *args] if exe.exists() or exe.with_suffix(".exe").exists() else ["solc-select", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300)


def installed_versions() -> set[str]:
    global _installed_cache
    if _installed_cache is not None:
        return _installed_cache
    proc = _solc_select("versions")
    found = set(_VERSION_RE.findall(proc.stdout))
    _installed_cache = {".".join(v) for v in found}
    return _installed_cache


def ensure_installed(version: str) -> bool:
    """确保某 solc 版本已安装。返回是否可用。"""
    if version in installed_versions():
        return True
    proc = _solc_select("install", version)
    ok = proc.returncode == 0
    if ok and _installed_cache is not None:
        _installed_cache.add(version)
    return ok


def prepare_versions(pragmas: list[str | None]) -> dict[str, int]:
    """批量：把一组 pragma 需要的所有版本预装好。返回 {版本: 需要它的合约数}。"""
    need: dict[str, int] = {}
    for p in pragmas:
        v = resolve_version(p)
        need[v] = need.get(v, 0) + 1
    for v in need:
        ensure_installed(v)
    return need
