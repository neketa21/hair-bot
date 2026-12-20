"""Политика ПД и удаление персональных данных клиента."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from database.privacy import anonymize_client, count_client_bookings
from keyboards.inline import kb_privacy_confirm

router = Router(name="users:privacy")

PRIVACY_TEXT = (
    "🔒 <b>Политика обработки персональных данных</b>\n\n"
    "Мы обрабатываем:\n"
    "• Имя — для оформления записи\n"
    "• Телефон — для подтверждения и связи\n"
    "• Telegram ID — для уведомлений и напоминаний\n\n"
    "Данные используются только для записи и напоминаний. "
    "Мы не передаём их третьим лицам.\n\n"
    "Вы можете удалить свои данные командой /delete_me. "
    "После удаления записи останутся в обезличенном виде (для статистики), "
    "а имя, телефон и Telegram ID будут удалены.\n\n"
    "По вопросам: @ManHairStyle_bot"
)


@router.message(Command("privacy"))
async def cmd_privacy(message: Message) -> None:
    await message.answer(PRIVACY_TEXT)


@router.message(Command("delete_me"))
async def cmd_delete_me(message: Message) -> None:
    user_id = message.from_user.id
    count = await count_client_bookings(user_id)
    if count == 0:
        await message.answer("У вас нет сохранённых персональных данных.")
        return
    await message.answer(
        f"⚠️ У вас есть <b>{count}</b> записей. Удалить персональные данные "
        "(имя, телефон, Telegram ID)?\n\n"
        "Записи останутся в обезличенном виде для статистики.",
        reply_markup=kb_privacy_confirm(),
    )


@router.callback_query(F.data == "privacy:delete_yes")
async def cb_delete_yes(callback: CallbackQuery) -> None:
    user_id = callback.from_user.id
    count = await anonymize_client(user_id)
    await callback.message.edit_text(
        f"✅ Персональные данные удалены. Обезличено записей: <b>{count}</b>.\n\n"
        "Если захотите записаться снова — /start"
    )
    await callback.answer("Данные удалены")


@router.callback_query(F.data == "privacy:delete_no")
async def cb_delete_no(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Отмена. Данные не изменены.")
    await callback.answer()
