from __future__ import annotations
from zoneinfo import ZoneInfo

from datetime import date, timedelta, timezone, datetime, time

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.services import format_price


def get_admin_booking_services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{s['name']} — {format_price(s['price'])}",
            callback_data=f"adm_bk:service:{s['key']}",
        )]
        for s in services
    ]
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="adm_bk:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_masters_keyboard(masters: list[dict]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=m["name"], callback_data=f"adm_bk:master:{m['key']}")] for m in masters]
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="adm_bk:back_service")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_days_keyboard() -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        label = f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"adm_bk:day:{d.isoformat()}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="adm_bk:back_master")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_slots_keyboard(free_slots: list[str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for slot in free_slots:
        row.append(InlineKeyboardButton(text=slot, callback_data=f"adm_bk:slot:{slot}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="adm_bk:back_day")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_skip_keyboard(back_cb: str, skip_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Пропустить", callback_data=skip_cb),
        InlineKeyboardButton(text="⬅ Назад", callback_data=back_cb),
    ]])


def get_admin_booking_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Создать запись", callback_data="adm_bk:confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_bk:cancel")],
    ])


def get_admin_booking_cancel_only_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="adm_bk:cancel"),
    ]])


def get_booking_detail_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Перенести", callback_data=f"adm:bk:resched:{booking_id}"),
         InlineKeyboardButton(text="❌ Отменить", callback_data=f"adm:bk:cancel:{booking_id}")],
        [InlineKeyboardButton(text="✏️ Имя", callback_data=f"adm:bk:edit:name:{booking_id}"),
         InlineKeyboardButton(text="✏️ Телефон", callback_data=f"adm:bk:edit:phone:{booking_id}"),
         InlineKeyboardButton(text="✏️ Комментарий", callback_data=f"adm:bk:edit:comment:{booking_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="adm:main")],
    ])


def get_booking_cancel_confirm_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Да, отменить", callback_data=f"adm:bk:cancel_yes:{booking_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm:bk:view:{booking_id}")],
    ])


def get_admin_main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Расписание сегодня", callback_data="adm:schedule_today")],
        [InlineKeyboardButton(text="➕ Создать запись", callback_data="adm:create_booking")],
        [InlineKeyboardButton(text="👥 Все записи", callback_data="adm:all_bookings:0")],
        [InlineKeyboardButton(text="🗓 Управление графиком", callback_data="adm:schedule")],
        [InlineKeyboardButton(text="✂️ Управление услугами", callback_data="adm:services")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats:today")],
        [InlineKeyboardButton(text="✖ Закрыть", callback_data="adm:close")],
    ])


def get_back_to_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main"),
    ]])


def get_resched_days_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        label = f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"adm_rsch:day:{booking_id}:{d.isoformat()}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm:bk:view:{booking_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_resched_slots_keyboard(booking_id: int, free_slots: list[str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for slot in free_slots:
        row.append(InlineKeyboardButton(text=slot, callback_data=f"adm_rsch:slot:{booking_id}:{slot}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm:bk:resched:{booking_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
