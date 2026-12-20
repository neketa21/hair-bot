from __future__ import annotations
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def kb_privacy_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data="privacy:delete_yes")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="privacy:delete_no")],
    ])
