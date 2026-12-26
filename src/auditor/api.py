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

import base64
import errno
import hashlib
import hmac
import json
import logging
import os
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from . import __version__, history
from .evaluation.solc import ensure_installed, resolve_version, detect_pragma
from .accounts import register_login
from .config import load_llm_config
from .pipeline import audit
from .uploads import MAX_UPLOAD_BYTES, decode_source, extract_sol, validate_name
from .report import render_markdown
from .taxonomy import display_name


def _serialize(findings) -> list[dict]:
    """把 findings 序列化为 dict，并补上专业展示名 display_category（供前端直接用）。"""
    out = []
    for f in findings:
        d = f.model_dump(mode="json", exclude={"findings": {"__all__": {"raw"}}})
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

AUTH_TTL_SECONDS = 8 * 60 * 60
try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass
_AUTH_SECRET = os.environ.get("AUDITAI_AUTH_SECRET") or secrets.token_bytes(32).hex()
_NONCES: dict[str, tuple[str, float]] = {}
_NONCE_LOCK = threading.Lock()


class WalletNonceRequest(BaseModel):
    address: str


class WalletVerifyRequest(BaseModel):
    address: str
    message: str
    signature: str


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _issue_token(address: str) -> str:
    payload = _b64(json.dumps({"sub": address.lower(), "exp": int(time.time()) + AUTH_TTL_SECONDS}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def _wallet_from_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先连接钱包并登录。")
    try:
        payload, signature = authorization[7:].split(".", 1)
        expected = _b64(hmac.new(_AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        decoded = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(decoded["exp"]) <= int(time.time()):
            raise ValueError("expired")
        return str(decoded["sub"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=401, detail="登录凭证无效或已过期，请重新登录。") from None


@app.middleware("http")
async def guard_upload(request: Request, call_next):
    """在解析 multipart 前拦截未登录请求和声明过大的请求体。"""
    if request.method == "POST" and request.url.path in {"/audit", "/history"}:
        try:
            _wallet_from_token(request.headers.get("authorization"))
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        size = request.headers.get("content-length")
        if size is not None and (len(size) > 12 or not size.isdecimal() or int(size) > MAX_UPLOAD_BYTES + 65536):
            return JSONResponse({"detail": "请求体过大，请缩小上传文件。"}, status_code=413)
    try:
        response = await call_next(request)
        if request.url.path.startswith("/history") or request.url.path == "/audit":
            response.headers["Cache-Control"] = "no-store"
        return response
    except OSError as exc:
        if exc.errno != errno.ENOSPC:
            raise
        return JSONResponse({"detail": "服务端磁盘空间不足，写入失败。"}, status_code=507)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


class AuditResponse(BaseModel):
    contract: str
    tools_run: list[str]
    tools_skipped: list[str]
    llm_used: bool
    notes: list[str]
    status: str
    files: list[dict]
    rag_used: bool
    findings: list[dict]
    report_markdown: str
    history_id: UUID | None = None
    history_time: int | None = None
    history_error: str | None = None


class IncompleteAudit(HTTPException):
    """保留原有文本错误，同时提供逐文件诊断，不生成空报告。"""

    def __init__(self, status_code: int, detail: str, files: list[dict]):
        super().__init__(status_code, detail)
        self.files = files


@app.exception_handler(IncompleteAudit)
async def incomplete_response(request: Request, exc: IncompleteAudit):
    return JSONResponse({"detail": exc.detail, "files": exc.files}, status_code=exc.status_code)


def _storage_status(directory) -> str:
    """公开健康检查只报告空间等级，不透露主机目录或容量。"""
    try:
        free = shutil.disk_usage(directory()).free
    except (OSError, RuntimeError):
        return "unknown"
    if free == 0:
        return "full"
    return "low" if free < 256 * 1024 * 1024 else "ok"


@app.get("/health")
def health() -> dict:
    try:
        configured = load_llm_config().is_ready
    except ValueError:
        configured = False
    tools = {tool: bool(shutil.which(tool)) for tool in ("slither", "solc", "solc-select")}
    ready = all(tools.values())
    return {"status": "ok" if ready else "degraded", "version": __version__,
            "tools": tools,
            "storage": {"temp": _storage_status(tempfile.gettempdir), "home": _storage_status(Path.home)},
            "static_ready": ready, "llm_configured": configured}


@app.post("/auth/nonce")
@limiter.limit("20/minute")
def wallet_nonce(request: Request, body: WalletNonceRequest) -> dict:
    address = body.address.strip().lower()
    if len(address) != 42 or not address.startswith("0x") or any(c not in "0123456789abcdef" for c in address[2:]):
        raise HTTPException(status_code=400, detail="钱包地址格式无效。")
    nonce = secrets.token_urlsafe(24)
    issued = int(time.time())
    message = f"AuditAI 钱包登录\n地址: {address}\n随机数: {nonce}\n签发时间: {issued}\n有效期: 5 分钟"
    with _NONCE_LOCK:
        now = time.time()
        for key, (_, created) in list(_NONCES.items()):
            if now - created > 300:
                _NONCES.pop(key, None)
        _NONCES[address] = (message, now)
    return {"address": address, "message": message, "expires_in": 300}


@app.post("/auth/verify")
@limiter.limit("10/minute")
def wallet_verify(request: Request, body: WalletVerifyRequest) -> dict:
    address = body.address.strip().lower()
    with _NONCE_LOCK:
        challenge = _NONCES.get(address)
    if not challenge or time.time() - challenge[1] > 300 or not hmac.compare_digest(
        challenge[0].encode("utf-8"), body.message.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="登录挑战已失效，请重新连接钱包。")
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
        recovered = Account.recover_message(encode_defunct(text=body.message), signature=body.signature)
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="钱包验签依赖未安装，请安装 eth-account。") from exc
    except Exception as exc:
        raise HTTPException(status_code=401, detail="钱包签名无效。") from exc
    if recovered.lower() != address:
        raise HTTPException(status_code=401, detail="签名地址与请求地址不一致。")
    with _NONCE_LOCK:
        current = _NONCES.get(address)
        if not current or time.time() - current[1] >= 300 or not hmac.compare_digest(current[0].encode("utf-8"), body.message.encode("utf-8")):
            raise HTTPException(status_code=401, detail="登录挑战已使用，请重新连接钱包。")
        _NONCES.pop(address, None)
    try:
        account = register_login(address)
    except (OSError, sqlite3.Error) as exc:
        logger.exception("wallet registration failed")
        raise HTTPException(503, "账户存储暂时不可用，请稍后重试。") from exc
    return {"access_token": _issue_token(address), "token_type": "bearer",
            "expires_in": AUTH_TTL_SECONDS, "address": address, **account}


@app.get("/auth/me")
def wallet_me(authorization: str | None = Header(default=None)) -> dict:
    return {"address": _wallet_from_token(authorization)}


@contextmanager
def _history_access():
    try:
        yield
    except (OSError, sqlite3.Error) as exc:
        logger.error("history unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "账户历史暂时不可用，请稍后重试。") from exc


@app.get("/history")
def history_list(authorization: str | None = Header(default=None),
                 before: int | None = Query(None, ge=1, le=2**63 - 1),
                 limit: int = Query(20, ge=1, le=50)):
    wallet = _wallet_from_token(authorization)
    with _history_access():
        return history.page(wallet, before, limit)


@app.post("/history")
def history_save(record: history.Record, authorization: str | None = Header(default=None)):
    wallet = _wallet_from_token(authorization)
    with _history_access():
        return history.save(wallet, record)


@app.patch("/history/{report_id}")
def history_review(report_id: UUID, update: history.ReviewUpdate,
                   authorization: str | None = Header(default=None)):
    wallet = _wallet_from_token(authorization)
    with _history_access():
        result = history.update_record(wallet, report_id, update)
    if result is None:
        raise HTTPException(404, "报告或警告不存在。")
    return result


@app.patch("/history/{report_id}/project")
def history_project(report_id: UUID, update: history.ProjectUpdate,
                    authorization: str | None = Header(default=None)):
    wallet = _wallet_from_token(authorization)
    with _history_access():
        result = history.update_record(wallet, report_id, update)
    if result is None:
        raise HTTPException(404, "报告不存在。")
    return result


@app.delete("/history/{report_id}", status_code=204)
def history_remove(report_id: UUID, authorization: str | None = Header(default=None)):
    wallet = _wallet_from_token(authorization)
    with _history_access():
        if not history.remove(wallet, report_id):
            raise HTTPException(404, "报告不存在。")


@app.post("/audit", response_model=AuditResponse)
@limiter.limit("10/minute")
def audit_endpoint(
    request: Request,
    file: UploadFile | None = File(default=None),
    source: str | None = Form(default=None),
    filename: str = Form(default="Contract.sol"),
    use_llm: bool = Form(default=False),
    save_history: bool = Form(default=False),
    authorization: str | None = Header(default=None),
) -> AuditResponse:
    wallet = _wallet_from_token(authorization)
    if (file is None) == (source is None):
        raise HTTPException(400, "请仅提供 file 或 source 中的一项。")
    name = validate_name((file.filename or "") if file is not None else filename)
    is_zip = file is not None and name.lower().endswith(".zip")
    if not is_zip and not name.lower().endswith(".sol"):
        raise HTTPException(400, "仅支持 .sol 文件、.zip 压缩包或 Solidity 源码。")

    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        raw = file.file.read(MAX_UPLOAD_BYTES + 1) if file is not None else source.encode("utf-8")
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "上传文件不能超过 21 MB。")
        if is_zip:
            paths = extract_sol(raw, root)
        else:
            code = decode_source(raw)
            if not any(token in code for token in ("pragma", "contract", "library", "interface")):
                raise HTTPException(400, "未找到 Solidity 声明。")
            target = root / name
            target.write_text(code, encoding="utf-8", newline="")
            paths = [(name, target)]
        result = _run_audit(name, paths, use_llm)
    if save_history:
        try:
            record = history.Record(id=uuid4(), time=time.time_ns() // 1_000_000,
                                    **result.model_dump(mode="json"))
            history.save(wallet, record)
            result.history_id, result.history_time = record.id, record.time
        except (OSError, sqlite3.Error, ValueError) as exc:
            logger.error("history save failed (%s)", type(exc).__name__)
            result.history_error = "报告已生成，但未能保存到账户。请手动保存或导出。"
    logger.info("audit status=%s files=%d llm=%s findings=%d %.2fs",
                result.status, len(paths), result.llm_used, len(result.findings), time.monotonic() - start)
    return result


def _run_audit(name: str, paths: list[tuple[str, Path]], use_llm: bool) -> AuditResponse:
    tools_run, tools_skipped = set(), set()
    notes, files = [], []
    groups = {}
    members = {path: rel for rel, path in paths}
    for rel, path in paths:
        state = {"path": rel, "status": "failed", "llm_used": False, "rag_used": False}
        files.append(state)
        try:
            version = resolve_version(detect_pragma(path.read_text(encoding="utf-8")))
            state["solc"] = version
            if not ensure_installed(version):
                state["reason"] = "编译器准备失败。"
                notes.append(f"{rel} 未完成，无法准备 solc {version}。")
                continue
            report = audit(str(path), solc_version=version, use_llm=use_llm)
        except Exception as exc:
            logger.error("audit stopped (%s)", type(exc).__name__)
            full = isinstance(exc, OSError) and exc.errno == errno.ENOSPC
            state["reason"] = "磁盘空间不足，写入失败。" if full else "服务处理文件时发生异常，未生成结果。"
            notes.append(f"{rel} · {state['reason']}")
            continue
        tools_run.update(report.tools_run)
        tools_skipped.update(report.tools_skipped)
        label = rel if "slither" in report.tools_run else f"{rel} · solc {version}"
        notes.extend(f"{label} · {note}" for note in report.notes)
        if "slither" not in report.tools_run:
            state["reason"] = next(
                (note.removeprefix("slither 未完成 · ") for note in report.notes
                 if note.startswith(("slither 未完成", "未找到 Slither"))),
                "工具未返回有效结果，原因尚未确定。",
            )
            continue
        state.update(status="completed", llm_used=report.llm_used, rag_used=report.rag_used)
        for group in report.findings:
            # 导入文件可能出现在多个编译单元。优先保留该文件独立分析时的记录。
            loc = group.findings[0].location
            owner = members.get((path.parent / loc.file).resolve(), rel)
            for item in group.findings:
                item.location.file = owner
            group.location_ref = loc.as_ref()
            key = group.findings[0].fingerprint
            if key not in groups or owner == rel:
                groups[key] = group

    completed = sum(f["status"] == "completed" for f in files)
    if not completed:
        if "slither" in tools_skipped or not all(shutil.which(t) for t in ("slither", "solc", "solc-select")):
            raise IncompleteAudit(503, "静态分析工具不可用，请检查 Slither 和 solc 安装。", files)
        raise IncompleteAudit(422, "\n".join([
            f"静态分析未完成（0/{len(files)}），本次没有生成报告。",
            *notes,
        ]), files)
    status = "completed" if completed == len(files) else "partial"
    llm_count = sum(f["llm_used"] for f in files)
    rag_count = sum(f["rag_used"] for f in files)
    notes.insert(0, f"静态分析完成 {completed}/{len(files)} 个文件，模型参与 {llm_count} 个，知识库参与 {rag_count} 个。")
    findings = sorted(groups.values(), key=lambda f: (f.severity.rank, f.location_ref))
    tools = sorted(tools_run)
    return AuditResponse(
        contract=name, status=status, files=files,
        tools_run=tools, tools_skipped=sorted(tools_skipped - tools_run),
        llm_used=bool(llm_count), rag_used=bool(rag_count), notes=notes,
        findings=_serialize(findings),
        report_markdown=render_markdown(name, findings, tools, notes=notes, status=status, files=files),
    )
