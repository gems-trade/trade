"""
Async SQLite data layer for the bot and the Mini App API.
Uses aiosqlite directly (no ORM) to keep the project dependency-light and easy to read.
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


CREATE TABLE IF NOT EXISTS nft_items (
    nft_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    gift_slug       TEXT NOT NULL UNIQUE,
    gift_url        TEXT NOT NULL,
    name            TEXT NOT NULL,
    number          INTEGER NOT NULL,
    image_url       TEXT NOT NULL,
    owner           TEXT NOT NULL DEFAULT '',
    model_name      TEXT NOT NULL DEFAULT '',
    model_rarity    TEXT NOT NULL DEFAULT '',
    backdrop_name   TEXT NOT NULL DEFAULT '',
    backdrop_rarity TEXT NOT NULL DEFAULT '',
    symbol_name     TEXT NOT NULL DEFAULT '',
    symbol_rarity   TEXT NOT NULL DEFAULT '',
    created_by      INTEGER NOT NULL,
    created_at      INTEGER NOT NULL
);
"""

# A handful of sample items so the catalog isn't empty on first run.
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
            # keep username/first_name fresh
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
    """Adds (or subtracts, if negative) to the user's balance. Returns the new balance."""
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id)
        )
        await db.commit()
        cur = await db.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        (balance,) = await cur.fetchone()
        return balance


async def get_catalog() -> list[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM catalog WHERE is_active = 1 ORDER BY sort_order ASC, item_id ASC"
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def get_item(item_id: int) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM catalog WHERE item_id = ?", (item_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def record_purchase(user_id: int, item: dict[str, Any]) -> None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            """INSERT INTO purchases (user_id, item_id, item_name, price, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, item["item_id"], item["name"], item["price"], int(time.time())),
        )
        if item["stock"] >= 0:
            await db.execute(
                "UPDATE catalog SET stock = stock - 1 WHERE item_id = ?", (item["item_id"],)
            )
        await db.commit()


async def get_purchases(user_id: int, limit: int = 20) -> list[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM purchases WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def record_topup(user_id: int, stars_amount: int, charge_id: Optional[str]) -> None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            """INSERT INTO topups (user_id, stars_amount, telegram_payment_charge_id, created_at)
               VALUES (?, ?, ?, ?)""",
            (user_id, stars_amount, charge_id, int(time.time())),
        )
        await db.commit()


async def stats() -> dict[str, Any]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        (users_count,) = await cur.fetchone()
        cur = await db.execute("SELECT COALESCE(SUM(stars_amount), 0) FROM topups")
        (total_topups,) = await cur.fetchone()
        cur = await db.execute("SELECT COUNT(*) FROM purchases")
        (purchases_count,) = await cur.fetchone()
        return {
            "users": users_count,
            "total_topups_stars": total_topups,
            "purchases": purchases_count,
        }


async def create_nft_item(item: dict[str, Any], created_by: int) -> bool:
    """Save a collectible gift. Returns False when this gift was already added."""
    async with aiosqlite.connect(config.DB_PATH) as db:
        try:
            await db.execute(
                """INSERT INTO nft_items (
                    gift_slug, gift_url, name, number, image_url, owner,
                    model_name, model_rarity, backdrop_name, backdrop_rarity,
                    symbol_name, symbol_rarity, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    item["gift_slug"], item["gift_url"], item["name"], item["number"],
                    item["image_url"], item.get("owner", ""), item.get("model_name", ""),
                    item.get("model_rarity", ""), item.get("backdrop_name", ""),
                    item.get("backdrop_rarity", ""), item.get("symbol_name", ""),
                    item.get("symbol_rarity", ""), created_by, int(time.time()),
                ),
            )
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False


async def get_nft_item(gift_slug: str) -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM nft_items WHERE gift_slug = ?",
            (gift_slug,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_latest_nft_item() -> Optional[dict[str, Any]]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM nft_items ORDER BY created_at DESC, nft_id DESC LIMIT 1"
        )
        row = await cur.fetchone()
        return dict(row) if row else None
