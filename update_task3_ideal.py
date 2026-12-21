from pathlib import Path

files = {}

# ---------- 1. database/schedule.py (новые функции поиска конфликтов) ----------
p_sched = Path("database/schedule.py")
sched_text = p_sched.read_text(encoding="utf-8")
addition = r'''

async def get_bookings_in_window(master_key: str, date_from: str, date_to: str) -> list[dict]:
    """Все активные записи мастера в диапазоне дат (включительно)."""
    from .db import get_bookings_for_day
    result: list[dict] = []
    d_start = date.fromisoformat(date_from)
    d_end = date.fromisoformat(date_to)
    current = d_start
    while current <= d_end:
        day = current.isoformat()
        bookings = await get_bookings_for_day(day, master_key)
        result.extend(bookings)
        current += timedelta(days=1)
    return result


async def get_bookings_in_recurring_interval(
    master_key: str,
    weekday: int | None,
    start_hhmm: str,
    end_hhmm: str,
    days_ahead: int = 60,
) -> list[dict]:
    """Записи, пересекающиеся с регулярным перерывом.
    weekday=None — ежедневно; weekday=0..6 — конкретный день недели.
    """
    from .db import get_bookings_for_day
    today = date.today()
    result: list[dict] = []
    for offset in range(days_ahead):
        d = today + timedelta(days=offset)
        if weekday is not None and d.weekday() != weekday:
            continue
        day = d.isoformat()
        bookings = await get_bookings_for_day(day, master_key)
        start_dt = datetime.strptime(f"{day} {start_hhmm}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{day} {end_hhmm}", "%Y-%m-%d %H:%M")
        for b in bookings:
            b_start = datetime.strptime(b["start_time"], "%Y-%m-%d %H:%M")
            b_end = datetime.strptime(b["end_time"], "%Y-%m-%d %H:%M")
            if b_start < end_dt and b_end > start_dt:
                result.append(b)
    return result
'''
if "get_bookings_in_window" not in sched_text:
    p_sched.write_text(sched_text + addition, encoding="utf-8")
    print("Updated: database/schedule.py (new conflict functions)")
else:
    print("schedule.py already up to date")

