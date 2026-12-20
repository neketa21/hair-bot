"""SQLite storage for bookings + free-slot calculation."""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta

import aiosqlite

WORKDAY_START_HOUR = 10
WORKDAY_END_HOUR = 20
SLOT_STEP_MINUTES = 30

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "barber.db"))
SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id     INTEGER NOT NULL,
    client_name   TEXT    NOT NULL,
    client_phone  TEXT    NOT NULL,
    master        TEXT    NOT NULL,
    service       TEXT    NOT NULL,
    service_id    INTEGER,
    service_name  TEXT,
    service_price INTEGER,
    service_duration INTEGER,
    start_time    TEXT    NOT NULL,
    end_time      TEXT    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'active',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_bookings_master_day
    ON bookings (master, start_time, status);
"""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        async with db.execute("PRAGMA table_info(bookings)") as cur:
            existing = {row[1] for row in await cur.fetchall()}
        for col, ddl in (
            ("service_id", "INTEGER"),
            ("service_name", "TEXT"),
            ("service_price", "INTEGER"),
            ("service_duration", "INTEGER"),
        ):
            if col not in existing:
                await db.execute(f"ALTER TABLE bookings ADD COLUMN {col} {ddl}")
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


async def get_free_slots(master: str, day: str, duration_min: int) -> list[str]:
    duration = timedelta(minutes=duration_min)
    now = datetime.now()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT start_time, end_time FROM bookings "
            "WHERE master = ? AND status = 'active' AND start_time LIKE ?",
            (master, f"{day}%"),
        ) as cursor:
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
    client_id: int,
    client_name: str,
    client_phone: str,
    master: str,
    service: str,
    service_id: int,
    service_name: str,
    service_price: int,
    service_duration: int,
    day: str,
    start_hhmm: str,
) -> bool:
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
                    return False

            await db.execute(
                "INSERT INTO bookings "
                "(client_id, client_name, client_phone, master, service, "
                " service_id, service_name, service_price, service_duration, "
                " start_time, end_time) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (client_id, client_name, client_phone, master, service,
                 service_id, service_name, service_price, service_duration,
                 start_s, end_s),
            )
            await db.commit()
            return True
        except Exception:
            await db.rollback()
            raise
