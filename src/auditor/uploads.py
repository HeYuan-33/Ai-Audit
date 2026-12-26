"""单文件与 ZIP 共用的输入边界。只将校验通过的 Solidity 源文件写入临时目录。"""

import io
import re
import stat
import zipfile
import zlib
from pathlib import Path, PureWindowsPath

from fastapi import HTTPException

MAX_SOURCE_BYTES = 1_000_000
MAX_UPLOAD_BYTES = 21_000_000
MAX_UNZIP_BYTES = 20_000_000
MAX_ZIP_FILES = 25


def validate_name(name: str, *, nested: bool = False) -> str:
    parts = name.split("/")
    if (not nested and len(parts) > 1) or len(name) > 200 or len(parts) > 20:
        raise HTTPException(400, "文件名或目录层级无效。")
    for part in parts:
        if (
            not part or part.endswith((" ", ".")) or part.startswith("-")
            or re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', part)
            or PureWindowsPath(part).is_reserved()
        ):
            raise HTTPException(400, "文件路径包含不支持的名称，请重新打包或重命名。")
    return name


def decode_source(data: bytes) -> str:
    if len(data) > MAX_SOURCE_BYTES:
        raise HTTPException(413, "单个 .sol 文件不能超过 1 MB。")
    try:
        code = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, "请使用 UTF-8 编码的 Solidity 源码。") from exc
    if "\x00" in code or not code.strip():
        raise HTTPException(400, "源码为空或包含二进制内容。")
    return code


def extract_sol(raw: bytes, dest: Path) -> list[tuple[str, Path]]:
    out = []
    total = 0
    seen = set()
    root = dest.resolve()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for entry in archive.infolist():
                if entry.is_dir() or not entry.filename.lower().endswith(".sol"):
                    continue
                if len(out) >= MAX_ZIP_FILES:
                    raise HTTPException(413, "压缩包最多包含 25 个 .sol 文件，请分批提交。")
                name = validate_name(entry.filename, nested=True)
                target = (root / name).resolve()
                if (
                    not target.is_relative_to(root) or name.casefold() in seen
                    or entry.orig_filename != name or stat.S_ISLNK(entry.external_attr >> 16)
                    or entry.flag_bits & 1
                ):
                    raise HTTPException(400, "压缩包包含不安全路径、重名文件、符号链接或加密文件。")
                limit = min(MAX_SOURCE_BYTES, MAX_UNZIP_BYTES - total)
                if entry.file_size > limit:
                    raise HTTPException(413, "解压后单个源码限 1 MB，全部源码合计限 20 MB。")
                with archive.open(entry) as stream:
                    data = stream.read(limit + 1)
                if len(data) != entry.file_size:
                    raise HTTPException(400, "压缩包内文件长度异常。")
                total += len(data)
                code = decode_source(data)
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("x", encoding="utf-8", newline="") as output:
                    output.write(code)
                seen.add(name.casefold())
                out.append((name, target))
    except (zipfile.BadZipFile, RuntimeError, zlib.error, EOFError, ValueError,
            FileExistsError, IsADirectoryError, NotADirectoryError) as exc:
        raise HTTPException(400, "压缩包损坏、目录冲突或压缩格式不受支持。") from exc
    if not out:
        raise HTTPException(400, "压缩包内没有 .sol 文件。")
    return out
