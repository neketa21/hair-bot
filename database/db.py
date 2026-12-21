"""SQLite storage for bookings + free-slot calculation."""
from __future__ import annotations
from zoneinfo import ZoneInfo

import os
from datetime import date, datetime, time, timedelta, timezone

import aiosqlite

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "barber.db"))

MONTHS_RU = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]

STATUS_LABELS = {
    "pending": "🟡 Ожидает подтверждения",
    "confirmed": "🟢 Подтверждена",
    "completed": "✅ Завершена",
    "cancelled": "🔴 Отменена",
    "no_show": "⚫ Клиент не пришёл",
}

ACTIVE_STATUSES = ("pending", "confirmed")


def format_date_ru(iso_day: str) -> str:
    d = date.fromisoformat(iso_day)
    return f"{d.day} {MONTHS_RU[d.month - 1]}"


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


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
    status        TEXT    NOT NULL DEFAULT 'confirmed',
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
                    status TEXT NOT NULL DEFAULT 'confirmed',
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
        # миграция статусов: active -> confirmed
        await db.execute("UPDATE bookings SET status = 'confirmed' WHERE status = 'active'")
        await db.commit()


def _to_dt(day: str, hhmm: str) -> datetime:
    h, m = hhmm.split(":")
    return datetime.combine(date.fromisoformat(day), time(int(h), int(m)))


