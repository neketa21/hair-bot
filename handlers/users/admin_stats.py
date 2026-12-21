"""Статистика для админа: /stats и кнопки в /admin."""
from __future__ import annotations

from datetime import date, timedelta, datetime, time, timezone
from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from database import format_date_ru, format_price, get_all_masters
from database.stats import get_stats_for_period
from keyboards.inline import kb_stats_menu
from utils.admin import IsAdmin

router = Router(name="users:admin_stats")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


def _period_dates(period: str) -> tuple[str, str]:
    today = date.today()
    if period == "today":
        return today.isoformat(), today.isoformat()
    if period == "week":
        d_from = today - timedelta(days=6)
        return d_from.isoformat(), today.isoformat()
    if period == "month":
        d_from = today - timedelta(days=29)
        return d_from.isoformat(), today.isoformat()
    return today.isoformat(), today.isoformat()


def _period_title(period: str) -> str:
    today = date.today()
    if period == "today":
        return f"сегодня ({format_date_ru(today.isoformat())})"
    if period == "week":
        d_from = today - timedelta(days=6)
        return f"7 дней ({d_from.strftime('%d.%m')}–{today.strftime('%d.%m')})"
    if period == "month":
        d_from = today - timedelta(days=29)
        return f"30 дней ({d_from.strftime('%d.%m')}–{today.strftime('%d.%m')})"
    return format_date_ru(today.isoformat())


SOURCE_LABELS = {
    "telegram": "Telegram",
    "admin": "Ручная запись",
    "phone": "По телефону",
    "offline": "При посещении",
    "other": "Другое",
    "unknown": "Не указан",
}


async def _build_stats_text(period: str) -> str:
    d_from, d_to = _period_dates(period)
    stats = await get_stats_for_period(d_from, d_to)
    masters = await get_all_masters(active_only=False)
    master_map = {m["key"]: m["name"] for m in masters}

    lines = [f"📊 <b>Статистика за {_period_title(period)}</b>", ""]
    lines.append(f"Записей всего: <b>{stats['total']}</b>")
    lines.append(f"• Подтверждено/завершено: <b>{stats['confirmed_completed']}</b>")
    lines.append(f"• Ожидает: <b>{stats['pending']}</b>")
    lines.append(f"• Отменено: <b>{stats['cancelled']}</b>")
    if stats["no_show"]:
        lines.append(f"• Не пришли: <b>{stats['no_show']}</b>")
    lines.append("")
    lines.append(f"💰 Выручка (подтв.+заверш.): <b>{format_price(stats['revenue'])}</b>")

    if stats["by_source"]:
        lines.append("")
        lines.append("📌 <b>По источникам:</b>")
        for src, cnt in sorted(stats["by_source"].items(), key=lambda x: -x[1]):
            label = SOURCE_LABELS.get(src, src)
            lines.append(f"• {escape(label)}: <b>{cnt}</b>")

    if stats["by_service"]:
        lines.append("")
        lines.append("✂️ <b>Топ услуг:</b>")
        for s in stats["by_service"]:
            lines.append(f"• {escape(s['name'])} — <b>{s['count']}</b> ({format_price(s['revenue'])})")

    if stats["by_master"]:
        lines.append("")
        lines.append("👤 <b>По мастерам:</b>")
        for mk, data in stats["by_master"].items():
            name = master_map.get(mk, mk)
            lines.append(f"• {escape(name)} — <b>{data['count']}</b> ({format_price(data['revenue'])})")

    return "\n".join(lines)


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    text = await _build_stats_text("today")
    await message.answer(text, reply_markup=kb_stats_menu("today"))


@router.callback_query(F.data.startswith("adm:stats:"))
async def cb_stats(callback: CallbackQuery) -> None:
    period = callback.data.split(":")[2]
    if period not in ("today", "week", "month"):
        period = "today"
    text = await _build_stats_text(period)
    await callback.message.edit_text(text, reply_markup=kb_stats_menu(period))
    await callback.answer()
