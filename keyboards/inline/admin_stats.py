from __future__ import annotations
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