def _to_db(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


async def get_free_slots(master: str, day: str, duration_min: int, exclude_id: int | None = None) -> list[str]:
    from datetime import datetime as _dt, time as _time
    from .schedule import (
        get_breaks, get_blocks, get_date_override, get_day_schedule,
        get_master_settings, is_on_vacation,
    )

    date_obj = date.fromisoformat(day)
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date()
    if date_obj < today:
        return []

    settings = await get_master_settings(master)
    if date_obj > today + timedelta(days=settings["horizon_days"]):
        return []

    if await is_on_vacation(master, day):
        return []

    override = await get_date_override(master, day)
    if override:
        if override["is_off"]:
            return []
        work_start = override["start_time"]
        work_end = override["end_time"]
    else:
        day_sched = await get_day_schedule(master, date_obj.weekday())
        if not day_sched or day_sched["is_off"]:
            return []
        work_start = day_sched["start_time"]
        work_end = day_sched["end_time"]

    def _t(s: str) -> _time:
        h, m = s.split(":")
        return _time(int(h), int(m))

    start_dt = _dt.combine(date_obj, _t(work_start))
    end_dt = _dt.combine(date_obj, _t(work_end))
    duration = timedelta(minutes=duration_min)
    step = settings["slot_step"]

    async with aiosqlite.connect(DB_PATH) as db:
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        query = f"SELECT start_time, end_time FROM bookings WHERE master = ? AND status IN ({placeholders}) AND start_time LIKE ?"
        params: list = [master, *ACTIVE_STATUSES, f"{day}%"]
        if exclude_id is not None:
            query += " AND id != ?"
            params.append(exclude_id)
        async with db.execute(query, params) as cursor:
            busy = [
                (_dt.strptime(row[0], "%Y-%m-%d %H:%M"),
                 _dt.strptime(row[1], "%Y-%m-%d %H:%M"))
                for row in await cursor.fetchall()
            ]

    now = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)
    breaks = await get_breaks(master, day)
    blocks = await get_blocks(master, day)

    def _intersect(start, end, intervals):
        return any(start < i_end and end > i_start for i_start, i_end in intervals)

    break_iv = [(_dt.combine(date_obj, _t(b["start_time"])), _dt.combine(date_obj, _t(b["end_time"]))) for b in breaks]
    block_iv = [(_dt.combine(date_obj, _t(b["start_time"])), _dt.combine(date_obj, _t(b["end_time"]))) for b in blocks]

    free: list[str] = []
    cur_start = start_dt
    while cur_start + duration <= end_dt:
        cur_end = cur_start + duration
        if cur_start >= now:
            if not _intersect(cur_start, cur_end, busy) \
               and not _intersect(cur_start, cur_end, break_iv) \
               and not _intersect(cur_start, cur_end, block_iv):
                free.append(cur_start.strftime("%H:%M"))
        cur_start += timedelta(minutes=step)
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
    status: str = "confirmed",
) -> int | None:
    start_dt = _to_dt(day, start_hhmm)
    end_dt = start_dt + timedelta(minutes=service_duration)
    start_s = _to_db(start_dt)
    end_s = _to_db(end_dt)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
            async with db.execute(
                f"SELECT 1 FROM bookings WHERE master = ? AND status IN ({placeholders}) AND start_time < ? AND end_time > ?",
                (master, *ACTIVE_STATUSES, end_s, start_s),
            ) as cursor:
                if await cursor.fetchone() is not None:
                    await db.rollback()
                    return None

            cur = await db.execute(
                "INSERT INTO bookings (client_id, client_name, client_phone, master, service, service_id, service_name, service_price, service_duration, start_time, end_time, status, source, comment, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (client_id, client_name, client_phone, master, service, service_id, service_name, service_price, service_duration, start_s, end_s, status, source, comment, created_by),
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
        query = "SELECT * FROM bookings WHERE start_time LIKE ? AND status NOT IN ('cancelled','no_show')"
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
        async with db.execute("SELECT * FROM bookings ORDER BY start_time DESC LIMIT ? OFFSET ?", (limit, offset)) as cur:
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
        if booking["status"] not in ACTIVE_STATUSES:
            return None
        await db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        await db.commit()
        return booking


async def cancel_booking_by_client(booking_id: int, client_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            booking = dict(row)
        if booking["client_id"] != client_id:
            return None
        if booking["status"] not in ACTIVE_STATUSES:
            return None
        if booking["start_time"] <= datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M"):
            return None
        await db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        await db.commit()
        return booking


async def reschedule_booking(booking_id: int, new_day: str, new_start_hhmm: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row or row["status"] not in ACTIVE_STATUSES:
                return False
            booking = dict(row)

        duration = booking["service_duration"] or 60
        start_dt = _to_dt(new_day, new_start_hhmm)
        end_dt = start_dt + timedelta(minutes=duration)
        start_s = _to_db(start_dt)
        end_s = _to_db(end_dt)

        await db.execute("BEGIN IMMEDIATE")
        try:
            placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
            async with db.execute(
                f"SELECT 1 FROM bookings WHERE master = ? AND status IN ({placeholders}) AND id != ? AND start_time < ? AND end_time > ?",
                (booking["master"], *ACTIVE_STATUSES, booking_id, end_s, start_s),
            ) as cur:
                if await cur.fetchone() is not None:
                    await db.rollback()
                    return False
            await db.execute("UPDATE bookings SET start_time = ?, end_time = ?, reminder_sent = 0 WHERE id = ?", (start_s, end_s, booking_id))
            await db.commit()
            return True
        except Exception:
            await db.rollback()
            raise


async def reschedule_booking_by_client(booking_id: int, client_id: int, new_day: str, new_start_hhmm: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT client_id, status FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row or row["client_id"] != client_id or row["status"] not in ACTIVE_STATUSES:
                return False
    return await reschedule_booking(booking_id, new_day, new_start_hhmm)


async def update_booking_field(booking_id: int, field: str, value: object) -> None:
    allowed = {"client_name", "client_phone", "comment"}
    if field not in allowed:
        raise ValueError(f"Field {field} is not allowed")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE bookings SET {field} = ? WHERE id = ?", (value, booking_id))
        await db.commit()


async def get_client_upcoming(client_id: int) -> list[dict]:
    now = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        async with db.execute(
            f"SELECT * FROM bookings WHERE client_id = ? AND status IN ({placeholders}) AND start_time >= ? ORDER BY start_time",
            (client_id, *ACTIVE_STATUSES, now),
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_client_history(client_id: int) -> list[dict]:
    now = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        async with db.execute(
            f"SELECT * FROM bookings WHERE client_id = ? AND (status = 'completed' OR (status IN ({placeholders}) AND end_time < ?)) AND status NOT IN ('cancelled','no_show') ORDER BY start_time DESC",
            (client_id, *ACTIVE_STATUSES, now),
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_client_cancelled(client_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM bookings WHERE client_id = ? AND status IN ('cancelled','no_show') ORDER BY start_time DESC",
            (client_id,),
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def auto_complete_expired() -> int:
    """Переводит прошедшие активные записи (pending/confirmed) в статус completed.
    Возвращает количество обновлённых записей.
    """
    now_str = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE bookings SET status = 'completed' "
            "WHERE status IN ('pending', 'confirmed') AND end_time < ?",
            (now_str,),
        )
        await db.commit()
        return cur.rowcount
