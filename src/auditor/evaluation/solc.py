"""solc 版本自动管理。

数据集里的合约横跨 0.4 ~ 0.8 多个 Solidity 版本，Slither 必须用匹配的编译器
才能成功分析。本模块负责：
    1. 从源码检测 pragma；
    2. 解析出一个具体、可用的 solc 版本（优先选预置的兼容版本）；
    3. 用 solc-select 确保它已安装（缺就装，装过则缓存）。

批量评估前会先把用到的版本一次性装好，评估时每个合约按需选版本。
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from solc_select.constants import ARTIFACTS_DIR

# 常用的预置版本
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

_verified: dict[str, tuple[int, int]] = {}
_install_locks: dict[str, threading.Lock] = {}


def detect_pragma(source: str) -> str | None:
    m = _PRAGMA_RE.search(source)
    return m.group(1).strip() if m else None


def resolve_version(pragma: str | None) -> str:
    """处理完整版本号、同系列下限和常见的上下界组合。"""
    if not pragma:
        return _DEFAULT
    fixed = re.fullmatch(r"=?\s*(0\.[4-8]\.\d{1,3})", pragma.strip())
    if fixed:
        return fixed.group(1)

    upper = re.search(r"<\s*0\.(\d{1,2})\.(\d{1,3})", pragma)
    minimum = re.match(r"(?:\^|~|>=)\s*(0\.[4-8])\.(\d{1,3})", pragma.strip())
    if upper:
        minor, patch = map(int, upper.groups())
        series = f"0.{minor if patch else minor - 1}"
    elif minimum:
        series = minimum.group(1)
    else:
        series = ""
    if series in _LATEST_PATCH:
        selected = int(_LATEST_PATCH[series].split(".")[-1])
        if upper and patch:
            selected = min(selected, patch - 1)
        if minimum and minimum.group(1) == series:
            selected = max(selected, int(minimum.group(2)))
        return f"{series}.{selected}"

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


def _compiler_works(version: str, binary: Path) -> bool:
    """只缓存已成功启动且版本正确的文件。替换或截断后重新检查。"""
    try:
        info = binary.stat()
        if info.st_size == 0:
            return False
        signature = (info.st_size, info.st_mtime_ns)
        if _verified.get(version) == signature:
            return True
        exe = Path(sys.executable).with_name("solc.exe" if os.name == "nt" else "solc")
        proc = subprocess.run(
            [str(exe) if exe.is_file() else "solc", "--version"],
            env={**os.environ, "SOLC_VERSION": version},
            capture_output=True, text=True, errors="replace", timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if proc.returncode or not re.search(r"(?m)^Version:\s*" + re.escape(version) + r"(?:\+|\s|$)", proc.stdout):
        return False
    _verified[version] = signature
    return True


def ensure_installed(version: str) -> bool:
    """solc-select 仅凭目录名判断已安装，不能据此判断编译器可用。"""
    if not re.fullmatch(r"0\.[4-8]\.\d{1,3}", version):
        return False
    binary = ARTIFACTS_DIR / f"solc-{version}" / f"solc-{version}"
    with _install_locks.setdefault(version, threading.Lock()):
        if not binary.is_file() and _solc_select("install", version).returncode != 0:
            return False
        return _compiler_works(version, binary)


def prepare_versions(pragmas: list[str | None]) -> dict[str, int]:
    """批量：把一组 pragma 需要的所有版本预装好。返回 {版本: 需要它的合约数}。"""
    need: dict[str, int] = {}
    for p in pragmas:
        v = resolve_version(p)
        need[v] = need.get(v, 0) + 1
    for v in need:
        ensure_installed(v)
    return need
