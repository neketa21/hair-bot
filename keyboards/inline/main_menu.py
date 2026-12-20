from __future__ import annotations
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💈 Записаться", callback_data="booking:start")],
        [InlineKeyboardButton(text="📅 Мои записи", callback_data="my:list")],
        [InlineKeyboardButton(text="💰 Услуги и цены", callback_data="info:services")],
        [InlineKeyboardButton(text="👤 Наши мастера", callback_data="info:masters")],
        [InlineKeyboardButton(text="📍 Контакты", callback_data="info:contacts")],
    ])
