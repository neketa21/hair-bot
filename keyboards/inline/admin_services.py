"""Inline keyboards for admin service management."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.services import format_price


def get_admin_services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for s in services:
        status = "🟢" if s["is_active"] else "🔴"
        rows.append([InlineKeyboardButton(
            text=f"{status} {s['name']} — {format_price(s['price'])} · {s['duration']} мин",
            callback_data=f"adm:svc:{s['id']}",
        )])
    rows.append([InlineKeyboardButton(text="✖ Закрыть", callback_data="adm:close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_service_card_keyboard(service: dict) -> InlineKeyboardMarkup:
    sid = service["id"]
    hide_text = "🔴 Скрыть услугу" if service["is_active"] else "🟢 Показать услугу"
    rows = [
        [InlineKeyboardButton(text="✏️ Название", callback_data=f"adm:edit:{sid}:name"),
         InlineKeyboardButton(text="💰 Стоимость", callback_data=f"adm:edit:{sid}:price")],
        [InlineKeyboardButton(text="⏱ Длительность", callback_data=f"adm:edit:{sid}:duration"),
         InlineKeyboardButton(text="📝 Описание", callback_data=f"adm:edit:{sid}:description")],
        [InlineKeyboardButton(text="👤 Назначить мастеров", callback_data=f"adm:masters:{sid}")],
        [InlineKeyboardButton(text=hide_text, callback_data=f"adm:toggle:{sid}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="adm:list")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_masters_keyboard(service_id: int, masters: list[dict], selected: set[str]) -> InlineKeyboardMarkup:
    rows = []
    for m in masters:
        mark = "✅" if m["key"] in selected else "⬜"
        rows.append([InlineKeyboardButton(
            text=f"{mark} {m['name']}",
            callback_data=f"adm:mtoggle:{service_id}:{m['key']}",
        )])
    rows.append([InlineKeyboardButton(text="Готово", callback_data=f"adm:svc:{service_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_cancel_keyboard(service_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅ Отмена", callback_data=f"adm:svc:{service_id}"),
    ]])
