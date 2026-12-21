"""Автобэкап barber.db: раз в сутки копирует базу в backups/barber_YYYY-MM-DD.db."""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from database.db import DB_PATH

logger = logging.getLogger(__name__)

BACKUP_DIR = Path(DB_PATH).parent / "backups"
RETENTION_DAYS = 30  # храним бэкапы за последние 30 дней


def _backup_path(day: str) -> Path:
    return BACKUP_DIR / f"barber_{day}.db"


def _make_backup_sync() -> str | None:
    """Синхронно копирует базу. Возвращает имя созданного файла или None."""
    if not os.path.exists(DB_PATH):
        logger.warning("Backup: DB_PATH not found: %s", DB_PATH)
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    dst = _backup_path(today)
    if dst.exists():
        return None  # уже есть бэкап за сегодня
    shutil.copy2(DB_PATH, dst)
    logger.info("Backup created: %s", dst)
    # ротация
    try:
        cutoff = date.today().toordinal() - RETENTION_DAYS
        for f in BACKUP_DIR.glob("barber_*.db"):
            try:
                d_str = f.stem.replace("barber_", "")
                d = date.fromisoformat(d_str)
                if d.toordinal() < cutoff:
                    f.unlink()
                    logger.info("Backup removed (old): %s", f.name)
            except Exception:
                pass
    except Exception as e:
        logger.warning("Backup rotation error: %s", e)
    return dst.name


async def backup_worker(interval_seconds: int = 3600) -> None:
    """Бесконечный фоновый таск: раз в час проверяет, есть ли бэкап за сегодня."""
    try:
        while True:
            try:
                await asyncio.to_thread(_make_backup_sync)
            except Exception as e:
                logger.error("Backup worker error: %s", e)
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("Backup worker cancelled")
        raise


async def backup_now() -> str | None:
    """Ручной бэкап (для вызова из кода)."""
    return await asyncio.to_thread(_make_backup_sync)