# ---------- 2. keyboards/inline/admin_schedule.py ----------
files["keyboards/inline/admin_schedule.py"] = r'''from __future__ import annotations
from datetime import date, timedelta, datetime, time, timezone
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def kb_schedule_masters(masters: list[dict]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"👤 {m['name']}", callback_data=f"adm_sch:m:{m['key']}")] for m in masters]
    rows.append([InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_schedule_card(master_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Изменить недельный график", callback_data=f"adm_sch:week:{master_key}")],
        [InlineKeyboardButton(text="🗓 Изменить конкретную дату", callback_data=f"adm_sch:date:{master_key}")],
        [InlineKeyboardButton(text="☕ Настроить перерывы", callback_data=f"adm_sch:breaks:{master_key}")],
        [InlineKeyboardButton(text="🔒 Заблокировать время", callback_data=f"adm_sch:block:{master_key}")],
        [InlineKeyboardButton(text="🏖 Отпуск / больничный", callback_data=f"adm_sch:vacation:{master_key}")],
        [InlineKeyboardButton(text="⏱ Интервал / горизонт", callback_data=f"adm_sch:settings:{master_key}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="adm_sch:list")],
    ])


def kb_week_days(master_key: str, week: list[dict]) -> InlineKeyboardMarkup:
    names = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    rows = []
    for d in week:
        wd = d["weekday"]
        if d["is_off"]:
            label = f"{names[wd]} — выходной"
        else:
            label = f"{names[wd]} — {d['start_time']}–{d['end_time']}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"adm_sch:wd:{master_key}:{wd}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_week_day_edit(master_key: str, wd: int, day: dict) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🕐 Изменить начало", callback_data=f"adm_sch:wd_start:{master_key}:{wd}"),
         InlineKeyboardButton(text="🕐 Изменить окончание", callback_data=f"adm_sch:wd_end:{master_key}:{wd}")],
        [InlineKeyboardButton(text="☕ Добавить перерыв", callback_data=f"adm_sch:wd_break:{master_key}:{wd}")],
    ]
    if day["is_off"]:
        rows.append([InlineKeyboardButton(text="🟢 Сделать рабочим", callback_data=f"adm_sch:wd_on:{master_key}:{wd}")])
    else:
        rows.append([InlineKeyboardButton(text="🔴 Сделать выходным", callback_data=f"adm_sch:wd_off:{master_key}:{wd}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:week:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_date_pick(master_key: str, prefix: str) -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = date.today()
    rows = []
    for offset in range(14):
        d = today + timedelta(days=offset)
        rows.append([InlineKeyboardButton(
            text=f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}",
            callback_data=f"{prefix}:{master_key}:{d.isoformat()}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_date_override_actions(master_key: str, day: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🕐 Задать рабочие часы", callback_data=f"adm_sch:date_set:{master_key}:{day}")],
        [InlineKeyboardButton(text="🔴 Сделать выходным", callback_data=f"adm_sch:date_off:{master_key}:{day}")],
        [InlineKeyboardButton(text="♻️ Сбросить (по недельному)", callback_data=f"adm_sch:date_reset:{master_key}:{day}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:date:{master_key}")],
    ])


def kb_cancel_to(callback: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data=callback)]])


def kb_breaks_list(master_key: str, breaks: list[dict]) -> InlineKeyboardMarkup:
    names = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    rows = []
    for b in breaks:
        if b["weekday"] is not None:
            scope = names[b["weekday"]]
        elif b["date"]:
            scope = b["date"]
        else:
            scope = "ежедневно"
        rows.append([InlineKeyboardButton(
            text=f"🗑 {scope} {b['start_time']}–{b['end_time']}",
            callback_data=f"adm_sch:br_del:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="➕ Добавить перерыв", callback_data=f"adm_sch:br_add:{master_key}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_blocks_list(master_key: str, day: str, blocks: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for b in blocks:
        rows.append([InlineKeyboardButton(
            text=f"🗑 {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})",
            callback_data=f"adm_sch:bl_del:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:block:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_vacations_list(master_key: str, vacations: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for v in vacations:
        kind = "🏖" if v["type"] == "vacation" else "🤒"
        rows.append([InlineKeyboardButton(
            text=f"🗑 {kind} {v['date_from']} — {v['date_to']}",
            callback_data=f"adm_sch:vac_del:{v['id']}",
        )])
    rows.append([InlineKeyboardButton(text="➕ Добавить", callback_data=f"adm_sch:vac_add:{master_key}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_settings_menu(master_key: str, settings: dict) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⏱ Шаг слотов: {settings['slot_step']} мин", callback_data=f"adm_sch:set_step:{master_key}")],
        [InlineKeyboardButton(text=f"📆 Горизонт: {settings['horizon_days']} дн.", callback_data=f"adm_sch:set_horizon:{master_key}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")],
    ])


def kb_conflict_bookings(
    bookings: list[dict],
    confirm_cb: str,
    cancel_cb: str,
    confirm_label: str,
    max_buttons: int = 10,
) -> InlineKeyboardMarkup:
    """Кнопки-записи (клик → alert с деталями) + подтверждение + отмена."""
    rows: list[list[InlineKeyboardButton]] = []
    for b in bookings[:max_buttons]:
        day_str = b["start_time"][:10]
        start_str = b["start_time"][11:16]
        end_str = b["end_time"][11:16]
        name = b["client_name"][:18]
        rows.append([InlineKeyboardButton(
            text=f"📋 {day_str} {start_str}–{end_str} · {name}",
            callback_data=f"adm_sch:show:{b['id']}",
        )])
    if len(bookings) > max_buttons:
        rows.append([InlineKeyboardButton(
            text=f"… ещё {len(bookings) - max_buttons} записей",
            callback_data="adm_sch:ignore",
        )])
    rows.append([InlineKeyboardButton(text=confirm_label, callback_data=confirm_cb)])
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data=cancel_cb)])
    return InlineKeyboardMarkup(inline_keyboard=rows)
'''

# ---------- 3. keyboards/inline/__init__.py ----------
init_kb_path = Path("keyboards/inline/__init__.py")
init_kb = init_kb_path.read_text(encoding="utf-8")
# Убираем старые импорты kb_block_confirm и т.д., добавляем kb_conflict_bookings
for old_name in [
    "kb_block_confirm", "kb_blocks_list", "kb_break_confirm", "kb_breaks_list",
    "kb_cancel_to", "kb_date_off_confirm", "kb_date_override_actions", "kb_date_pick",
    "kb_date_set_confirm", "kb_schedule_card", "kb_schedule_masters", "kb_settings_menu",
    "kb_vacations_list", "kb_week_day_edit", "kb_week_days",
]:
    pass  # не трогаем, просто убедимся что kb_conflict_bookings попадёт

# Перепишем модуль полностью — надёжнее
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
    "get_cancel_keyboard", "get_confirm_keyboard", "get_days_keyboard",
    "get_masters_keyboard", "get_services_keyboard", "get_slots_keyboard",
    "get_main_menu",
    "kb_back_to_main", "kb_booking_card", "kb_cancel_confirm", "kb_cancelled_list",
    "kb_history_list", "kb_my_menu", "kb_resched_days", "kb_resched_slots",
    "kb_upcoming_list",
    "get_start_keyboard",
]
'''

# ---------- 4. handlers/users/admin_schedule.py — полностью новая версия ----------
files["handlers/users/admin_schedule.py"] = r'''"""Интерфейс управления расписанием мастера (финальная версия)."""
from __future__ import annotations

