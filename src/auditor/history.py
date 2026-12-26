"""按已验证的钱包地址保存报告快照和人工复核状态。"""

import json
import time
from contextlib import closing, contextmanager
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from .accounts import connect_db
from .merge import MergedFinding

Decision = Literal["pending", "confirmed", "repairing", "verifying", "dismissed", "fixed"]


class ReviewUpdate(BaseModel):
    index: int = Field(ge=0)
    state: Decision
    note: str = Field(default="", max_length=500)


class ReviewEvent(ReviewUpdate):
    previous: Decision
    at: int = Field(ge=0, le=8640000000000000)


class ProjectUpdate(BaseModel):
    project: str = Field(max_length=200)
    version: str = Field(max_length=64)


class FileResult(BaseModel):
    path: str
    status: Literal["completed", "failed"]
    solc: str | None = None
    reason: str | None = None
    llm_used: bool = False
    rag_used: bool = False


class DisplayFinding(MergedFinding):
    display_category: str | None = None


class Record(BaseModel):
    id: UUID
    time: int = Field(ge=0, le=8640000000000000)
    contract: str = Field(min_length=1, max_length=200)
    status: Literal["completed", "partial"]
    findings: list[DisplayFinding]
    files: list[FileResult] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    llm_used: bool
    report_markdown: str
    decisions: dict[int, Decision] = Field(default_factory=dict)
    project: str = Field(default="", max_length=200)
    version: str = Field(default="", max_length=64)
    activity: list[ReviewEvent] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_indices(self):
        if any(i < 0 or i >= len(self.findings) for i in self.decisions) or any(
            event.index >= len(self.findings) for event in self.activity
        ):
            raise ValueError("复核序号超出报告范围")
        return self


@contextmanager
def database():
    with closing(connect_db()) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS audit_history (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                wallet TEXT NOT NULL,
                report_id TEXT NOT NULL,
                snapshot TEXT NOT NULL,
                finding_count INTEGER NOT NULL,
                decisions TEXT NOT NULL,
                UNIQUE(wallet, report_id)
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS history_wallet_seq ON audit_history(wallet, seq DESC)")
        yield db


def save(wallet: str, record: Record) -> dict:
    # 仅保存报告展示字段，排除原工具输出与嵌套明细。
    snapshot = record.model_dump_json(exclude={"decisions": True, "findings": {"__all__": {"findings"}}})
    key = (wallet, str(record.id))
    with database() as db:
        db.execute("""
            INSERT INTO audit_history(wallet, report_id, snapshot, finding_count, decisions)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT(wallet, report_id) DO NOTHING
        """, (*key, snapshot, len(record.findings), json.dumps(record.decisions)))
        # 重试保存不能覆盖已更新的复核状态。
        stored, decisions = db.execute(
            "SELECT snapshot, decisions FROM audit_history WHERE wallet=? AND report_id=?", key
        ).fetchone()
    return {**json.loads(stored), "decisions": json.loads(decisions)}


def page(wallet: str, before: int | None, limit: int) -> dict:
    items = []
    cursor = None
    with database() as db:
        rows = db.execute("""
            SELECT seq, snapshot, decisions FROM audit_history
            WHERE wallet=? AND seq < ? ORDER BY seq DESC LIMIT ?
        """, (wallet, before if before is not None else 2**63 - 1, limit + 1))
        for seq, snapshot, decisions in rows:
            if len(items) == limit:
                return {"items": items, "next": cursor}
            items.append({**json.loads(snapshot), "decisions": json.loads(decisions)})
            cursor = seq
    return {"items": items, "next": None}


def update_record(wallet: str, report_id: UUID, update: ReviewUpdate | ProjectUpdate) -> dict | None:
    key = (wallet, str(report_id))
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT finding_count, decisions, snapshot FROM audit_history WHERE wallet=? AND report_id=?", key
        ).fetchone()
        if row is None:
            return None
        decisions = json.loads(row[1])
        snapshot = json.loads(row[2])
        if isinstance(update, ProjectUpdate):
            snapshot.update(project=update.project.strip(), version=update.version.strip())
        else:
            if update.index >= row[0]:
                return None
            index = str(update.index)
            previous = decisions.get(index, "pending")
            note = update.note.strip()
            if previous != update.state or note:
                snapshot.setdefault("activity", []).append(dict(
                    index=update.index, previous=previous, state=update.state,
                    at=time.time_ns() // 1_000_000, note=note,
                ))
            decisions[index] = update.state
        db.execute("UPDATE audit_history SET decisions=?, snapshot=? WHERE wallet=? AND report_id=?",
                   (json.dumps(decisions), json.dumps(snapshot, ensure_ascii=False), *key))
        return dict(decisions=decisions, activity=snapshot.get("activity", []),
                    project=snapshot.get("project", ""), version=snapshot.get("version", ""))


def remove(wallet: str, report_id: UUID) -> bool:
    with database() as db:
        return db.execute("DELETE FROM audit_history WHERE wallet=? AND report_id=?",
                          (wallet, str(report_id))).rowcount == 1
