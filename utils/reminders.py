"""Фоновый воркер напоминаний клиентам за 2 часа до визита."""
from __future__ import annotations
from zoneinfo import ZoneInfo

import asyncio
import logging
from datetime import date, timezone, timedelta, datetime, time

from aiogram import Bot

from database import format_date_ru, format_price, get_master_by_key
from database.reminders import get_bookings_to_remind, mark_reminded

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 300  # проверяем каждые 5 минут
MINUTES_BEFORE = 120          # напоминаем за 2 часа


async def reminder_worker(bot: Bot, interval_seconds: int = CHECK_INTERVAL_SECONDS) -> None:
    try:
        while True:
            try:
                bookings = await get_bookings_to_remind(MINUTES_BEFORE)
                for b in bookings:
                    await _send_reminder(bot, b)
                    await mark_reminded(b["id"])
            except Exception as e:
                logger.error("Reminder worker error: %s", e)
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("Reminder worker cancelled")
        raise


async def _send_reminder(bot: Bot, b: dict) -> None:
    client_id = b.get("client_id")
    if not client_id:
        return
    master = await get_master_by_key(b["master"])
    master_name = master["name"] if master else b["master"]
    day = b["start_time"][:10]
    start = b["start_time"][11:16]
    end = b["end_time"][11:16]
    service = b["service_name"] or b["service"]
    price_str = format_price(b["service_price"]) if b.get("service_price") else "—"

    text = (
        f"⏰ <b>Напоминание о записи</b>\n\n"
        f"✂️ Услуга: <b>{service}</b>\n"
        f"👤 Мастер: {master_name}\n"
        f"📅 {format_date_ru(day)}\n"
        f"🕐 {start}–{end}\n"
        f"💰 Стоимость: {price_str}\n\n"
        f"📍 Адрес: Санкт-Петербург, ул. Примерная, 15\n\n"
        f"Если планы изменились — зайдите в «📅 Мои записи» и перенесите/отмените запись."
    )
    try:
        await bot.send_message(client_id, text)
        logger.info("Reminder sent: booking #%s → client %s", b["id"], client_id)
    except Exception as e:
        logger.warning("Failed to send reminder for booking #%s: %s", b["id"], e)