from datetime import date, datetime
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from database import (
    add_block,
    add_break,
    add_vacation,
    delete_block,
    delete_break,
    delete_date_override,
    delete_vacation,
    format_date_ru,
    get_all_blocks,
    get_all_breaks,
    get_all_masters,
    get_block_by_id,
    get_blocks,
    get_bookings_for_day,
    get_bookings_in_interval,
    get_bookings_in_recurring_interval,
    get_bookings_in_window,
    get_break_by_id,
    get_breaks,
    get_date_override,
    get_day_schedule,
    get_master_by_key,
    get_master_settings,
    get_vacation_by_id,
    get_vacations,
    get_week_schedule,
    set_date_override,
    set_day_schedule,
    set_master_setting,
)
from database import get_booking_by_id
from keyboards.inline import (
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
from utils.admin import IsAdmin

router = Router(name="users:admin_schedule")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

WEEKDAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
WEEKDAY_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
WD_MAP = {"пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6}


class SchState(StatesGroup):
    wait_value = State()


def _parse_hhmm(s: str) -> str | None:
    try:
        h, m = s.split(":")
        h, m = int(h), int(m)
        if 0 <= h < 24 and 0 <= m < 60:
            return f"{h:02d}:{m:02d}"
    except Exception:
        return None
    return None


def _conflict_text(header: str, bookings: list[dict], footer: str) -> str:
    lines = [header, ""]
    for b in bookings[:20]:
        day_str = b["start_time"][:10]
        s = b["start_time"][11:16]
        e = b["end_time"][11:16]
        lines.append(f"• {day_str} {s}–{e} — {b['client_name']}")
    if len(bookings) > 20:
        lines.append(f"… и ещё {len(bookings) - 20}")
    lines.append("")
    lines.append(footer)
    return "\n".join(lines)


async def _master_card_text(mk: str) -> str:
    master = await get_master_by_key(mk)
    week = await get_week_schedule(mk)
    settings = await get_master_settings(mk)
    lines = [f"👤 <b>{escape(master['name'] if master else mk)}</b> | Управление графиком\n"]
    for d in week:
        wd = d["weekday"]
        if d["is_off"]:
            lines.append(f"{WEEKDAY_SHORT[wd]} — выходной")
        else:
            lines.append(f"{WEEKDAY_SHORT[wd]} — {d['start_time']}–{d['end_time']}")
    lines.append("")
    lines.append(f"⏱ Шаг: {settings['slot_step']} мин · 📆 Горизонт: {settings['horizon_days']} дн.")
    return "\n".join(lines)


@router.callback_query(F.data == "adm:schedule")
async def cb_schedule_list(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    masters = await get_all_masters(active_only=False)
    await cb.message.edit_text(
        "🗓 <b>Управление расписанием</b>\n\nВыберите мастера:",
        reply_markup=kb_schedule_masters(masters),
    )
    await cb.answer()


@router.callback_query(F.data == "adm_sch:list")
async def cb_list(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    masters = await get_all_masters(active_only=False)
    await cb.message.edit_text(
        "🗓 <b>Управление расписанием</b>\n\nВыберите мастера:",
        reply_markup=kb_schedule_masters(masters),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:m:"))
async def cb_master_card(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    mk = cb.data.split(":")[2]
    await cb.message.edit_text(await _master_card_text(mk), reply_markup=kb_schedule_card(mk))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:show:"))
async def cb_show_booking(cb: CallbackQuery) -> None:
    bid = int(cb.data.split(":")[2])
    b = await get_booking_by_id(bid)
    if not b:
        await cb.answer("Запись не найдена", show_alert=True)
        return
    master = await get_master_by_key(b["master"])
    master_name = master["name"] if master else b["master"]
    day = b["start_time"][:10]
    start = b["start_time"][11:16]
    end = b["end_time"][11:16]
    text = (
        f"📋 Запись #{b['id']}\n\n"
        f"👤 {b['client_name']}\n"
        f"📱 {b.get('client_phone') or '—'}\n"
        f"✂️ {b['service_name'] or b['service']}\n"
        f"💈 {master_name}\n"
        f"📅 {format_date_ru(day)}\n"
        f"🕐 {start}–{end}"
    )
    await cb.answer(text, show_alert=True)


@router.callback_query(F.data == "adm_sch:ignore")
async def cb_ignore(cb: CallbackQuery) -> None:
    await cb.answer()


# ========== Недельный график ==========

@router.callback_query(F.data.startswith("adm_sch:week:"))
async def cb_week(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    week = await get_week_schedule(mk)
    await cb.message.edit_text(
        "📅 <b>Недельный график</b>\n\nВыберите день:",
        reply_markup=kb_week_days(mk, week),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd:"))
async def cb_wd(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    wd = int(wd_s)
    day = await get_day_schedule(mk, wd)
    if not day:
        await cb.answer("Нет данных", show_alert=True)
        return
    text = f"📅 <b>{WEEKDAY_NAMES[wd]}</b>\n\n" + ("Выходной" if day["is_off"] else f"{day['start_time']}–{day['end_time']}")
    await cb.message.edit_text(text, reply_markup=kb_week_day_edit(mk, wd, day))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd_off:"))
async def cb_wd_off(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await set_day_schedule(mk, int(wd_s), None, None, True)
    await cb.answer("Выходной установлен")
    await cb_wd(cb, state)


@router.callback_query(F.data.startswith("adm_sch:wd_on:"))
async def cb_wd_on(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await set_day_schedule(mk, int(wd_s), "10:00", "20:00", False)
    await cb.answer("Рабочий день восстановлен")
    await cb_wd(cb, state)


@router.callback_query(F.data.startswith("adm_sch:wd_start:"))
async def cb_wd_start(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="wd_start", mk=mk, wd=int(wd_s))
    await cb.message.edit_text(
        "Введите время начала в формате HH:MM (например, 10:00):",
        reply_markup=kb_cancel_to(f"adm_sch:wd:{mk}:{wd_s}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd_end:"))
async def cb_wd_end(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="wd_end", mk=mk, wd=int(wd_s))
    await cb.message.edit_text(
        "Введите время окончания в формате HH:MM (например, 20:00):",
        reply_markup=kb_cancel_to(f"adm_sch:wd:{mk}:{wd_s}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd_break:"))
async def cb_wd_break(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="wd_break", mk=mk, wd=int(wd_s))
    await cb.message.edit_text(
        f"☕ Перерыв по {WEEKDAY_NAMES[int(wd_s)]}\n\n"
        "Введите время в формате HH:MM-HH:MM (например, 14:00-14:30):",
        reply_markup=kb_cancel_to(f"adm_sch:wd:{mk}:{wd_s}"),
    )
    await cb.answer()


# ========== Конкретная дата ==========

@router.callback_query(F.data.startswith("adm_sch:date:"))
async def cb_date_menu(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await cb.message.edit_text(
        "🗓 <b>Изменение на конкретную дату</b>\n\nВыберите день:",
        reply_markup=kb_date_pick(mk, "adm_sch:date_pick"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date_pick:"))
async def cb_date_pick_day(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    override = await get_date_override(mk, day)
    if override:
        if override["is_off"]:
            text = f"🗓 <b>{format_date_ru(day)}</b>\n\nВыходной"
        else:
            text = f"🗓 <b>{format_date_ru(day)}</b>\n\nРабочие часы: {override['start_time']}–{override['end_time']}"
    else:
        text = f"🗓 <b>{format_date_ru(day)}</b>\n\nИспользуется недельный график"
    await cb.message.edit_text(text, reply_markup=kb_date_override_actions(mk, day))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date_set:"))
async def cb_date_set_start(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="date_set", mk=mk, day=day)
    await cb.message.edit_text(
        f"🗓 {format_date_ru(day)}\n\nВведите рабочие часы в формате HH:MM-HH:MM (например, 12:00-18:00):",
        reply_markup=kb_cancel_to(f"adm_sch:date_pick:{mk}:{day}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date_off:"))
async def cb_date_off(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    conflicts = await get_bookings_for_day(day, mk)
    if conflicts:
        await state.update_data(
            kind="date_off_confirm",
            mk=mk, day=day,
        )
        text = _conflict_text(
            f"⚠️ На {format_date_ru(day)} есть активные записи ({len(conflicts)}):",
            conflicts,
            "Записи не будут удалены автоматически. Сделать выходным?",
        )
        await cb.message.edit_text(
            text,
            reply_markup=kb_conflict_bookings(
                conflicts,
                confirm_cb="adm_sch:date_off_force",
                cancel_cb=f"adm_sch:date_pick:{mk}:{day}",
                confirm_label=f"✅ Всё равно сделать выходным ({len(conflicts)})",
            ),
        )
        await cb.answer()
        return
    await set_date_override(mk, day, None, None, True)
    await cb.answer("Выходной установлен")
    await cb_date_pick_day(cb, state)


@router.callback_query(F.data == "adm_sch:date_off_force")
async def cb_date_off_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk, day = data.get("mk"), data.get("day")
    if mk and day:
        await set_date_override(mk, day, None, None, True)
    await state.clear()
    await cb.answer("Выходной установлен")
    if mk and day:
        await cb.message.edit_text(
            f"🗓 <b>{format_date_ru(day)}</b>\n\nВыходной",
            reply_markup=kb_date_override_actions(mk, day),
        )


@router.callback_query(F.data.startswith("adm_sch:date_reset:"))
async def cb_date_reset(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    await delete_date_override(mk, day)
    await cb.answer("Сброшено")
    await cb_date_pick_day(cb, state)


@router.callback_query(F.data == "adm_sch:date_set_force")
async def cb_date_set_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk, day = data.get("mk"), data.get("day")
    a, b = data.get("start"), data.get("end")
    if mk and day and a and b:
        await set_date_override(mk, day, a, b, False)
    await state.clear()
    await cb.answer("Часы обновлены")
    if mk and day:
        await cb.message.edit_text(
            f"🗓 <b>{format_date_ru(day)}</b>\n\nРабочие часы: {a}–{b}",
            reply_markup=kb_date_override_actions(mk, day),
        )


# ========== Перерывы ==========

@router.callback_query(F.data.startswith("adm_sch:breaks:"))
async def cb_breaks(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    breaks = await get_all_breaks(mk)
    await cb.message.edit_text(
        "☕ <b>Перерывы мастера</b>\n\nНажмите 🗑 чтобы удалить:",
        reply_markup=kb_breaks_list(mk, breaks),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:br_del:"))
async def cb_br_del(cb: CallbackQuery, state: FSMContext) -> None:
    bid = int(cb.data.split(":")[2])
    br = await get_break_by_id(bid)
    mk = br["master_key"] if br else None
    await delete_break(bid)
    await cb.answer("Удалено")
    if mk:
        breaks = await get_all_breaks(mk)
        await cb.message.edit_text(
            "☕ <b>Перерывы мастера</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_breaks_list(mk, breaks),
        )
    else:
        await cb.message.edit_text("☕ Перерыв удалён.", reply_markup=kb_cancel_to("adm_sch:list"))


@router.callback_query(F.data.startswith("adm_sch:br_add:"))
async def cb_br_add_start(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="br_add", mk=mk)
    await cb.message.edit_text(
        "Введите перерыв в формате: <code>день HH:MM-HH:MM</code>\n\n"
        "Примеры:\n"
        "• <code>ежедневно 14:00-14:30</code> — обед на все дни\n"
        "• <code>пн 14:00-14:30</code> — перерыв по понедельникам\n"
        "• <code>25.12.2026 15:00-16:00</code> — разовый перерыв на дату",
        reply_markup=kb_cancel_to(f"adm_sch:m:{mk}"),
    )
    await cb.answer()


@router.callback_query(F.data == "adm_sch:br_force")
async def cb_br_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk = data.get("mk")
    btype = data.get("br_type")
    weekday = data.get("br_weekday")
    day = data.get("br_day")
    start = data.get("start")
    end = data.get("end")
    if mk and start and end:
        if btype == "weekday" and weekday is not None:
            await add_break(mk, start, end, "", weekday=weekday)
        elif btype == "date" and day:
            await add_break(mk, start, end, "", day=day)
        else:
            await add_break(mk, start, end, "")
    await state.clear()
    await cb.answer("Перерыв добавлен")
    if mk:
        breaks = await get_all_breaks(mk)
        await cb.message.edit_text(
            "☕ <b>Перерывы мастера</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_breaks_list(mk, breaks),
        )


# ========== Блокировки ==========

@router.callback_query(F.data.startswith("adm_sch:block:"))
async def cb_block_menu(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await cb.message.edit_text(
        "🔒 <b>Блокировка времени</b>\n\nВыберите дату:",
        reply_markup=kb_date_pick(mk, "adm_sch:block_pick"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:block_pick:"))
async def cb_block_pick_day(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    blocks = await get_blocks(mk, day)
    lines = [f"🔒 <b>Блокировки на {format_date_ru(day)}</b>"]
    if blocks:
        for b in blocks:
            lines.append(f"• {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})")
    else:
        lines.append("Блокировок нет.")
    lines.append("\nЧтобы добавить — введите время в формате <code>HH:MM-HH:MM причина</code>")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="bl_add", mk=mk, day=day)
    await cb.message.edit_text("\n".join(lines), reply_markup=kb_blocks_list(mk, day, blocks))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:bl_del:"))
async def cb_bl_del(cb: CallbackQuery, state: FSMContext) -> None:
    bid = int(cb.data.split(":")[2])
    bl = await get_block_by_id(bid)
    mk = bl["master_key"] if bl else None
    day = bl["date"] if bl else None
    await delete_block(bid)
    await cb.answer("Удалено")
    if mk and day:
        blocks = await get_blocks(mk, day)
        lines = [f"🔒 <b>Блокировки на {format_date_ru(day)}</b>"]
        if blocks:
            for b in blocks:
                lines.append(f"• {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})")
        else:
            lines.append("Блокировок нет.")
        lines.append("\nЧтобы добавить — введите время в формате <code>HH:MM-HH:MM причина</code>")
        await state.set_state(SchState.wait_value)
        await state.update_data(kind="bl_add", mk=mk, day=day)
        await cb.message.edit_text("\n".join(lines), reply_markup=kb_blocks_list(mk, day, blocks))
    else:
        await cb.message.edit_text("🔒 Блокировка удалена.", reply_markup=kb_cancel_to("adm_sch:list"))


@router.callback_query(F.data == "adm_sch:bl_force")
async def cb_bl_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk, day = data.get("mk"), data.get("day")
    start, end = data.get("start"), data.get("end")
    reason = data.get("reason", "")
    if mk and day and start and end:
        await add_block(mk, day, start, end, reason)
    await state.clear()
    await cb.answer("Заблокировано")
    if mk and day:
        blocks = await get_blocks(mk, day)
        lines = [f"🔒 <b>Блокировки на {format_date_ru(day)}</b>"]
        if blocks:
            for b in blocks:
                lines.append(f"• {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})")
        else:
            lines.append("Блокировок нет.")
        lines.append("\nЧтобы добавить — введите время в формате <code>HH:MM-HH:MM причина</code>")
        await state.set_state(SchState.wait_value)
        await state.update_data(kind="bl_add", mk=mk, day=day)
        await cb.message.edit_text("\n".join(lines), reply_markup=kb_blocks_list(mk, day, blocks))


# ========== Отпуска ==========

@router.callback_query(F.data.startswith("adm_sch:vacation:"))
async def cb_vac_menu(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    vac = await get_vacations(mk)
    await cb.message.edit_text(
        "🏖 <b>Отпуска и больничные</b>\n\nНажмите 🗑 чтобы удалить:",
        reply_markup=kb_vacations_list(mk, vac),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:vac_del:"))
async def cb_vac_del(cb: CallbackQuery, state: FSMContext) -> None:
    vid = int(cb.data.split(":")[2])
    v = await get_vacation_by_id(vid)
    mk = v["master_key"] if v else None
    await delete_vacation(vid)
    await cb.answer("Удалено")
    if mk:
        vac = await get_vacations(mk)
        await cb.message.edit_text(
            "🏖 <b>Отпуска и больничные</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_vacations_list(mk, vac),
        )
    else:
        await cb.message.edit_text("🏖 Удалено.", reply_markup=kb_cancel_to("adm_sch:list"))


@router.callback_query(F.data.startswith("adm_sch:vac_add:"))
async def cb_vac_add(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="vac_add", mk=mk)
    await cb.message.edit_text(
        "Введите отпуск в формате: <code>ДД.ММ.ГГГГ-ДД.ММ.ГГГГ [отпуск|больничный]</code>\n\n"
        "Пример: <code>25.12.2026-30.12.2026 отпуск</code>",
        reply_markup=kb_cancel_to(f"adm_sch:m:{mk}"),
    )
    await cb.answer()


@router.callback_query(F.data == "adm_sch:vac_force")
async def cb_vac_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk = data.get("mk")
    date_from = data.get("date_from")
    date_to = data.get("date_to")
    kind_type = data.get("vac_kind", "vacation")
    if mk and date_from and date_to:
        await add_vacation(mk, date_from, date_to, kind_type)
    await state.clear()
    await cb.answer("Отпуск добавлен")
    if mk:
        vac = await get_vacations(mk)
        await cb.message.edit_text(
            "🏖 <b>Отпуска и больничные</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_vacations_list(mk, vac),
        )


# ========== Настройки ==========

@router.callback_query(F.data.startswith("adm_sch:settings:"))
async def cb_settings(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    s = await get_master_settings(mk)
    await cb.message.edit_text(
        "⏱ <b>Настройки записи</b>\n\n"
        f"Шаг слотов: <b>{s['slot_step']} мин</b>\n"
        f"Горизонт: <b>{s['horizon_days']} дн.</b>",
        reply_markup=kb_settings_menu(mk, s),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:set_step:"))
async def cb_set_step(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="set_step", mk=mk)
    await cb.message.edit_text(
        "Введите шаг слотов в минутах (например, 30):",
        reply_markup=kb_cancel_to(f"adm_sch:settings:{mk}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:set_horizon:"))
async def cb_set_horizon(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="set_horizon", mk=mk)
    await cb.message.edit_text(
        "Введите горизонт записи в днях (например, 30):",
        reply_markup=kb_cancel_to(f"adm_sch:settings:{mk}"),
    )
    await cb.answer()


# ========== Единый обработчик ввода ==========

@router.message(SchState.wait_value, F.text)
async def msg_wait(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    kind = data.get("kind")
    mk = data.get("mk")
    text = (message.text or "").strip().lower()

    if kind == "wd_start":
        t = _parse_hhmm(text)
        if not t:
            await message.answer("Неверный формат. Введите HH:MM:")
            return
        wd = data["wd"]
        day = await get_day_schedule(mk, wd)
        await set_day_schedule(mk, wd, t, day["end_time"], False)
        await state.clear()
        await message.answer(f"✅ Начало {WEEKDAY_NAMES[wd]}: {t}")
        return

    if kind == "wd_end":
        t = _parse_hhmm(text)
        if not t:
            await message.answer("Неверный формат. Введите HH:MM:")
            return
        wd = data["wd"]
        day = await get_day_schedule(mk, wd)
        await set_day_schedule(mk, wd, day["start_time"], t, False)
        await state.clear()
        await message.answer(f"✅ Окончание {WEEKDAY_NAMES[wd]}: {t}")
        return

    if kind == "wd_break":
        tp = text.replace(" ", "").split("-")
        if len(tp) != 2:
            await message.answer("Формат: HH:MM-HH:MM")
            return
        a, b = _parse_hhmm(tp[0]), _parse_hhmm(tp[1])
        if not a or not b:
            await message.answer("Неверное время")
            return
        wd = data["wd"]
        conflicts = await get_bookings_in_recurring_interval(mk, wd, a, b)
        if conflicts:
            await state.update_data(
                kind="br_confirm",
                br_type="weekday",
                br_weekday=wd,
                start=a, end=b,
            )
            txt = _conflict_text(
                f"⚠️ Найдено записей по {WEEKDAY_NAMES[wd]} в интервал {a}–{b}: {len(conflicts)}",
                conflicts,
                "Записи не будут удалены. Всё равно добавить перерыв?",
            )
            await message.answer(
                txt,
                reply_markup=kb_conflict_bookings(
                    conflicts,
                    confirm_cb="adm_sch:br_force",
                    cancel_cb=f"adm_sch:wd:{mk}:{wd}",
                    confirm_label=f"✅ Всё равно добавить ({len(conflicts)})",
                ),
            )
            return
        await add_break(mk, a, b, "", weekday=wd)
        await state.clear()
        await message.answer(f"✅ Перерыв {WEEKDAY_SHORT[wd]} {a}–{b}")
        return

    if kind == "date_set":
        parts = text.replace(" ", "").split("-")
        if len(parts) != 2:
            await message.answer("Формат: HH:MM-HH:MM")
            return
        a, b = _parse_hhmm(parts[0]), _parse_hhmm(parts[1])
        if not a or not b:
            await message.answer("Неверное время. HH:MM-HH:MM")
            return
        day = data["day"]
        conflicts = await get_bookings_for_day(day, mk)
        if conflicts:
            await state.update_data(kind="date_set_confirm", start=a, end=b)
            txt = _conflict_text(
                f"⚠️ На {format_date_ru(day)} есть активные записи ({len(conflicts)}):",
                conflicts,
                f"Новые часы: {a}–{b}. Записи не будут удалены. Применить?",
            )
            await message.answer(
                txt,
                reply_markup=kb_conflict_bookings(
                    conflicts,
                    confirm_cb="adm_sch:date_set_force",
                    cancel_cb=f"adm_sch:date_pick:{mk}:{day}",
                    confirm_label=f"✅ Всё равно применить ({len(conflicts)})",
                ),
            )
            return
        await set_date_override(mk, day, a, b, False)
        await state.clear()
        await message.answer(f"✅ На {format_date_ru(day)}: {a}–{b}")
        return

    if kind == "br_add":
        try:
            scope_str, time_str = text.rsplit(" ", 1)
        except ValueError:
            await message.answer("Формат: <день> HH:MM-HH:MM")
            return
        tp = time_str.replace(" ", "").split("-")
        if len(tp) != 2:
            await message.answer("Время: HH:MM-HH:MM")
            return
        a, b = _parse_hhmm(tp[0]), _parse_hhmm(tp[1])
        if not a or not b:
            await message.answer("Неверное время")
            return

        if scope_str in WD_MAP:
            wd = WD_MAP[scope_str]
            conflicts = await get_bookings_in_recurring_interval(mk, wd, a, b)
            if conflicts:
                await state.update_data(
                    kind="br_confirm",
                    br_type="weekday",
                    br_weekday=wd,
                    start=a, end=b,
                )
                txt = _conflict_text(
                    f"⚠️ Найдено записей по {WEEKDAY_NAMES[wd]} в интервал {a}–{b}: {len(conflicts)}",
                    conflicts,
                    "Записи не будут удалены. Всё равно добавить перерыв?",
                )
                await message.answer(
                    txt,
                    reply_markup=kb_conflict_bookings(
                        conflicts,
                        confirm_cb="adm_sch:br_force",
                        cancel_cb=f"adm_sch:m:{mk}",
                        confirm_label=f"✅ Всё равно добавить ({len(conflicts)})",
                    ),
                )
                return
            await add_break(mk, a, b, "", weekday=wd)
            await state.clear()
            await message.answer(f"✅ Перерыв {scope_str} {a}–{b}")
            return

        if scope_str == "ежедневно":
            conflicts = await get_bookings_in_recurring_interval(mk, None, a, b)
            if conflicts:
                await state.update_data(
                    kind="br_confirm",
                    br_type="daily",
                    br_weekday=None,
                    start=a, end=b,
                )
                txt = _conflict_text(
                    f"⚠️ Найдено записей в интервал {a}–{b} (все дни): {len(conflicts)}",
                    conflicts,
                    "Записи не будут удалены. Всё равно добавить перерыв?",
                )
                await message.answer(
                    txt,
                    reply_markup=kb_conflict_bookings(
                        conflicts,
                        confirm_cb="adm_sch:br_force",
                        cancel_cb=f"adm_sch:m:{mk}",
                        confirm_label=f"✅ Всё равно добавить ({len(conflicts)})",
                    ),
                )
                return
            await add_break(mk, a, b, "")
            await state.clear()
            await message.answer(f"✅ Перерыв ежедневно {a}–{b}")
            return

        try:
            dd, mm, yyyy = scope_str.split(".")
            iso = f"{yyyy}-{mm}-{dd}"
            date.fromisoformat(iso)
        except Exception:
            await message.answer("Неверная дата. Формат: 25.12.2026")
            return
        conflicts = await get_bookings_in_interval(mk, iso, a, b)
        if conflicts:
            await state.update_data(
                kind="br_confirm",
                br_type="date",
                br_day=iso,
                start=a, end=b,
            )
            txt = _conflict_text(
                f"⚠️ На {format_date_ru(iso)} в {a}–{b} попадают записи ({len(conflicts)}):",
                conflicts,
                "Записи не будут удалены. Всё равно добавить перерыв?",
            )
            await message.answer(
                txt,
                reply_markup=kb_conflict_bookings(
                    conflicts,
                    confirm_cb="adm_sch:br_force",
                    cancel_cb=f"adm_sch:m:{mk}",
                    confirm_label=f"✅ Всё равно добавить ({len(conflicts)})",
                ),
            )
            return
        await add_break(mk, a, b, "", day=iso)
        await state.clear()
        await message.answer(f"✅ Разовый перерыв {iso} {a}–{b}")
        return

    if kind == "vac_add":
        try:
            range_str, *rest = text.split(" ", 1)
            d1, d2 = range_str.split("-")
            dd, mm, yyyy = d1.split(".")
            from_iso = f"{yyyy}-{mm}-{dd}"
            dd, mm, yyyy = d2.split(".")
            to_iso = f"{yyyy}-{mm}-{dd}"
            date.fromisoformat(from_iso)
            date.fromisoformat(to_iso)
        except Exception:
            await message.answer("Формат: ДД.ММ.ГГГГ-ДД.ММ.ГГГГ [отпуск|больничный]")
            return
        kind_type = "vacation"
        if rest and rest[0].startswith("больнич"):
            kind_type = "sick"
        conflicts = await get_bookings_in_window(mk, from_iso, to_iso)
        if conflicts:
            await state.update_data(
                kind="vac_confirm",
                date_from=from_iso, date_to=to_iso, vac_kind=kind_type,
            )
            txt = _conflict_text(
                f"⚠️ В период {format_date_ru(from_iso)} — {format_date_ru(to_iso)} есть записи ({len(conflicts)}):",
                conflicts,
                "Записи не будут удалены. Всё равно добавить отпуск?",
            )
            await message.answer(
                txt,
                reply_markup=kb_conflict_bookings(
                    conflicts,
                    confirm_cb="adm_sch:vac_force",
                    cancel_cb=f"adm_sch:m:{mk}",
                    confirm_label=f"✅ Всё равно добавить ({len(conflicts)})",
                ),
            )
            return
        await add_vacation(mk, from_iso, to_iso, kind_type)
        await state.clear()
        await message.answer(f"✅ Добавлено: {from_iso} — {to_iso}")
        return

    if kind == "bl_add":
        parts = text.split(" ", 1)
        time_part = parts[0]
        reason = parts[1] if len(parts) > 1 else ""
        tp = time_part.split("-")
        if len(tp) != 2:
            await message.answer("Формат: HH:MM-HH:MM причина")
            return
        a, b = _parse_hhmm(tp[0]), _parse_hhmm(tp[1])
        if not a or not b:
            await message.answer("Неверное время. HH:MM-HH:MM")
            return
        day = data["day"]
        conflicts = await get_bookings_in_interval(mk, day, a, b)
        if conflicts:
            await state.update_data(
                kind="bl_confirm",
                start=a, end=b, reason=reason,
            )
            txt = _conflict_text(
                f"⚠️ На {format_date_ru(day)} в {a}–{b} попадают записи ({len(conflicts)}):",
                conflicts,
                "Перед блокировкой их нужно перенести или отменить.",
            )
            await message.answer(
                txt,
                reply_markup=kb_conflict_bookings(
                    conflicts,
                    confirm_cb="adm_sch:bl_force",
                    cancel_cb=f"adm_sch:block_pick:{mk}:{day}",
                    confirm_label=f"✅ Всё равно заблокировать ({len(conflicts)})",
                ),
            )
            return
        await add_block(mk, day, a, b, reason)
        await state.clear()
        await message.answer(f"✅ Заблокировано {format_date_ru(day)} {a}–{b} ({reason or '—'})")
        return

    if kind == "set_step":
        try:
            v = int(text)
            if 5 <= v <= 120:
                await set_master_setting(mk, "slot_step", v)
                await state.clear()
                await message.answer(f"✅ Шаг слотов: {v} мин")
                return
        except ValueError:
            pass
        await message.answer("Введите число от 5 до 120:")
        return

    if kind == "set_horizon":
        try:
            v = int(text)
            if 1 <= v <= 180:
                await set_master_setting(mk, "horizon_days", v)
                await state.clear()
                await message.answer(f"✅ Горизонт: {v} дн.")
                return
        except ValueError:
            pass
        await message.answer("Введите число от 1 до 180:")
        return

    if kind in ("date_set_confirm", "br_confirm", "vac_confirm", "bl_confirm"):
        await state.clear()
        await message.answer("❌ Отменено.")
        return

    await state.clear()
    await message.answer("Неизвестное действие.")
'''

for name, content in files.items():
    p = Path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    print("Updated:", name)

# ---------- 5. database/__init__.py — добавляем новые экспорты ----------
new_db_init = r'''from .db import (
    DB_PATH,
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

__all__ = [
    "DB_PATH", "cancel_booking", "cancel_booking_by_client", "create_booking",
    "format_date_ru", "get_all_bookings", "get_booking_by_id", "get_bookings_for_day",
    "get_client_cancelled", "get_client_history", "get_client_upcoming",
    "get_free_slots", "init_db", "reschedule_booking", "reschedule_booking_by_client",
    "status_label", "update_booking_field",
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
]
'''
Path("database/__init__.py").write_text(new_db_init, encoding="utf-8")
print("Updated: database/__init__.py")

print("DONE! Now run: python -c \"import app; print('app OK')\"")
