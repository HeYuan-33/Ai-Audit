"""FastAPI 服务。

暴露一个 /audit 端点：上传 Solidity 合约 → 运行完整审计流水线 → 返回结构化
findings + Markdown 报告。生产级要点：
    - 限流（slowapi）：防止被刷爆。
    - 结构化日志：每次请求记录大小/耗时/工具/发现数，便于线上排查。
    - 错误兜底：任何异常都转成规范的 HTTP 响应，不把堆栈泄漏给用户。
    - solc 自动选版本：按合约 pragma 自动切换编译器版本，兼容老合约。

本地启动：
    uvicorn auditor.api:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import io
import json
import logging
import tempfile
import time
import zipfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from . import __version__
from .evaluation.solc import ensure_installed, resolve_version, detect_pragma
from .pipeline import audit
from .report import render_markdown
from .taxonomy import display_name


def _serialize(findings) -> list[dict]:
    """把 findings 序列化为 dict，并补上专业展示名 display_category（供前端直接用）。"""
    out = []
    for f in findings:
        d = json.loads(f.model_dump_json())
        d["display_category"] = display_name(d.get("vulnerability_type", ""))
        out.append(d)
    return out

# 结构化日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("auditor.api")

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(
    title="AI 智能合约审计平台",
    version=__version__,
    description="确定性工具兜底 + LLM 补充业务逻辑漏洞检测",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_SOURCE_BYTES = 1_000_000  # 单文件上限 1MB，防滥用
MAX_ZIP_FILES = 25            # zip 内最多审计的 .sol 文件数
MAX_UNZIP_BYTES = 20_000_000  # 解压总大小上限，防 zip 炸弹


class AuditResponse(BaseModel):
    contract: str
    tools_run: list[str]
    tools_skipped: list[str]
    llm_used: bool
    notes: list[str]
    findings: list[dict]
    report_markdown: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.post("/audit", response_model=AuditResponse)
@limiter.limit("10/minute")
async def audit_endpoint(
    request: Request,
    file: UploadFile | None = File(default=None),
    source: str | None = Form(default=None),
    filename: str = Form(default="Contract.sol"),
    use_llm: bool = Form(default=False),
) -> AuditResponse:
    t0 = time.time()
    raw = await file.read() if file is not None else None
    up_name = (file.filename if file is not None else filename) or filename

    # ---- 分支 1：zip 压缩包 → 批量审计 ----
    is_zip = raw is not None and (up_name.lower().endswith(".zip") or raw[:2] == b"PK")
    if is_zip:
        resp = _audit_zip(raw, up_name, use_llm)
        logger.info("audit zip ok | file=%s llm=%s findings=%d %.2fs",
                    up_name, use_llm, len(resp.findings), time.time() - t0)
        return resp

    # ---- 分支 2：单个 .sol 文件 / 源码文本 ----
    if raw is not None:
        code = raw.decode("utf-8", errors="replace")
    elif source:
        code = source
    else:
        raise HTTPException(status_code=400, detail="请提供合约文件/压缩包（file）或源码文本（source）。")

    if len(code.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise HTTPException(status_code=413, detail="合约过大（>1MB）。")
    if "pragma solidity" not in code and "contract" not in code:
        raise HTTPException(status_code=400, detail="这看起来不像 Solidity 合约。")

    with tempfile.TemporaryDirectory() as tmp:
        safe_name = Path(up_name).name
        if not safe_name.endswith(".sol"):
            safe_name += ".sol"
        path = Path(tmp) / safe_name
        path.write_text(code, encoding="utf-8")
        solc_v = resolve_version(detect_pragma(code))
        ensure_installed(solc_v)
        try:
            report = audit(str(path), solc_version=solc_v, use_llm=use_llm)
        except Exception as exc:
            logger.exception("audit failed")
            raise HTTPException(status_code=500, detail=f"审计失败：{exc}") from exc

    md = render_markdown(safe_name, report.findings, report.tools_run)
    logger.info("audit ok | file=%s size=%dB solc=%s llm=%s findings=%d %.2fs",
                safe_name, len(code), solc_v, use_llm, len(report.findings), time.time() - t0)
    return AuditResponse(
        contract=safe_name,
        tools_run=report.tools_run,
        tools_skipped=report.tools_skipped,
        llm_used=report.llm_used,
        notes=report.notes,
        findings=_serialize(report.findings),
        report_markdown=md,
    )


def _safe_extract_sol(raw: bytes, dest: Path) -> list[tuple[str, Path]]:
    """安全解压 zip 里的 .sol 文件（防路径穿越 / zip 炸弹）。返回 [(相对路径, 落地路径)]。"""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="无效的 zip 压缩包。")

    out: list[tuple[str, Path]] = []
    total = 0
    dest_root = dest.resolve()
    for member in zf.namelist():
        if member.endswith("/") or not member.lower().endswith(".sol"):
            continue
        # 路径穿越防护：解析后必须仍在 dest 内
        target = (dest / member).resolve()
        if not str(target).startswith(str(dest_root)):
            continue
        data = zf.read(member)
        total += len(data)
        if total > MAX_UNZIP_BYTES:
            raise HTTPException(status_code=413, detail="压缩包解压后过大。")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        out.append((Path(member).as_posix(), target))
        if len(out) >= MAX_ZIP_FILES:
            break
    return out


def _retag_location(location_ref: str, rel_path: str) -> str:
    """把 finding 的位置引用里的文件名换成 zip 内的相对路径（便于区分多文件）。"""
    if ":" in location_ref:
        tail = location_ref.rsplit(":", 1)[1]
        # tail 是行号部分才替换，否则原样
        if tail and (tail[0].isdigit()):
            return f"{rel_path}:{tail}"
    return rel_path


def _audit_zip(raw: bytes, zip_name: str, use_llm: bool) -> AuditResponse:
    all_findings: list = []
    tools_run: set[str] = set()
    tools_skipped: set[str] = set()
    notes: list[str] = []
    llm_used = False

    with tempfile.TemporaryDirectory() as tmp:
        sol_files = _safe_extract_sol(raw, Path(tmp))
        if not sol_files:
            raise HTTPException(status_code=400, detail="压缩包里没有找到 .sol 文件。")

        for rel_path, path in sol_files:
            code = path.read_text(encoding="utf-8", errors="replace")
            solc_v = resolve_version(detect_pragma(code))
            ensure_installed(solc_v)
            try:
                rep = audit(str(path), solc_version=solc_v, use_llm=use_llm)
            except Exception as exc:
                notes.append(f"{rel_path}: 审计失败（{str(exc)[:80]}）")
                continue
            tools_run.update(rep.tools_run)
            tools_skipped.update(rep.tools_skipped)
            llm_used = llm_used or rep.llm_used
            for f in rep.findings:
                f.location_ref = _retag_location(f.location_ref, rel_path)
                all_findings.append(f)

    notes.insert(0, f"压缩包共审计 {len(sol_files)} 个 .sol 文件。")
    md = render_markdown(Path(zip_name).name, all_findings, sorted(tools_run))
    return AuditResponse(
        contract=Path(zip_name).name,
        tools_run=sorted(tools_run),
        tools_skipped=sorted(tools_skipped),
        llm_used=llm_used,
        notes=notes,
        findings=_serialize(all_findings),
        report_markdown=md,
    )
