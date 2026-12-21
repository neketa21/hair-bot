"""Inline keyboards for the barbershop booking flow."""
from __future__ import annotations
from zoneinfo import ZoneInfo

from datetime import date, timedelta, timezone, datetime, time

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.services import format_price


def get_services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{s['name']} · {s['duration']} мин · {format_price(s['price'])}",
            callback_data=f"service:{s['key']}",
        )]
        for s in services
    ]
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="booking:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_masters_keyboard(masters: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=m["name"], callback_data=f"master:{m['key']}")]
        for m in masters
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="booking:back_service")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_days_keyboard() -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        label = f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"day:{d.isoformat()}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="booking:back_master")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_slots_keyboard(free_slots: list[str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for slot in free_slots:
        row.append(InlineKeyboardButton(text=slot, callback_data=f"slot:{slot}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="booking:back_day")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data="booking:confirm"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="booking:cancel"),
    ]])


def get_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="booking:cancel"),
    ]])
