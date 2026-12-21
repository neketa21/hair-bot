from pathlib import Path

# ---------- 1. Добавляем функцию auto_complete_expired в database/db.py ----------
p_db = Path("database/db.py")
text = p_db.read_text(encoding="utf-8")

addition = r'''

async def auto_complete_expired() -> int:
    """Переводит прошедшие активные записи (pending/confirmed) в статус completed.
    Возвращает количество обновлённых записей.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE bookings SET status = 'completed' "
            "WHERE status IN ('pending', 'confirmed') AND end_time < ?",
            (now_str,),
        )
        await db.commit()
        return cur.rowcount
'''

if "async def auto_complete_expired" not in text:
    p_db.write_text(text + addition, encoding="utf-8")
    print("Updated: database/db.py (added auto_complete_expired)")
else:
    print("database/db.py already has auto_complete_expired")

# ---------- 2. Экспорт в database/__init__.py ----------
p_init = Path("database/__init__.py")
init_text = p_init.read_text(encoding="utf-8")
if "auto_complete_expired" not in init_text:
    init_text = init_text.replace(
        "from .db import (\n    DB_PATH,",
        "from .db import (\n    DB_PATH,\n    auto_complete_expired,",
    )
    init_text = init_text.replace(
        '"DB_PATH", "cancel_booking"',
        '"DB_PATH", "auto_complete_expired", "cancel_booking"',
    )
    p_init.write_text(init_text, encoding="utf-8")
    print("Updated: database/__init__.py (export auto_complete_expired)")
else:
    print("database/__init__.py already exports auto_complete_expired")

# ---------- 3. utils/autocomplete.py ----------
Path("utils/autocomplete.py").write_text(r'''"""Фоновый воркер: авто-перевод прошедших записей в статус completed."""
from __future__ import annotations
from datetime import datetime, date, time, timedelta, timezone

import asyncio
import logging

from database import auto_complete_expired

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 900  # каждые 15 минут


async def autocomplete_worker(interval_seconds: int = CHECK_INTERVAL_SECONDS) -> None:
    try:
        while True:
            try:
                updated = await auto_complete_expired()
                if updated:
                    logger.info("Auto-completed %s expired bookings", updated)
            except Exception as e:
                logger.error("Autocomplete worker error: %s", e)
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("Autocomplete worker cancelled")
        raise
''', encoding="utf-8")
print("Created: utils/autocomplete.py")

# ---------- 4. app.py полный ----------
Path("app.py").write_text(r'''"""Bot entry point."""
from __future__ import annotations

import asyncio
import logging
import sys

from aiogram.types import BotCommandScopeAllPrivateChats

from database import (
    get_all_masters,
    init_db,
    init_schedule_db,
    init_services_db,
)
from database.reminders import init_reminders_db
from handlers import setup_routers
from loader import bot, dp
from middlewares.logging import LoggingMiddleware
from utils.autocomplete import autocomplete_worker
from utils.backup import backup_worker
from utils.notify_admins import on_shutdown, on_startup
from utils.reminders import reminder_worker
from utils.set_botcommands import commands


async def main() -> None:
    dp.message.middleware(LoggingMiddleware())
    dp.include_router(setup_routers())
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    await init_db()
    await init_services_db()
    await init_schedule_db(await get_all_masters(active_only=False))
    await init_reminders_db()

    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands(commands, scope=BotCommandScopeAllPrivateChats())

    asyncio.create_task(backup_worker())
    asyncio.create_task(reminder_worker(bot))
    asyncio.create_task(autocomplete_worker())

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(main())
''', encoding="utf-8")
print("Updated: app.py (added autocomplete_worker)")

print("DONE! Now run: python -c \"import app; print('app OK')\"")