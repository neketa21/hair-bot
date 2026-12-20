"""Handles the /start command."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from keyboards.inline import get_main_menu

router = Router(name="users:start")


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    name = message.from_user.first_name if message.from_user else "друг"
    await message.answer(
        f"💈 <b>MANSTYLE</b>\n\n"
        f"Привет, <b>{name}</b>!\n\n"
        "Выберите действие 👇",
        reply_markup=get_main_menu(),
    )
