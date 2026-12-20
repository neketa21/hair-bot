"""Планировщик мастеров: график, перерывы, исключения, блокировки, отпуска."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import aiosqlite

from .db import DB_PATH

# weekday: 0=Пн ... 6=Вс

SCHEMA = """
CREATE TABLE IF NOT EXISTS master_schedule (
    master_key TEXT NOT NULL,
    weekday INTEGER NOT NULL,
    start_time TEXT NOT NULL DEFAULT '10:00',
    end_time TEXT NOT NULL DEFAULT '20:00',
    is_off INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (master_key, weekday)
);
CREATE TABLE IF NOT EXISTS master_breaks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    master_key TEXT NOT NULL,
    weekday INTEGER,           -- NULL = все дни
    date TEXT,                 -- NULL = регулярный перерыв
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS master_date_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    master_key TEXT NOT NULL,
    date TEXT NOT NULL,
    start_time TEXT,
    end_time TEXT,
    is_off INTEGER NOT NULL DEFAULT 0,
    reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS master_time_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    master_key TEXT NOT NULL,
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS master_vacations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    master_key TEXT NOT NULL,
    date_from TEXT NOT NULL,
    date_to TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'vacation',   -- vacation | sick
    reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS master_settings (
    master_key TEXT PRIMARY KEY,
    slot_step INTEGER NOT NULL DEFAULT 30,
    horizon_days INTEGER NOT NULL DEFAULT 30
);
"""

DEFAULT_DAY = {"start": "10:00", "end": "20:00", "off": 0}
DEFAULT_SAT = {"start": "10:00", "end": "18:00", "off": 0}
DEFAULT_SUN = {"start": "10:00", "end": "18:00", "off": 1}


async def init_schedule_db(masters: list[dict]) -> None:
    """Создаёт таблицы и дефолтные графики/настройки для мастеров."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)

        for m in masters:
            mk = m["key"]
            async with db.execute("SELECT COUNT(*) FROM master_schedule WHERE master_key = ?", (mk,)) as cur:
                if (await cur.fetchone())[0] == 0:
                    for wd in range(7):
                        if wd == 6:
                            d = DEFAULT_SUN
                        elif wd == 5:
                            d = DEFAULT_SAT
                        else:
                            d = DEFAULT_DAY
                        await db.execute(
                            "INSERT OR IGNORE INTO master_schedule (master_key, weekday, start_time, end_time, is_off) VALUES (?, ?, ?, ?, ?)",
                            (mk, wd, d["start"], d["end"], d["off"]),
                        )
            await db.execute(
                "INSERT OR IGNORE INTO master_settings (master_key, slot_step, horizon_days) VALUES (?, ?, ?)",
                (mk, 30, 30),
            )
        await db.commit()


# ---------- Недельный график ----------

async def get_week_schedule(master_key: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM master_schedule WHERE master_key = ? ORDER BY weekday", (master_key,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_day_schedule(master_key: str, weekday: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM master_schedule WHERE master_key = ? AND weekday = ?",
            (master_key, weekday),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def set_day_schedule(master_key: str, weekday: int, start_time: str | None, end_time: str | None, is_off: bool) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        if is_off:
            await db.execute(
                "UPDATE master_schedule SET is_off = 1 WHERE master_key = ? AND weekday = ?",
                (master_key, weekday),
            )
        else:
            await db.execute(
                """UPDATE master_schedule
                   SET is_off = 0, start_time = COALESCE(?, start_time), end_time = COALESCE(?, end_time)
                   WHERE master_key = ? AND weekday = ?""",
                (start_time, end_time, master_key, weekday),
            )
        await db.commit()


# ---------- Настройки ----------

async def get_master_settings(master_key: str) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM master_settings WHERE master_key = ?", (master_key,)) as cur:
            row = await cur.fetchone()
            if row:
                return dict(row)
            return {"master_key": master_key, "slot_step": 30, "horizon_days": 30}


async def set_master_setting(master_key: str, field: str, value: int) -> None:
    if field not in ("slot_step", "horizon_days"):
        raise ValueError
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"UPDATE master_settings SET {field} = ? WHERE master_key = ?",
            (value, master_key),
        )
        await db.commit()


# ---------- Перерывы ----------

async def get_breaks(master_key: str, day: str) -> list[dict]:
    """Возвращает перерывы, действующие на дату."""
    weekday = date.fromisoformat(day).weekday()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT * FROM master_breaks WHERE master_key = ?
               AND ((weekday IS NULL AND date IS NULL)
                    OR (weekday = ? AND date IS NULL)
                    OR (date = ? AND weekday IS NULL))""",
            (master_key, weekday, day),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def add_break(master_key: str, start_time: str, end_time: str, reason: str,
                    weekday: int | None = None, day: str | None = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO master_breaks (master_key, weekday, date, start_time, end_time, reason) VALUES (?, ?, ?, ?, ?, ?)",
            (master_key, weekday, day, start_time, end_time, reason),
        )
        await db.commit()
        return cur.lastrowid


async def delete_break(break_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM master_breaks WHERE id = ?", (break_id,))
        await db.commit()


# ---------- Исключения на дату ----------

async def get_date_override(master_key: str, day: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM master_date_overrides WHERE master_key = ? AND date = ?",
            (master_key, day),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def set_date_override(master_key: str, day: str, start_time: str | None,
                            end_time: str | None, is_off: bool, reason: str = "") -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id FROM master_date_overrides WHERE master_key = ? AND date = ?",
            (master_key, day),
        ) as cur:
            row = await cur.fetchone()
        if row:
            await db.execute(
                "UPDATE master_date_overrides SET start_time = ?, end_time = ?, is_off = ?, reason = ? WHERE id = ?",
                (start_time, end_time, 1 if is_off else 0, reason, row[0]),
            )
        else:
            await db.execute(
                "INSERT INTO master_date_overrides (master_key, date, start_time, end_time, is_off, reason) VALUES (?, ?, ?, ?, ?, ?)",
                (master_key, day, start_time, end_time, 1 if is_off else 0, reason),
            )
        await db.commit()


async def delete_date_override(master_key: str, day: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM master_date_overrides WHERE master_key = ? AND date = ?",
            (master_key, day),
        )
        await db.commit()


# ---------- Блокировки времени ----------

async def get_blocks(master_key: str, day: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM master_time_blocks WHERE master_key = ? AND date = ? ORDER BY start_time",
            (master_key, day),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def add_block(master_key: str, day: str, start_time: str, end_time: str, reason: str = "") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO master_time_blocks (master_key, date, start_time, end_time, reason) VALUES (?, ?, ?, ?, ?)",
            (master_key, day, start_time, end_time, reason),
        )
        await db.commit()
        return cur.lastrowid


async def delete_block(block_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM master_time_blocks WHERE id = ?", (block_id,))
        await db.commit()


# ---------- Отпуска / больничные ----------

async def get_vacations(master_key: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM master_vacations WHERE master_key = ? ORDER BY date_from DESC", (master_key,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def is_on_vacation(master_key: str, day: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM master_vacations WHERE master_key = ? AND date_from <= ? AND date_to >= ?",
            (master_key, day, day),
        ) as cur:
            return await cur.fetchone() is not None


async def add_vacation(master_key: str, date_from: str, date_to: str, kind: str, reason: str = "") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO master_vacations (master_key, date_from, date_to, type, reason) VALUES (?, ?, ?, ?, ?)",
            (master_key, date_from, date_to, kind, reason),
        )
        await db.commit()
        return cur.lastrowid


async def delete_vacation(vacation_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM master_vacations WHERE id = ?", (vacation_id,))
        await db.commit()