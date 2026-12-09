import time
from pathlib import Path
from typing import Any, Optional
import aiosqlite
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    balance INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS scam_invoices (
    token TEXT PRIMARY KEY,
    image_url TEXT NOT NULL,
    collection_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    bg_name TEXT NOT NULL,
    symbol_name TEXT NOT NULL,
    price INTEGER NOT NULL,
    is_used INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
"""

async def init_db() -> None:
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()

async def get_or_create_user(user_id: int, username: Optional[str], first_name: Optional[str]) -> dict[str, Any]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            await db.execute(
                "INSERT INTO users (user_id, username, first_name, balance, created_at) VALUES (?, ?, ?, 0, ?)",
                (user_id, username, first_name, int(time.time())),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        else:
            await db.execute("UPDATE users SET username = ?, first_name = ? WHERE user_id = ?", (username, first_name, user_id))
            await db.commit()
        return dict(row)

async def add_balance(user_id: int, amount: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()
        cur = await db.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        (balance,) = await cur.fetchone()
        return balance

async def record_topup(user_id: int, stars_amount: int, charge_id: Optional[str]) -> None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO topups (user_id, stars_amount, telegram_payment_charge_id, created_at) VALUES (?, ?, ?, ?)",
            (user_id, stars_amount, charge_id, int(time.time())),
        )
        await db.commit()

# ===== ФЕЙКОВЫЕ ИНВОЙСЫ =====
async def create_scam_invoice(token: str, image_url: str, collection: str, model: str, bg: str, symbol: str, price: int) -> None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            """INSERT INTO scam_invoices (token, image_url, collection_name, model_name, bg_name, symbol_name, price, created_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (token, image_url, collection, model, bg, symbol, price, int(time.time()))
        )
        await db.commit()

async def get_scam_invoice(token: str) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM scam_invoices WHERE token = ? AND is_used = 0", (token,))
        row = await cur.fetchone()
        return dict(row) if row else None
