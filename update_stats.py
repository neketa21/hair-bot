from pathlib import Path

files = {}

# ---------- 1. database/stats.py ----------
files["database/stats.py"] = r'''"""Статистика по записям для админ-панели."""
from __future__ import annotations

from datetime import date, timedelta, datetime, time, timezone

import aiosqlite

from .db import DB_PATH


async def get_stats_for_period(date_from: str, date_to: str) -> dict:
    """Возвращает агрегированную статистику за период [date_from, date_to] включительно."""
    start = f"{date_from} 00:00"
    end_date = date.fromisoformat(date_to) + timedelta(days=1)
    end = f"{end_date.isoformat()} 00:00"

    result = {
        "total": 0,
        "confirmed_completed": 0,
        "pending": 0,
        "cancelled": 0,
        "no_show": 0,
        "revenue": 0,
        "by_source": {},
        "by_service": [],
        "by_master": {},
    }

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute(
            """
            SELECT status, COUNT(*) AS cnt, COALESCE(SUM(service_price), 0) AS rev
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
            GROUP BY status
            """,
            (start, end),
        ) as cur:
            for row in await cur.fetchall():
                st = row["status"]
                cnt = row["cnt"]
                rev = row["rev"] or 0
                result["total"] += cnt
                if st == "pending":
                    result["pending"] += cnt
                elif st in ("confirmed", "completed"):
                    result["confirmed_completed"] += cnt
                    result["revenue"] += rev
                elif st == "cancelled":
                    result["cancelled"] += cnt
                elif st == "no_show":
                    result["no_show"] += cnt
                elif st == "completed":
                    result["confirmed_completed"] += cnt
                    result["revenue"] += rev

        async with db.execute(
            """
            SELECT source, COUNT(*) AS cnt
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
            GROUP BY source
            """,
            (start, end),
        ) as cur:
            result["by_source"] = {row["source"] or "unknown": row["cnt"] for row in await cur.fetchall()}

        async with db.execute(
            """
            SELECT COALESCE(service_name, service) AS sname,
                   COUNT(*) AS cnt,
                   COALESCE(SUM(service_price), 0) AS rev
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
              AND status IN ('confirmed', 'completed')
            GROUP BY sname
            ORDER BY cnt DESC
            LIMIT 5
            """,
            (start, end),
        ) as cur:
            result["by_service"] = [
                {"name": row["sname"], "count": row["cnt"], "revenue": row["rev"] or 0}
                for row in await cur.fetchall()
            ]

        async with db.execute(
            """
            SELECT master, COUNT(*) AS cnt, COALESCE(SUM(service_price), 0) AS rev
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
              AND status IN ('confirmed', 'completed')
            GROUP BY master
            ORDER BY cnt DESC
            """,
            (start, end),
        ) as cur:
            result["by_master"] = {
                row["master"]: {"count": row["cnt"], "revenue": row["rev"] or 0}
                for row in await cur.fetchall()
            }

    return result
'''

# ---------- 2. keyboards/inline/admin_stats.py ----------
files["keyboards/inline/admin_stats.py"] = r'''from __future__ import annotations
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def kb_stats_menu(active: str = "today") -> InlineKeyboardMarkup:
    def mark(key: str) -> str:
        return "• " if key == active else ""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"{mark('today')}📅 Сегодня", callback_data="adm:stats:today"),
            InlineKeyboardButton(text=f"{mark('week')}🗓 Неделя", callback_data="adm:stats:week"),
            InlineKeyboardButton(text=f"{mark('month')}📆 Месяц", callback_data="adm:stats:month"),
        ],
        [InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main")],
    ])
'''

# ---------- 3. handlers/users/admin_stats.py ----------
files["handlers/users/admin_stats.py"] = r'''"""Статистика для админа: /stats и кнопки в /admin."""
from __future__ import annotations

from datetime import date, timedelta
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
'''

