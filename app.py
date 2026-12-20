"""Bot entry point."""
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
