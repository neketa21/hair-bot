"""Фоновый воркер: авто-перевод прошедших записей в статус completed."""
from __future__ import annotations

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
