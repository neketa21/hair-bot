"""Напоминания клиентам: миграция поля reminder_sent и выборка записей."""
from __future__ import annotations
from zoneinfo import ZoneInfo

from datetime import datetime, timedelta, timezone, date, time

import aiosqlite

from .db import DB_PATH


async def init_reminders_db() -> None:
    """Добавляет колонку reminder_sent в bookings, если её нет."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("PRAGMA table_info(bookings)") as cur:
            cols = {row[1] for row in await cur.fetchall()}
        if "reminder_sent" not in cols:
            await db.execute(
                "ALTER TABLE bookings ADD COLUMN reminder_sent INTEGER NOT NULL DEFAULT 0"
            )
            await db.commit()


async def get_bookings_to_remind(minutes_before: int = 120) -> list[dict]:
    """Активные записи с client_id, которым пора напомнить (в пределах minutes_before)."""
    now = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)
    now_str = now.strftime("%Y-%m-%d %H:%M")
    threshold_str = (now + timedelta(minutes=minutes_before)).strftime("%Y-%m-%d %H:%M")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT * FROM bookings
            WHERE status IN ('pending', 'confirmed')
              AND client_id IS NOT NULL
              AND reminder_sent = 0
              AND start_time > ?
              AND start_time <= ?
            ORDER BY start_time
            """,
            (now_str, threshold_str),
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def mark_reminded(booking_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE bookings SET reminder_sent = 1 WHERE id = ?",
            (booking_id,),
        )
        await db.commit()


async def reset_reminder(booking_id: int) -> None:
    """Сбросить флаг (например, при переносе записи)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE bookings SET reminder_sent = 0 WHERE id = ?",
            (booking_id,),
        )
        await db.commit()
