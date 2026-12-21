"""Планировщик мастеров: график, перерывы, исключения, блокировки, отпуска."""
from __future__ import annotations
from zoneinfo import ZoneInfo

from datetime import date, datetime, timedelta, timezone, time

import aiosqlite

from .db import DB_PATH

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
    weekday INTEGER,
    date TEXT,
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
    type TEXT NOT NULL DEFAULT 'vacation',
    reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS master_settings (
    master_key TEXT PRIMARY KEY,
    slot_step INTEGER NOT NULL DEFAULT 30,
    horizon_days INTEGER NOT NULL DEFAULT 30
);
"""


async def _ensure_tables(db: aiosqlite.Connection) -> None:
    await db.executescript(SCHEMA)


def _default_day(weekday: int) -> dict:
    if weekday == 6:
        return {"weekday": 6, "start_time": "10:00", "end_time": "18:00", "is_off": 1}
    if weekday == 5:
        return {"weekday": 5, "start_time": "10:00", "end_time": "18:00", "is_off": 0}
    return {"weekday": weekday, "start_time": "10:00", "end_time": "20:00", "is_off": 0}


async def init_schedule_db(masters: list[dict]) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        for m in masters:
            mk = m["key"]
            for wd in range(7):
                d = _default_day(wd)
                await db.execute(
                    "INSERT OR IGNORE INTO master_schedule (master_key, weekday, start_time, end_time, is_off) VALUES (?, ?, ?, ?, ?)",
                    (mk, wd, d["start_time"], d["end_time"], d["is_off"]),
                )
            await db.execute(
                "INSERT OR IGNORE INTO master_settings (master_key, slot_step, horizon_days) VALUES (?, ?, ?)",
                (mk, 30, 30),
            )
        await db.commit()


async def get_week_schedule(master_key: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_schedule WHERE master_key = ? ORDER BY weekday", (master_key,)) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
            if len(rows) < 7:
                have = {r["weekday"] for r in rows}
                for wd in range(7):
                    if wd not in have:
                        d = _default_day(wd)
                        await db.execute(
                            "INSERT OR IGNORE INTO master_schedule (master_key, weekday, start_time, end_time, is_off) VALUES (?, ?, ?, ?, ?)",
                            (master_key, wd, d["start_time"], d["end_time"], d["is_off"]),
                        )
                        rows.append(d)
                await db.commit()
                rows.sort(key=lambda x: x["weekday"])
            return rows


async def get_day_schedule(master_key: str, weekday: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_schedule WHERE master_key = ? AND weekday = ?", (master_key, weekday)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else _default_day(weekday)


async def set_day_schedule(master_key: str, weekday: int, start_time: str | None, end_time: str | None, is_off: bool) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        d = _default_day(weekday)
        await db.execute(
            "INSERT OR IGNORE INTO master_schedule (master_key, weekday, start_time, end_time, is_off) VALUES (?, ?, ?, ?, ?)",
            (master_key, weekday, d["start_time"], d["end_time"], d["is_off"]),
        )
        if is_off:
            await db.execute("UPDATE master_schedule SET is_off = 1 WHERE master_key = ? AND weekday = ?", (master_key, weekday))
        else:
            await db.execute(
                "UPDATE master_schedule SET is_off = 0, start_time = COALESCE(?, start_time), end_time = COALESCE(?, end_time) WHERE master_key = ? AND weekday = ?",
                (start_time, end_time, master_key, weekday),
            )
        await db.commit()


async def get_master_settings(master_key: str) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_settings WHERE master_key = ?", (master_key,)) as cur:
            row = await cur.fetchone()
            if row:
                return dict(row)
            return {"master_key": master_key, "slot_step": 30, "horizon_days": 30}


async def set_master_setting(master_key: str, field: str, value: int) -> None:
    if field not in ("slot_step", "horizon_days"):
        raise ValueError
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        await db.execute("INSERT OR IGNORE INTO master_settings (master_key) VALUES (?)", (master_key,))
        await db.execute(f"UPDATE master_settings SET {field} = ? WHERE master_key = ?", (value, master_key))
        await db.commit()


async def get_breaks(master_key: str, day: str) -> list[dict]:
    weekday = date.fromisoformat(day).weekday()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute(
            "SELECT * FROM master_breaks WHERE master_key = ? AND ((weekday IS NULL AND date IS NULL) OR (weekday = ? AND date IS NULL) OR (date = ? AND weekday IS NULL))",
            (master_key, weekday, day),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_all_breaks(master_key: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute(
            "SELECT * FROM master_breaks WHERE master_key = ? ORDER BY weekday IS NULL, weekday, date IS NULL, date",
            (master_key,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_break_by_id(break_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_breaks WHERE id = ?", (break_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def add_break(master_key: str, start_time: str, end_time: str, reason: str, weekday: int | None = None, day: str | None = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        cur = await db.execute(
            "INSERT INTO master_breaks (master_key, weekday, date, start_time, end_time, reason) VALUES (?, ?, ?, ?, ?, ?)",
            (master_key, weekday, day, start_time, end_time, reason),
        )
        await db.commit()
        return cur.lastrowid


async def delete_break(break_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        await db.execute("DELETE FROM master_breaks WHERE id = ?", (break_id,))
        await db.commit()


async def get_date_override(master_key: str, day: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_date_overrides WHERE master_key = ? AND date = ?", (master_key, day)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def set_date_override(master_key: str, day: str, start_time: str | None, end_time: str | None, is_off: bool, reason: str = "") -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        async with db.execute("SELECT id FROM master_date_overrides WHERE master_key = ? AND date = ?", (master_key, day)) as cur:
            row = await cur.fetchone()
        if row:
            await db.execute("UPDATE master_date_overrides SET start_time = ?, end_time = ?, is_off = ?, reason = ? WHERE id = ?", (start_time, end_time, 1 if is_off else 0, reason, row[0]))
        else:
            await db.execute("INSERT INTO master_date_overrides (master_key, date, start_time, end_time, is_off, reason) VALUES (?, ?, ?, ?, ?, ?)", (master_key, day, start_time, end_time, 1 if is_off else 0, reason))
        await db.commit()


async def delete_date_override(master_key: str, day: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        await db.execute("DELETE FROM master_date_overrides WHERE master_key = ? AND date = ?", (master_key, day))
        await db.commit()


async def get_blocks(master_key: str, day: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_time_blocks WHERE master_key = ? AND date = ? ORDER BY start_time", (master_key, day)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_all_blocks(master_key: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_time_blocks WHERE master_key = ? ORDER BY date, start_time", (master_key,)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_block_by_id(block_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_time_blocks WHERE id = ?", (block_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def add_block(master_key: str, day: str, start_time: str, end_time: str, reason: str = "") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        cur = await db.execute("INSERT INTO master_time_blocks (master_key, date, start_time, end_time, reason) VALUES (?, ?, ?, ?, ?)", (master_key, day, start_time, end_time, reason))
        await db.commit()
        return cur.lastrowid


async def delete_block(block_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        await db.execute("DELETE FROM master_time_blocks WHERE id = ?", (block_id,))
        await db.commit()


async def get_vacations(master_key: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_vacations WHERE master_key = ? ORDER BY date_from DESC", (master_key,)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_vacation_by_id(vacation_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_tables(db)
        async with db.execute("SELECT * FROM master_vacations WHERE id = ?", (vacation_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def is_on_vacation(master_key: str, day: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        async with db.execute("SELECT 1 FROM master_vacations WHERE master_key = ? AND date_from <= ? AND date_to >= ?", (master_key, day, day)) as cur:
            return await cur.fetchone() is not None


async def add_vacation(master_key: str, date_from: str, date_to: str, kind: str, reason: str = "") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        cur = await db.execute("INSERT INTO master_vacations (master_key, date_from, date_to, type, reason) VALUES (?, ?, ?, ?, ?)", (master_key, date_from, date_to, kind, reason))
        await db.commit()
        return cur.lastrowid


async def delete_vacation(vacation_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_tables(db)
        await db.execute("DELETE FROM master_vacations WHERE id = ?", (vacation_id,))
        await db.commit()


async def get_bookings_in_interval(master_key: str, day: str, start_hhmm: str, end_hhmm: str) -> list[dict]:
    """Возвращает активные записи мастера на дату, пересекающиеся с интервалом."""
    from .db import get_bookings_for_day
    bookings = await get_bookings_for_day(day, master_key)
    start_dt = datetime.strptime(f"{day} {start_hhmm}", "%Y-%m-%d %H:%M")
    end_dt = datetime.strptime(f"{day} {end_hhmm}", "%Y-%m-%d %H:%M")
    result = []
    for b in bookings:
        b_start = datetime.strptime(b["start_time"], "%Y-%m-%d %H:%M")
        b_end = datetime.strptime(b["end_time"], "%Y-%m-%d %H:%M")
        if b_start < end_dt and b_end > start_dt:
            result.append(b)
    return result


async def get_bookings_in_window(master_key: str, date_from: str, date_to: str) -> list[dict]:
    """Все активные записи мастера в диапазоне дат (включительно)."""
    from .db import get_bookings_for_day
    result: list[dict] = []
    d_start = date.fromisoformat(date_from)
    d_end = date.fromisoformat(date_to)
    current = d_start
    while current <= d_end:
        day = current.isoformat()
        bookings = await get_bookings_for_day(day, master_key)
        result.extend(bookings)
        current += timedelta(days=1)
    return result


async def get_bookings_in_recurring_interval(
    master_key: str,
    weekday: int | None,
    start_hhmm: str,
    end_hhmm: str,
    days_ahead: int = 60,
) -> list[dict]:
    """Записи, пересекающиеся с регулярным перерывом.
    weekday=None — ежедневно; weekday=0..6 — конкретный день недели.
    """
    from .db import get_bookings_for_day
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date()
    result: list[dict] = []
    for offset in range(days_ahead):
        d = today + timedelta(days=offset)
        if weekday is not None and d.weekday() != weekday:
            continue
        day = d.isoformat()
        bookings = await get_bookings_for_day(day, master_key)
        start_dt = datetime.strptime(f"{day} {start_hhmm}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{day} {end_hhmm}", "%Y-%m-%d %H:%M")
        for b in bookings:
            b_start = datetime.strptime(b["start_time"], "%Y-%m-%d %H:%M")
            b_end = datetime.strptime(b["end_time"], "%Y-%m-%d %H:%M")
            if b_start < end_dt and b_end > start_dt:
                result.append(b)
    return result