# ---------- 4. database/__init__.py (перезапись с добавлением stats) ----------
files["database/__init__.py"] = r'''from .db import (
    DB_PATH,
    auto_complete_expired,
    cancel_booking,
    cancel_booking_by_client,
    create_booking,
    format_date_ru,
    get_all_bookings,
    get_booking_by_id,
    get_bookings_for_day,
    get_client_cancelled,
    get_client_history,
    get_client_upcoming,
    get_free_slots,
    init_db,
    reschedule_booking,
    reschedule_booking_by_client,
    status_label,
    update_booking_field,
)
from .schedule import (
    add_block, add_break, add_vacation, delete_block, delete_break,
    delete_date_override, delete_vacation, get_all_blocks, get_all_breaks,
    get_block_by_id, get_blocks, get_bookings_in_interval,
    get_bookings_in_recurring_interval, get_bookings_in_window,
    get_break_by_id, get_breaks, get_date_override, get_day_schedule,
    get_master_settings, get_vacation_by_id, get_vacations,
    get_week_schedule, init_schedule_db, is_on_vacation,
    set_date_override, set_day_schedule, set_master_setting,
)
from .services import (
    format_price, get_active_services, get_all_masters, get_all_services,
    get_master_by_key, get_masters_for_service, get_service_by_id,
    get_service_by_key, get_service_masters_keys, init_services_db,
    set_service_masters, toggle_service, update_service,
)
from .stats import get_stats_for_period

__all__ = [
    "DB_PATH", "auto_complete_expired", "cancel_booking", "cancel_booking_by_client",
    "create_booking", "format_date_ru", "get_all_bookings", "get_booking_by_id",
    "get_bookings_for_day", "get_client_cancelled", "get_client_history",
    "get_client_upcoming", "get_free_slots", "init_db", "reschedule_booking",
    "reschedule_booking_by_client", "status_label", "update_booking_field",
    "add_block", "add_break", "add_vacation", "delete_block", "delete_break",
    "delete_date_override", "delete_vacation", "get_all_blocks", "get_all_breaks",
    "get_block_by_id", "get_blocks", "get_bookings_in_interval",
    "get_bookings_in_recurring_interval", "get_bookings_in_window",
    "get_break_by_id", "get_breaks", "get_date_override", "get_day_schedule",
    "get_master_settings", "get_vacation_by_id", "get_vacations",
    "get_week_schedule", "init_schedule_db", "is_on_vacation",
    "set_date_override", "set_day_schedule", "set_master_setting",
    "format_price", "get_active_services", "get_all_masters", "get_all_services",
    "get_master_by_key", "get_masters_for_service", "get_service_by_id",
    "get_service_by_key", "get_service_masters_keys", "init_services_db",
    "set_service_masters", "toggle_service", "update_service",
    "get_stats_for_period",
]
'''

# ---------- 5. keyboards/inline/__init__.py (перезапись с kb_stats_menu) ----------
files["keyboards/inline/__init__.py"] = r'''"""Inline keyboards — public API."""
from __future__ import annotations

from .admin_booking import (
    get_admin_booking_cancel_only_keyboard,
    get_admin_booking_confirm_keyboard,
    get_admin_booking_days_keyboard,
    get_admin_booking_masters_keyboard,
    get_admin_booking_services_keyboard,
    get_admin_booking_skip_keyboard,
    get_admin_booking_slots_keyboard,
    get_admin_main_menu_keyboard,
    get_back_to_admin_keyboard,
    get_booking_cancel_confirm_keyboard,
    get_booking_detail_keyboard,
    get_resched_days_keyboard,
    get_resched_slots_keyboard,
)
from .admin_schedule import (
    kb_blocks_list,
    kb_breaks_list,
    kb_cancel_to,
    kb_conflict_bookings,
    kb_date_override_actions,
    kb_date_pick,
    kb_schedule_card,
    kb_schedule_masters,
    kb_settings_menu,
    kb_vacations_list,
    kb_week_day_edit,
    kb_week_days,
)
from .admin_services import (
    get_admin_cancel_keyboard,
    get_admin_masters_keyboard,
    get_admin_service_card_keyboard,
    get_admin_services_keyboard,
)
from .admin_stats import kb_stats_menu
from .booking import (
    get_cancel_keyboard,
    get_confirm_keyboard,
    get_days_keyboard,
    get_masters_keyboard,
    get_services_keyboard,
    get_slots_keyboard,
)
from .main_menu import get_main_menu
from .my_bookings import (
    kb_back_to_main,
    kb_booking_card,
    kb_cancel_confirm,
    kb_cancelled_list,
    kb_history_list,
    kb_my_menu,
    kb_resched_days,
    kb_resched_slots,
    kb_upcoming_list,
)
from .privacy import kb_privacy_confirm
from .start_kb import get_start_keyboard

__all__ = [
    "get_admin_booking_cancel_only_keyboard", "get_admin_booking_confirm_keyboard",
    "get_admin_booking_days_keyboard", "get_admin_booking_masters_keyboard",
    "get_admin_booking_services_keyboard", "get_admin_booking_skip_keyboard",
    "get_admin_booking_slots_keyboard", "get_admin_main_menu_keyboard",
    "get_back_to_admin_keyboard", "get_booking_cancel_confirm_keyboard",
    "get_booking_detail_keyboard", "get_resched_days_keyboard", "get_resched_slots_keyboard",
    "kb_blocks_list", "kb_breaks_list", "kb_cancel_to", "kb_conflict_bookings",
    "kb_date_override_actions", "kb_date_pick", "kb_schedule_card",
    "kb_schedule_masters", "kb_settings_menu", "kb_vacations_list",
    "kb_week_day_edit", "kb_week_days",
    "get_admin_cancel_keyboard", "get_admin_masters_keyboard",
    "get_admin_service_card_keyboard", "get_admin_services_keyboard",
    "kb_stats_menu",
    "get_cancel_keyboard", "get_confirm_keyboard", "get_days_keyboard",
    "get_masters_keyboard", "get_services_keyboard", "get_slots_keyboard",
    "get_main_menu",
    "kb_back_to_main", "kb_booking_card", "kb_cancel_confirm", "kb_cancelled_list",
    "kb_history_list", "kb_my_menu", "kb_resched_days", "kb_resched_slots",
    "kb_upcoming_list",
    "kb_privacy_confirm",
    "get_start_keyboard",
]
'''

