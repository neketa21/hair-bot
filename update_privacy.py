from pathlib import Path

# ---------- 1. database/privacy.py ----------
Path("database/privacy.py").write_text(r'''"""Анонимизация персональных данных клиента."""
from __future__ import annotations

import aiosqlite

from .db import DB_PATH


async def count_client_bookings(client_id: int) -> int:
    """Сколько записей привязано к Telegram ID клиента."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM bookings WHERE client_id = ?", (client_id,)
        ) as cur:
            return (await cur.fetchone())[0]


async def anonymize_client(client_id: int) -> int:
    """Обезличивает данные клиента: имя → 'Удалённый клиент', телефон и client_id → NULL."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE bookings "
            "SET client_name = 'Удалённый клиент', client_phone = NULL, client_id = NULL "
            "WHERE client_id = ?",
            (client_id,),
        )
        await db.commit()
        return cur.rowcount
''', encoding="utf-8")
print("Created: database/privacy.py")

# ---------- 2. keyboards/inline/privacy.py ----------
Path("keyboards/inline/privacy.py").write_text(r'''from __future__ import annotations
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def kb_privacy_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data="privacy:delete_yes")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="privacy:delete_no")],
    ])
''', encoding="utf-8")
print("Created: keyboards/inline/privacy.py")

# ---------- 3. handlers/users/privacy.py ----------
Path("handlers/users/privacy.py").write_text(r'''"""Политика ПД и удаление персональных данных клиента."""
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
''', encoding="utf-8")
print("Created: handlers/users/privacy.py")

# ---------- 4. handlers/__init__.py ----------
Path("handlers/__init__.py").write_text(r'''"""Collects all routers into a single root router."""
from __future__ import annotations

from aiogram import Router

from . import channels, errors, groups
from .users import (
    admin_booking,
    admin_menu,
    admin_schedule,
    admin_services,
    booking,
    callbacks,
    echo,
    help,
    info,
    my_bookings,
    privacy,
    start,
)


def setup_routers() -> Router:
    router = Router(name="main")
    router.include_routers(
        start.router,
        help.router,
        callbacks.router,
        info.router,
        privacy.router,
        my_bookings.router,
        admin_menu.router,
        admin_services.router,
        admin_schedule.router,
        admin_booking.router,
        booking.router,
        groups.router,
        channels.router,
        errors.router,
        echo.router,
    )
    return router
''', encoding="utf-8")
print("Updated: handlers/__init__.py")

# ---------- 5. keyboards/inline/__init__.py ----------
Path("keyboards/inline/__init__.py").write_text(r'''"""Inline keyboards — public API."""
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
from .privacy import kb_privacy_confirm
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
    "kb_privacy_confirm",
    "get_start_keyboard",
]
''', encoding="utf-8")
print("Updated: keyboards/inline/__init__.py")

# ---------- 6. utils/set_botcommands.py ----------
Path("utils/set_botcommands.py").write_text(r'''"""Bot command menu entries."""
from __future__ import annotations

from aiogram.types import BotCommand

commands = [
    BotCommand(command="start", description="Главное меню"),
    BotCommand(command="help", description="Помощь"),
    BotCommand(command="book", description="Записаться"),
    BotCommand(command="privacy", description="Политика ПД"),
    BotCommand(command="delete_me", description="Удалить мои данные"),
]
''', encoding="utf-8")
print("Updated: utils/set_botcommands.py")

# ---------- 7. handlers/users/booking.py — согласие при вводе телефона ----------
p_booking = Path("handlers/users/booking.py")
if p_booking.exists():
    text = p_booking.read_text(encoding="utf-8")
    old = '''    await message.answer(
        f"Спасибо, <b>{escape(name)}</b>! Теперь оставьте номер телефона для подтверждения:",
        reply_markup=get_cancel_keyboard(),
    )'''
    new = '''    await message.answer(
        f"Спасибо, <b>{escape(name)}</b>! Теперь оставьте номер телефона для подтверждения:\\n\\n"
        "<i>Нажимая «Отправить», вы соглашаетесь на обработку персональных данных "
        "(имя, телефон, Telegram ID) для оформления записи и напоминаний. Подробнее: /privacy</i>",
        reply_markup=get_cancel_keyboard(),
    )'''
    if old in text:
        text = text.replace(old, new)
        p_booking.write_text(text, encoding="utf-8")
        print("Updated: handlers/users/booking.py (consent text added)")
    else:
        print("WARNING: booking.py — consent block not found (maybe already changed)")
else:
    print("WARNING: handlers/users/booking.py not found")

print("DONE! Now run: python -c \"import app; print('app OK')\"")