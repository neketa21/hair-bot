from __future__ import annotations
from zoneinfo import ZoneInfo
from datetime import date, timedelta, timezone, datetime, time
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def kb_my_menu(upcoming_count: int, history_count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🟢 Предстоящие записи ({upcoming_count})", callback_data="my:upcoming")],
        [InlineKeyboardButton(text=f"📜 История посещений ({history_count})", callback_data="my:history")],
        [InlineKeyboardButton(text="❌ Отменённые записи", callback_data="my:cancelled")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:main")],
    ])


def kb_upcoming_list(bookings: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for b in bookings:
        day = b["start_time"][:10]
        time_ = b["start_time"][11:16]
        rows.append([InlineKeyboardButton(
            text=f"📋 Запись №{b['id']} · {day} {time_} · {b['service_name'] or b['service']}",
            callback_data=f"my:view:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="my:list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_history_list(bookings: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for b in bookings:
        day = b["start_time"][:10]
        rows.append([InlineKeyboardButton(
            text=f"📜 {day} · {b['service_name'] or b['service']}",
            callback_data=f"my:view:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="🔄 Повторить последнюю запись", callback_data="my:repeat")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="my:list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_cancelled_list(bookings: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for b in bookings:
        day = b["start_time"][:10]
        rows.append([InlineKeyboardButton(
            text=f"🔴 {day} · {b['service_name'] or b['service']}",
            callback_data=f"my:view:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="my:list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_booking_card(booking_id: int, can_manage: bool) -> InlineKeyboardMarkup:
    rows = []
    if can_manage:
        rows.append([
            InlineKeyboardButton(text="🔄 Перенести запись", callback_data=f"my:resched:{booking_id}"),
            InlineKeyboardButton(text="❌ Отменить запись", callback_data=f"my:cancel:{booking_id}"),
        ])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="my:list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_cancel_confirm(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, отменить", callback_data=f"my:cancel_yes:{booking_id}")],
        [InlineKeyboardButton(text="⬅ Нет, оставить", callback_data=f"my:view:{booking_id}")],
    ])


def kb_resched_days(booking_id: int) -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date()
    rows = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        rows.append([InlineKeyboardButton(
            text=f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}",
            callback_data=f"my:resched_day:{booking_id}:{d.isoformat()}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"my:view:{booking_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_resched_slots(booking_id: int, free_slots: list[str]) -> InlineKeyboardMarkup:
    rows = []
    row = []
    for slot in free_slots:
        row.append(InlineKeyboardButton(text=slot, callback_data=f"my:resched_slot:{booking_id}:{slot}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"my:resched:{booking_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_back_to_main() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:main"),
    ]])
