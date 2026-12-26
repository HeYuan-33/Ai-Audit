"""钱包验签通过后注册账户，共用 SQLite 文件，账户表只记录地址和时间。"""

import sqlite3
import time
from contextlib import closing

from .config import PROJECT_ROOT

ACCOUNT_DIR = PROJECT_ROOT / "data" / "accounts"


def connect_db() -> sqlite3.Connection:
    ACCOUNT_DIR.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(ACCOUNT_DIR / "wallets.sqlite3", timeout=10)


def register_login(address: str) -> dict:
    now = int(time.time())
    with closing(connect_db()) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS wallets (
                address TEXT PRIMARY KEY,
                registered_at INTEGER NOT NULL,
                last_login_at INTEGER NOT NULL
            )
        """)
        created = db.execute(
            "INSERT INTO wallets VALUES (?, ?, ?) ON CONFLICT(address) DO NOTHING",
            (address, now, now),
        ).rowcount == 1
        if not created:
            db.execute("UPDATE wallets SET last_login_at=? WHERE address=?", (now, address))
        registered_at, = db.execute(
            "SELECT registered_at FROM wallets WHERE address=?", (address,)
        ).fetchone()
    return {"is_new": created, "registered_at": registered_at}
