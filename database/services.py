"""Services, masters and prices storage."""
from __future__ import annotations

import aiosqlite

from .db import DB_PATH

DEFAULT_SERVICES = [
    {"key": "cut", "name": "Мужская стрижка", "description": "Классическая мужская стрижка", "price": 800, "duration": 60, "category": "Стрижки"},
    {"key": "cut_beard", "name": "Стрижка + борода", "description": "Стрижка и оформление бороды", "price": 1200, "duration": 90, "category": "Комплекс"},
    {"key": "beard", "name": "Оформление бороды", "description": "Коррекция и оформление бороды", "price": 700, "duration": 30, "category": "Борода"},
    {"key": "gray", "name": "Камуфляж седины", "description": "Тонирование седины", "price": 1200, "duration": 60, "category": "Стрижки"},
]

DEFAULT_MASTERS = [
    {"key": "ivan", "name": "Иван"},
    {"key": "sergey", "name": "Сергей"},
    {"key": "artem", "name": "Артём"},
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    price INTEGER NOT NULL DEFAULT 0,
    duration INTEGER NOT NULL DEFAULT 60,
    is_active INTEGER NOT NULL DEFAULT 1,
    category TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS masters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS service_masters (
    service_id INTEGER NOT NULL,
    master_key TEXT NOT NULL,
    PRIMARY KEY (service_id, master_key)
);
"""


def format_price(price: int) -> str:
    return f"{int(price):,}".replace(",", " ") + " ₽"


async def init_services_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)

        async with db.execute("SELECT COUNT(*) FROM services") as cur:
            services_count = (await cur.fetchone())[0]
        if services_count == 0:
            for s in DEFAULT_SERVICES:
                await db.execute(
                    "INSERT INTO services (key, name, description, price, duration, category) VALUES (?, ?, ?, ?, ?, ?)",
                    (s["key"], s["name"], s["description"], s["price"], s["duration"], s["category"]),
                )

        async with db.execute("SELECT COUNT(*) FROM masters") as cur:
            masters_count = (await cur.fetchone())[0]
        if masters_count == 0:
            for m in DEFAULT_MASTERS:
                await db.execute("INSERT OR IGNORE INTO masters (key, name) VALUES (?, ?)", (m["key"], m["name"]))

        async with db.execute("SELECT id FROM services") as cur:
            service_ids = [row[0] for row in await cur.fetchall()]
        async with db.execute("SELECT key FROM masters WHERE is_active = 1") as cur:
            master_keys = [row[0] for row in await cur.fetchall()]
        for sid in service_ids:
            async with db.execute("SELECT COUNT(*) FROM service_masters WHERE service_id = ?", (sid,)) as cur:
                if (await cur.fetchone())[0] == 0:
                    for mk in master_keys:
                        await db.execute("INSERT OR IGNORE INTO service_masters (service_id, master_key) VALUES (?, ?)", (sid, mk))

        async with db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='bookings'") as cur:
            has_bookings = await cur.fetchone() is not None
        if has_bookings:
            await db.execute("""
                UPDATE bookings
                SET service_id = COALESCE(service_id, (SELECT id FROM services WHERE services.key = bookings.service)),
                    service_name = COALESCE(service_name, (SELECT name FROM services WHERE services.key = bookings.service)),
                    service_price = COALESCE(service_price, (SELECT price FROM services WHERE services.key = bookings.service)),
                    service_duration = COALESCE(service_duration, (SELECT duration FROM services WHERE services.key = bookings.service))
                WHERE service_id IS NULL OR service_name IS NULL OR service_price IS NULL OR service_duration IS NULL
            """)
        await db.commit()


async def get_active_services(master_key: str | None = None) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if master_key:
            query = """
                SELECT s.* FROM services s
                JOIN service_masters sm ON sm.service_id = s.id
                WHERE s.is_active = 1 AND sm.master_key = ?
                ORDER BY s.id
            """
            params = (master_key,)
        else:
            query = "SELECT * FROM services WHERE is_active = 1 ORDER BY id"
            params = ()
        async with db.execute(query, params) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_all_services() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM services ORDER BY id") as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_service_by_key(key: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM services WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_service_by_id(service_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM services WHERE id = ?", (service_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_all_masters(active_only: bool = True) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM masters" + (" WHERE is_active = 1" if active_only else "") + " ORDER BY id"
        async with db.execute(query) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_master_by_key(key: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM masters WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_masters_for_service(service_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT m.* FROM masters m
            JOIN service_masters sm ON sm.master_key = m.key
            WHERE sm.service_id = ? AND m.is_active = 1
            ORDER BY m.id
        """, (service_id,)) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_service_masters_keys(service_id: int) -> list[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT master_key FROM service_masters WHERE service_id = ?", (service_id,)) as cur:
            return [row[0] for row in await cur.fetchall()]


async def set_service_masters(service_id: int, master_keys: list[str]) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM service_masters WHERE service_id = ?", (service_id,))
        for mk in master_keys:
            await db.execute("INSERT OR IGNORE INTO service_masters (service_id, master_key) VALUES (?, ?)", (service_id, mk))
        await db.commit()


async def update_service(service_id: int, field: str, value: object) -> None:
    allowed = {"name", "description", "price", "duration", "category"}
    if field not in allowed:
        raise ValueError(f"Field {field} is not allowed")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE services SET {field} = ? WHERE id = ?", (value, service_id))
        await db.commit()


async def toggle_service(service_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE services SET is_active = 1 - is_active WHERE id = ?", (service_id,))
        await db.commit()
        async with db.execute("SELECT is_active FROM services WHERE id = ?", (service_id,)) as cur:
            row = await cur.fetchone()
            return bool(row[0]) if row else False
