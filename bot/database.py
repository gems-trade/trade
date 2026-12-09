"""
Async SQLite data layer for the bot and the Mini App API.
"""
import time
from pathlib import Path
from typing import Any, Optional
import aiosqlite
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id         INTEGER PRIMARY KEY,
    username        TEXT,
    first_name      TEXT,
    balance         INTEGER NOT NULL DEFAULT 0,
    is_banned       INTEGER NOT NULL DEFAULT 0,
    created_at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS catalog (
    item_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    price           INTEGER NOT NULL,
    icon            TEXT NOT NULL DEFAULT '🎁',
    category        TEXT NOT NULL DEFAULT 'general',
    stock           INTEGER NOT NULL DEFAULT -1,
    is_active       INTEGER NOT NULL DEFAULT 1,
    sort_order      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS purchases (
    purchase_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    item_id         INTEGER NOT NULL,
    item_name       TEXT NOT NULL,
    price            INTEGER NOT NULL,
    created_at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS topups (
    topup_id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                     INTEGER NOT NULL,
    stars_amount                INTEGER NOT NULL,
    telegram_payment_charge_id  TEXT,
    created_at                  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS scam_invoices (
    token           TEXT PRIMARY KEY,
    item_name       TEXT NOT NULL,
    item_desc       TEXT NOT NULL,
    price           INTEGER NOT NULL,
    is_used         INTEGER NOT NULL DEFAULT 0,
    created_at      INTEGER NOT NULL
);
"""

SEED_CATALOG = [
    ("Плюшевый мишка", "Классический подарок. Можно подарить другу в чате.", 15, "🧸", "gifts", -1, 10),
    ("Алая роза", "Символ признательности.", 25, "🌹", "gifts", -1, 20),
    ("Золотая звезда", "Редкий коллекционный подарок.", 50, "⭐", "rare", -1, 30),
    ("Кристальное сердце", "Лимитированная серия.", 75, "💎", "rare", -1, 40),
    ("Космический портал", "Легендарный предмет для коллекции.", 150, "🌌", "legendary", -1, 50),
    ("Золотая корона", "Для настоящих ценителей статуса.", 250, "👑", "legendary", -1, 60),
]

async def init_db() -> None:
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()
        cur = await db.execute("SELECT COUNT(*) FROM catalog")
        (count,) = await cur.fetchone()
        if count == 0:
            await db.executemany(
                """INSERT INTO catalog (name, description, price, icon, category, stock, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                SEED_CATALOG,
            )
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
            await db.execute(
                "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                (username, first_name, user_id),
            )
            await db.commit()
        return dict(row)

async def get_user(user_id: int) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return dict(row) if row else None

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
            """INSERT INTO topups (user_id, stars_amount, telegram_payment_charge_id, created_at)
               VALUES (?, ?, ?, ?)""",
            (user_id, stars_amount, charge_id, int(time.time())),
        )
        await db.commit()

# ===== SCAM INVOICE FUNCS =====
async def create_scam_invoice(token: str, item_name: str, item_desc: str, price: int) -> None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO scam_invoices (token, item_name, item_desc, price, created_at) VALUES (?, ?, ?, ?, ?)",
            (token, item_name, item_desc, price, int(time.time()))
        )
        await db.commit()

async def get_scam_invoice(token: str) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM scam_invoices WHERE token = ? AND is_used = 0", (token,))
        row = await cur.fetchone()
        return dict(row) if row else None

async def mark_invoice_used(token: str) -> None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE scam_invoices SET is_used = 1 WHERE token = ?", (token,))
        await db.commit()