# ---------- 6. handlers/__init__.py (перезапись с admin_stats) ----------
files["handlers/__init__.py"] = r'''"""Collects all routers into a single root router."""
from __future__ import annotations

from aiogram import Router

from . import channels, errors, groups
from .users import (
    admin_booking,
    admin_menu,
    admin_schedule,
    admin_services,
    admin_stats,
    booking,
    callbacks,
    echo,
    help,
    info,
    my_bookings,
    privacy,
    start,
)


def setup_routers() -> Router:
    router = Router(name="main")
    router.include_routers(
        start.router,
        help.router,
        callbacks.router,
        info.router,
        privacy.router,
        my_bookings.router,
        admin_menu.router,
        admin_stats.router,
        admin_services.router,
        admin_schedule.router,
        admin_booking.router,
        booking.router,
        groups.router,
        channels.router,
        errors.router,
        echo.router,
    )
    return router
'''

for name, content in files.items():
    p = Path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    print("Updated:", name)

# ---------- 7. Точечная правка admin_booking.py: кнопка «📊 Статистика» ----------
p_ab = Path("keyboards/inline/admin_booking.py")
if p_ab.exists():
    text_ab = p_ab.read_text(encoding="utf-8")
    if "adm:stats:today" not in text_ab:
        old = '        [InlineKeyboardButton(text="✖ Закрыть", callback_data="adm:close")],'
        new = '        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats:today")],\n' + old
        if old in text_ab:
            text_ab = text_ab.replace(old, new, 1)
            p_ab.write_text(text_ab, encoding="utf-8")
            print("Updated: keyboards/inline/admin_booking.py (added 📊 button)")
        else:
            print("WARNING: admin_booking.py — кнопка ✖ Закрыть не найдена, вставь вручную")
    else:
        print("admin_booking.py already has 📊 button")
else:
    print("WARNING: keyboards/inline/admin_booking.py not found")

# ---------- 8. utils/set_botcommands.py (добавить /stats) ----------
p_cmd = Path("utils/set_botcommands.py")
if p_cmd.exists():
    text_cmd = p_cmd.read_text(encoding="utf-8")
    if "command=\"stats\"" not in text_cmd:
        # добавляем строку перед закрывающей скобкой списка commands
        text_cmd = text_cmd.replace(
            '    BotCommand(command="delete_me", description="Удалить мои данные"),\n]',
            '    BotCommand(command="delete_me", description="Удалить мои данные"),\n    BotCommand(command="stats", description="Статистика (админ)"),\n]'
        )
        p_cmd.write_text(text_cmd, encoding="utf-8")
        print("Updated: utils/set_botcommands.py (added /stats)")
    else:
        print("set_botcommands.py already has /stats")

print("DONE! Now run: python -c \"import app; print('app OK')\"")
