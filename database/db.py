"""SQLite storage for bookings + free-slot calculation."""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta

import aiosqlite

WORKDAY_START_HOUR = 10
WORKDAY_END_HOUR = 20
SLOT_STEP_MINUTES = 30

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "barber.db"))

MONTHS_RU = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


def format_date_ru(iso_day: str) -> str:
    d = date.fromisoformat(iso_day)
    return f"{d.day} {MONTHS_RU[d.month - 1]}"


SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS bookings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id     INTEGER,
    client_name   TEXT    NOT NULL,
    client_phone  TEXT,
    master        TEXT    NOT NULL,
    service       TEXT    NOT NULL,
    service_id    INTEGER,
    service_name  TEXT,
    service_price INTEGER,
    service_duration INTEGER,
    start_time    TEXT    NOT NULL,
    end_time      TEXT    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'active',
    source        TEXT    NOT NULL DEFAULT 'telegram',
    comment       TEXT,
    created_by    INTEGER,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_bookings_master_day
    ON bookings (master, start_time, status);
"""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='bookings'") as cur:
            has_table = await cur.fetchone() is not None
        if not has_table:
            await db.executescript(SCHEMA_V2)
            await db.commit()
            return

        async with db.execute("PRAGMA table_info(bookings)") as cur:
            cols = {row[1] for row in await cur.fetchall()}
        if "source" not in cols:
            await db.executescript("""
                CREATE TABLE bookings_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER,
                    client_name TEXT NOT NULL,
                    client_phone TEXT,
                    master TEXT NOT NULL,
                    service TEXT NOT NULL,
                    service_id INTEGER,
                    service_name TEXT,
                    service_price INTEGER,
                    service_duration INTEGER,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    source TEXT NOT NULL DEFAULT 'telegram',
                    comment TEXT,
                    created_by INTEGER,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                INSERT INTO bookings_v2
                (id, client_id, client_name, client_phone, master, service,
                 service_id, service_name, service_price, service_duration,
                 start_time, end_time, status, created_at)
                SELECT id, client_id, client_name, client_phone, master, service,
                       service_id, service_name, service_price, service_duration,
                       start_time, end_time, status, created_at
                FROM bookings;
                DROP TABLE bookings;
                ALTER TABLE bookings_v2 RENAME TO bookings;
                CREATE INDEX IF NOT EXISTS idx_bookings_master_day
                    ON bookings (master, start_time, status);
            """)
        await db.commit()


def _to_dt(day: str, hhmm: str) -> datetime:
    h, m = hhmm.split(":")
    return datetime.combine(date.fromisoformat(day), time(int(h), int(m)))


def _to_db(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def _all_slot_starts(day: str, duration_min: int) -> list[datetime]:
    day_start = datetime.combine(date.fromisoformat(day), time(WORKDAY_START_HOUR, 0))
    day_end = datetime.combine(date.fromisoformat(day), time(WORKDAY_END_HOUR, 0))
    duration = timedelta(minutes=duration_min)
    slots: list[datetime] = []
    cursor = day_start
    while cursor + duration <= day_end:
        slots.append(cursor)
        cursor += timedelta(minutes=SLOT_STEP_MINUTES)
    return slots


async def get_free_slots(master: str, day: str, duration_min: int, exclude_id: int | None = None) -> list[str]:
    duration = timedelta(minutes=duration_min)
    now = datetime.now()
    async with aiosqlite.connect(DB_PATH) as db:
        query = "SELECT start_time, end_time FROM bookings WHERE master = ? AND status = 'active' AND start_time LIKE ?"
        params: list = [master, f"{day}%"]
        if exclude_id is not None:
            query += " AND id != ?"
            params.append(exclude_id)
        async with db.execute(query, params) as cursor:
            busy = [
                (datetime.strptime(row[0], "%Y-%m-%d %H:%M"),
                 datetime.strptime(row[1], "%Y-%m-%d %H:%M"))
                for row in await cursor.fetchall()
            ]
    free: list[str] = []
    for start in _all_slot_starts(day, duration_min):
        end = start + duration
        if start < now:
            continue
        if any(start < b_end and end > b_start for b_start, b_end in busy):
            continue
        free.append(start.strftime("%H:%M"))
    return free


async def create_booking(
    *,
    client_id: int | None,
    client_name: str,
    client_phone: str | None,
    master: str,
    service: str,
    service_id: int,
    service_name: str,
    service_price: int,
    service_duration: int,
    day: str,
    start_hhmm: str,
    source: str = "telegram",
    comment: str | None = None,
    created_by: int | None = None,
) -> int | None:
    start_dt = _to_dt(day, start_hhmm)
    end_dt = start_dt + timedelta(minutes=service_duration)
    start_s = _to_db(start_dt)
    end_s = _to_db(end_dt)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute(
                "SELECT 1 FROM bookings "
                "WHERE master = ? AND status = 'active' "
                "  AND start_time < ? AND end_time > ?",
                (master, end_s, start_s),
            ) as cursor:
                if await cursor.fetchone() is not None:
                    await db.rollback()
                    return None

            cur = await db.execute(
                "INSERT INTO bookings "
                "(client_id, client_name, client_phone, master, service, "
                " service_id, service_name, service_price, service_duration, "
                " start_time, end_time, source, comment, created_by) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (client_id, client_name, client_phone, master, service,
                 service_id, service_name, service_price, service_duration,
                 start_s, end_s, source, comment, created_by),
            )
            new_id = cur.lastrowid
            await db.commit()
            return new_id
        except Exception:
            await db.rollback()
            raise


async def get_booking_by_id(booking_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_bookings_for_day(day: str, master: str | None = None) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM bookings WHERE start_time LIKE ? AND status = 'active'"
        params: list = [f"{day}%"]
        if master:
            query += " AND master = ?"
            params.append(master)
        query += " ORDER BY start_time"
        async with db.execute(query, params) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_all_bookings(limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT COUNT(*) FROM bookings") as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT * FROM bookings ORDER BY start_time DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ) as cur:
            rows = [dict(row) for row in await cur.fetchall()]
        return rows, total


async def cancel_booking(booking_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            booking = dict(row)
        if booking["status"] != "active":
            return None
        await db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        await db.commit()
        return booking


async def reschedule_booking(booking_id: int, new_day: str, new_start_hhmm: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row or row["status"] != "active":
                return False
            booking = dict(row)

        duration = booking["service_duration"] or 60
        start_dt = _to_dt(new_day, new_start_hhmm)
        end_dt = start_dt + timedelta(minutes=duration)
        start_s = _to_db(start_dt)
        end_s = _to_db(end_dt)

        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute(
                "SELECT 1 FROM bookings "
                "WHERE master = ? AND status = 'active' AND id != ? "
                "  AND start_time < ? AND end_time > ?",
                (booking["master"], booking_id, end_s, start_s),
            ) as cur:
                if await cur.fetchone() is not None:
                    await db.rollback()
                    return False
            await db.execute(
                "UPDATE bookings SET start_time = ?, end_time = ? WHERE id = ?",
                (start_s, end_s, booking_id),
            )
            await db.commit()
            return True
        except Exception:
            await db.rollback()
            raise


async def update_booking_field(booking_id: int, field: str, value: object) -> None:
    allowed = {"client_name", "client_phone", "comment"}
    if field not in allowed:
        raise ValueError(f"Field {field} is not allowed")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE bookings SET {field} = ? WHERE id = ?", (value, booking_id))
        await db.commit()
