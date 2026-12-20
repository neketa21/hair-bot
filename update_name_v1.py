from pathlib import Path

files = {}

files["states/booking.py"] = r'''"""FSM states for the barbershop booking flow."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class Booking(StatesGroup):
    service = State()
    master = State()
    day = State()
    slot = State()
    name = State()       # NEW
    phone = State()
    confirm = State()
'''

files["handlers/users/booking.py"] = r'''"""Barbershop booking dialog."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from data.config import settings
from database import (
    create_booking,
    format_price,
    get_active_services,
    get_free_slots,
    get_masters_for_service,
    get_service_by_key,
)
from keyboards.inline import (
    get_cancel_keyboard,
    get_confirm_keyboard,
    get_days_keyboard,
    get_masters_keyboard,
    get_services_keyboard,
    get_slots_keyboard,
)
from states.booking import Booking

router = Router(name="users:booking")


@router.message(Command("book"))
async def cmd_book(message: Message, state: FSMContext) -> None:
    await state.clear()
    services = await get_active_services()
    if not services:
        await message.answer("Пока нет доступных услуг.")
        return
    await state.set_state(Booking.service)
    await message.answer(
        "💈 <b>MANSTYLE</b>\n\n✂️ <b>Выберите услугу</b>",
        reply_markup=get_services_keyboard(services),
    )


@router.callback_query(F.data == "booking:start")
async def cb_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await get_active_services()
    if not services:
        await callback.message.edit_text("Пока нет доступных услуг.")
        await callback.answer()
        return
    await state.set_state(Booking.service)
    await callback.message.edit_text(
        "💈 <b>MANSTYLE</b>\n\n✂️ <b>Выберите услугу</b>",
        reply_markup=get_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(Booking.service, F.data.startswith("service:"))
async def cb_service(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":", 1)[1]
    service = await get_service_by_key(key)
    if not service or not service["is_active"]:
        await callback.answer("Услуга недоступна", show_alert=True)
        return
    masters = await get_masters_for_service(service["id"])
    if not masters:
        await callback.answer("Для этой услуги пока нет мастеров", show_alert=True)
        return
    await state.update_data(
        service_id=service["id"],
        service_key=service["key"],
        service_name=service["name"],
        service_price=service["price"],
        duration=service["duration"],
    )
    await state.set_state(Booking.master)
    text = (
        f"✂️ <b>{escape(service['name'])}</b>\n\n"
        f"💰 Стоимость: <b>{format_price(service['price'])}</b>\n"
        f"⏱ Длительность: <b>{service['duration']} мин</b>\n"
    )
    if service.get("description"):
        text += f"📝 {escape(service['description'])}\n"
    text += "\nВыберите мастера:"
    await callback.message.edit_text(text, reply_markup=get_masters_keyboard(masters))
    await callback.answer()


@router.callback_query(Booking.master, F.data.startswith("master:"))
async def cb_master(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":", 1)[1]
    data = await state.get_data()
    masters = await get_masters_for_service(data["service_id"])
    master = next((m for m in masters if m["key"] == key), None)
    if not master:
        await callback.answer("Мастер недоступен", show_alert=True)
        return
    await state.update_data(master_key=master["key"], master_name=master["name"])
    await state.set_state(Booking.day)
    await callback.message.edit_text(
        f"Услуга: <b>{escape(data['service_name'])}</b> — <b>{format_price(data['service_price'])}</b>\n"
        f"Мастер: <b>{escape(master['name'])}</b>\n\nВыберите день:",
        reply_markup=get_days_keyboard(),
    )
    await callback.answer()


@router.callback_query(Booking.day, F.data.startswith("day:"))
async def cb_day(callback: CallbackQuery, state: FSMContext) -> None:
    day = callback.data.split(":", 1)[1]
    data = await state.get_data()
    free = await get_free_slots(data["master_key"], day, data["duration"])
    if not free:
        await callback.answer("На этот день нет свободных слотов", show_alert=True)
        return
    await state.update_data(day=day)
    await state.set_state(Booking.slot)
    await callback.message.edit_text(
        f"Услуга: <b>{escape(data['service_name'])}</b> — <b>{format_price(data['service_price'])}</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>\n"
        f"День: <b>{day}</b>\n\nВыберите время:",
        reply_markup=get_slots_keyboard(free),
    )
    await callback.answer()


@router.callback_query(Booking.slot, F.data.startswith("slot:"))
async def cb_slot(callback: CallbackQuery, state: FSMContext) -> None:
    slot = callback.data.split(":", 1)[1]
    await state.update_data(slot=slot)
    await state.set_state(Booking.name)
    data = await state.get_data()
    await callback.message.edit_text(
        f"Услуга: <b>{escape(data['service_name'])}</b>\n"
        f"Стоимость: <b>{format_price(data['service_price'])}</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>\n"
        f"Когда: <b>{data['day']} в {slot}</b>\n\n"
        "Как вас зовут? Напишите имя:",
        reply_markup=get_cancel_keyboard(),
    )
    await callback.answer()


@router.message(Booking.name, F.text)
async def msg_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not (2 <= len(name) <= 60) or not any(ch.isalpha() for ch in name):
        await message.answer("Пожалуйста, введите имя (2–60 символов, буквы):")
        return
    await state.update_data(client_name=name)
    await state.set_state(Booking.phone)
    await message.answer(
        f"Спасибо, <b>{escape(name)}</b>! Теперь оставьте номер телефона для подтверждения:",
        reply_markup=get_cancel_keyboard(),
    )


@router.message(Booking.phone, F.text)
async def msg_phone(message: Message, state: FSMContext) -> None:
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not (10 <= len(digits) <= 15):
        await message.answer("Похоже, это не номер. Введите телефон (например, +7 999 123-45-67):")
        return
    await state.update_data(phone=phone)
    await state.set_state(Booking.confirm)
    data = await state.get_data()
    await message.answer(
        "Проверьте запись:\n\n"
        f"Имя: <b>{escape(data.get('client_name', '—'))}</b>\n"
        f"Телефон: <b>{escape(phone)}</b>\n\n"
        f"Услуга: <b>{escape(data['service_name'])}</b>\n"
        f"Стоимость: <b>{format_price(data['service_price'])}</b>\n"
        f"Длительность: <b>{data['duration']} мин</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>\n"
        f"Когда: <b>{data['day']} в {data['slot']}</b>\n\n"
        "Всё верно?",
        reply_markup=get_confirm_keyboard(),
    )


@router.callback_query(Booking.confirm, F.data == "booking:confirm")
async def cb_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    user = callback.from_user
    client_name = data.get("client_name") or user.full_name
    ok = await create_booking(
        client_id=user.id,
        client_name=client_name,
        client_phone=data["phone"],
        master=data["master_key"],
        service=data["service_key"],
        service_id=data["service_id"],
        service_name=data["service_name"],
        service_price=data["service_price"],
        service_duration=data["duration"],
        day=data["day"],
        start_hhmm=data["slot"],
    )
    if not ok:
        free = await get_free_slots(data["master_key"], data["day"], data["duration"])
        if not free:
            await state.clear()
            await callback.message.edit_text(
                "😔 Увы, этот слот только что заняли, и на этот день больше нет свободных."
            )
        else:
            await state.set_state(Booking.slot)
            await callback.message.edit_text(
                "😔 Этот слот только что заняли. Выберите другое время:",
                reply_markup=get_slots_keyboard(free),
            )
        await callback.answer()
        return

    await state.clear()
    await callback.message.edit_text(
        "✅ <b>Вы записаны!</b>\n\n"
        f"Имя: <b>{escape(client_name)}</b>\n"
        f"Телефон: <b>{escape(data['phone'])}</b>\n\n"
        f"Услуга: <b>{escape(data['service_name'])}</b>\n"
        f"Стоимость: <b>{format_price(data['service_price'])}</b>\n"
        f"Длительность: <b>{data['duration']} мин</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>\n"
        f"Когда: <b>{data['day']} в {data['slot']}</b>\n\n"
        "Ждём вас!"
    )

    admin_text = (
        "🆕 <b>Новая запись</b>\n\n"
        f"Клиент: <b>{escape(client_name)}</b>\n"
        f"Телефон: {escape(data['phone'])}\n"
        f"Telegram: @{escape(user.username or '—')} (id={user.id})\n\n"
        f"Услуга: {escape(data['service_name'])}\n"
        f"Стоимость: {format_price(data['service_price'])}\n"
        f"Длительность: {data['duration']} мин\n"
        f"Мастер: {escape(data['master_name'])}\n"
        f"Когда: {data['day']} в {data['slot']}"
    )
    for admin_id in settings.admins:
        try:
            await callback.bot.send_message(admin_id, admin_text)
        except Exception:
            pass
    await callback.answer("Готово!")


@router.callback_query(F.data == "booking:cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Запись отменена. Если захотите — /book")
    await callback.answer()


@router.callback_query(F.data == "booking:back_service")
async def cb_back_service(callback: CallbackQuery, state: FSMContext) -> None:
    services = await get_active_services()
    await state.set_state(Booking.service)
    await callback.message.edit_text(
        "💈 <b>MANSTYLE</b>\n\n✂️ <b>Выберите услугу</b>",
        reply_markup=get_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(F.data == "booking:back_master")
async def cb_back_master(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    masters = await get_masters_for_service(data["service_id"])
    await state.set_state(Booking.master)
    await callback.message.edit_text(
        f"✂️ <b>{escape(data['service_name'])}</b>\n\n"
        f"💰 Стоимость: <b>{format_price(data['service_price'])}</b>\n"
        f"⏱ Длительность: <b>{data['duration']} мин</b>\n\n"
        "Выберите мастера:",
        reply_markup=get_masters_keyboard(masters),
    )
    await callback.answer()


@router.callback_query(F.data == "booking:back_day")
async def cb_back_day(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.set_state(Booking.day)
    await callback.message.edit_text(
        f"Услуга: <b>{escape(data['service_name'])}</b> — <b>{format_price(data['service_price'])}</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>\n\nВыберите день:",
        reply_markup=get_days_keyboard(),
    )
    await callback.answer()
'''

for name, content in files.items():
    Path(name).write_text(content, encoding="utf-8")
    print("Updated:", name)

print("DONE! Restart bot.")