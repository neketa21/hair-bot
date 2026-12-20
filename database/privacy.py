"""Анонимизация персональных данных клиента."""
from __future__ import annotations

import aiosqlite

from .db import DB_PATH


async def count_client_bookings(client_id: int) -> int:
    """Сколько записей привязано к Telegram ID клиента."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM bookings WHERE client_id = ?", (client_id,)
        ) as cur:
            return (await cur.fetchone())[0]


async def anonymize_client(client_id: int) -> int:
    """Обезличивает данные клиента: имя → 'Удалённый клиент', телефон и client_id → NULL."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE bookings "
            "SET client_name = 'Удалённый клиент', client_phone = NULL, client_id = NULL "
            "WHERE client_id = ?",
            (client_id,),
        )
        await db.commit()
        return cur.rowcount
