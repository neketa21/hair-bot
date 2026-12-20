"""Info sections: services, masters, contacts."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery

from database import format_price, get_active_services, get_all_masters
from keyboards.inline import get_main_menu

router = Router(name="users:info")

CONTACTS_TEXT = (
    "📍 <b>Контакты</b>\n\n"
    "Адрес: Санкт-Петербург, ул. Примерная, 15\n"
    "Телефон: +7 (999) 123-45-67\n"
    "Telegram: @ManHairStyle_bot"
)


@router.callback_query(F.data == "menu:main")
async def cb_main_menu(callback: CallbackQuery) -> None:
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer("💈 <b>MANSTYLE</b>\n\nВыберите действие 👇", reply_markup=get_main_menu())
    await callback.answer()


@router.callback_query(F.data == "info:services")
async def cb_info_services(callback: CallbackQuery) -> None:
    services = await get_active_services()
    if not services:
        await callback.answer("Пока нет услуг", show_alert=True)
        return
    lines = ["💰 <b>Услуги и цены</b>\n"]
    for s in services:
        lines.append(f"• <b>{escape(s['name'])}</b> — {format_price(s['price'])} · {s['duration']} мин")
    lines.append("\nДля записи нажмите «💈 Записаться» в главном меню.")
    await callback.message.edit_text("\n".join(lines), reply_markup=get_main_menu())
    await callback.answer()


@router.callback_query(F.data == "info:masters")
async def cb_info_masters(callback: CallbackQuery) -> None:
    masters = await get_all_masters(active_only=True)
    if not masters:
        await callback.answer("Пока нет мастеров", show_alert=True)
        return
    lines = ["👤 <b>Наши мастера</b>\n"]
    for m in masters:
        lines.append(f"• {escape(m['name'])}")
    await callback.message.edit_text("\n".join(lines), reply_markup=get_main_menu())
    await callback.answer()


@router.callback_query(F.data == "info:contacts")
async def cb_info_contacts(callback: CallbackQuery) -> None:
    await callback.message.edit_text(CONTACTS_TEXT, reply_markup=get_main_menu())
    await callback.answer()
