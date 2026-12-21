"""Manual booking by admin + booking detail actions (reschedule, edit)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database import (
    create_booking,
    format_date_ru,
    format_price,
    get_active_services,
    get_free_slots,
    get_masters_for_service,
    get_service_by_key,
)
from keyboards.inline import (
    get_admin_booking_cancel_only_keyboard,
    get_admin_booking_confirm_keyboard,
    get_admin_booking_days_keyboard,
    get_admin_booking_masters_keyboard,
    get_admin_booking_services_keyboard,
    get_admin_booking_skip_keyboard,
    get_admin_booking_slots_keyboard,
    get_back_to_admin_keyboard,
    get_booking_detail_keyboard,
    get_resched_days_keyboard,
    get_resched_slots_keyboard,
)
from states.admin_booking import AdminBooking, AdminEditField, AdminReschedule
from utils.admin import IsAdmin

router = Router(name="users:admin_booking")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


# ============ MANUAL BOOKING FLOW ============

@router.callback_query(F.data == "adm:create_booking")
async def cb_create_booking(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await get_active_services()
    if not services:
        await callback.answer("Нет активных услуг", show_alert=True)
        return
    await state.set_state(AdminBooking.service)
    await callback.message.edit_text(
        "➕ <b>Создание новой записи</b>\n\n<i>Шаг 1 из 6</i>\n\nВыберите услугу:",
        reply_markup=get_admin_booking_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(AdminBooking.service, F.data.startswith("adm_bk:service:"))
async def cb_ab_service(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":", 2)[2]
    service = await get_service_by_key(key)
    if not service or not service["is_active"]:
        await callback.answer("Услуга недоступна", show_alert=True)
        return
    masters = await get_masters_for_service(service["id"])
    if not masters:
        await callback.answer("Для услуги нет мастеров", show_alert=True)
        return
    await state.update_data(
        service_id=service["id"],
        service_key=service["key"],
        service_name=service["name"],
        service_price=service["price"],
        duration=service["duration"],
    )
    await state.set_state(AdminBooking.master)
    await callback.message.edit_text(
        "👤 <b>Выберите мастера</b>\n\n<i>Шаг 2 из 6</i>",
        reply_markup=get_admin_booking_masters_keyboard(masters),
    )
    await callback.answer()


@router.callback_query(AdminBooking.service, F.data == "adm_bk:cancel")
async def cb_ab_cancel_from_service(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Создание записи отменено.", reply_markup=get_back_to_admin_keyboard())
    await callback.answer()


@router.callback_query(AdminBooking.master, F.data.startswith("adm_bk:master:"))
async def cb_ab_master(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.split(":", 2)[2]
    data = await state.get_data()
    masters = await get_masters_for_service(data["service_id"])
    master = next((m for m in masters if m["key"] == key), None)
    if not master:
        await callback.answer("Мастер недоступен", show_alert=True)
        return
    await state.update_data(master_key=master["key"], master_name=master["name"])
    await state.set_state(AdminBooking.day)
    await callback.message.edit_text(
        f"📅 <b>Выберите дату</b>\n\n<i>Шаг 3 из 6</i>\n\n"
        f"Услуга: <b>{escape(data['service_name'])}</b> — {format_price(data['service_price'])}\n"
        f"Мастер: <b>{escape(master['name'])}</b>",
        reply_markup=get_admin_booking_days_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminBooking.master, F.data == "adm_bk:back_service")
async def cb_ab_back_service(callback: CallbackQuery, state: FSMContext) -> None:
    services = await get_active_services()
    await state.set_state(AdminBooking.service)
    await callback.message.edit_text(
        "➕ <b>Создание новой записи</b>\n\n<i>Шаг 1 из 6</i>\n\nВыберите услугу:",
        reply_markup=get_admin_booking_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(AdminBooking.day, F.data.startswith("adm_bk:day:"))
async def cb_ab_day(callback: CallbackQuery, state: FSMContext) -> None:
    day = callback.data.split(":", 2)[2]
    data = await state.get_data()
    free = await get_free_slots(data["master_key"], day, data["duration"])
    if not free:
        await callback.answer("На этот день нет свободных слотов", show_alert=True)
        return
    await state.update_data(day=day)
    await state.set_state(AdminBooking.slot)
    await callback.message.edit_text(
        f"🕐 <b>Выберите время</b>\n\n<i>Шаг 4 из 6</i>\n\n"
        f"Услуга: <b>{escape(data['service_name'])}</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>\n"
        f"День: <b>{format_date_ru(day)}</b>",
        reply_markup=get_admin_booking_slots_keyboard(free),
    )
    await callback.answer()


@router.callback_query(AdminBooking.day, F.data == "adm_bk:back_master")
async def cb_ab_back_master(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    masters = await get_masters_for_service(data["service_id"])
    await state.set_state(AdminBooking.master)
    await callback.message.edit_text(
        "👤 <b>Выберите мастера</b>\n\n<i>Шаг 2 из 6</i>",
        reply_markup=get_admin_booking_masters_keyboard(masters),
    )
    await callback.answer()


@router.callback_query(AdminBooking.slot, F.data.startswith("adm_bk:slot:"))
async def cb_ab_slot(callback: CallbackQuery, state: FSMContext) -> None:
    slot = callback.data.split(":", 2)[2]
    await state.update_data(slot=slot)
    await state.set_state(AdminBooking.name)
    await callback.message.edit_text(
        "👤 <b>Введите имя клиента</b>\n\n<i>Шаг 5 из 6</i>\n\nПример: Александр",
        reply_markup=get_admin_booking_cancel_only_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminBooking.slot, F.data == "adm_bk:back_day")
async def cb_ab_back_day(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.set_state(AdminBooking.day)
    await callback.message.edit_text(
        f"📅 <b>Выберите дату</b>\n\n<i>Шаг 3 из 6</i>\n\n"
        f"Услуга: <b>{escape(data['service_name'])}</b>\n"
        f"Мастер: <b>{escape(data['master_name'])}</b>",
        reply_markup=get_admin_booking_days_keyboard(),
    )
    await callback.answer()


@router.message(AdminBooking.name, F.text)
async def msg_ab_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not (2 <= len(name) <= 60) or not any(ch.isalpha() for ch in name):
        await message.answer("Введите имя (2–60 символов, буквы):")
        return
    await state.update_data(client_name=name)
    await state.set_state(AdminBooking.phone)
    await message.answer(
        f"📱 <b>Введите номер телефона клиента</b>\n\n"
        f"Клиент: <b>{escape(name)}</b>\n\n"
        "Можно пропустить — запись без телефона.",
        reply_markup=get_admin_booking_skip_keyboard("adm_bk:to_name", "adm_bk:skip_phone"),
    )


@router.callback_query(AdminBooking.phone, F.data == "adm_bk:skip_phone")
async def cb_ab_skip_phone(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(client_phone=None)
    await state.set_state(AdminBooking.comment)
    await callback.message.edit_text(
        "📝 <b>Добавьте комментарий к записи</b>\n\n"
        "Например: клиент записался по телефону.\n\nМожно пропустить.",
        reply_markup=get_admin_booking_skip_keyboard("adm_bk:back_phone", "adm_bk:skip_comment"),
    )
    await callback.answer()


@router.callback_query(AdminBooking.phone, F.data == "adm_bk:to_name")
async def cb_ab_to_name(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminBooking.name)
    await callback.message.edit_text(
        "👤 <b>Введите имя клиента</b>\n\n<i>Шаг 5 из 6</i>\n\nПример: Александр",
        reply_markup=get_admin_booking_cancel_only_keyboard(),
    )
    await callback.answer()


@router.message(AdminBooking.phone, F.text)
async def msg_ab_phone(message: Message, state: FSMContext) -> None:
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not (10 <= len(digits) <= 15):
        await message.answer("Похоже, это не номер. Введите телефон или нажмите «Пропустить»:")
        return
    await state.update_data(client_phone=phone)
    await state.set_state(AdminBooking.comment)
    await message.answer(
        "📝 <b>Добавьте комментарий к записи</b>\n\n"
        "Например: клиент записался по телефону.\n\nМожно пропустить.",
        reply_markup=get_admin_booking_skip_keyboard("adm_bk:back_phone", "adm_bk:skip_comment"),
    )


@router.callback_query(AdminBooking.comment, F.data == "adm_bk:back_phone")
async def cb_ab_back_phone(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.set_state(AdminBooking.phone)
    await callback.message.edit_text(
        f"📱 <b>Введите номер телефона клиента</b>\n\n"
        f"Клиент: <b>{escape(data.get('client_name', '—'))}</b>\n\n"
        "Можно пропустить — запись без телефона.",
        reply_markup=get_admin_booking_skip_keyboard("adm_bk:to_name", "adm_bk:skip_phone"),
    )
    await callback.answer()


@router.callback_query(AdminBooking.comment, F.data == "adm_bk:skip_comment")
async def cb_ab_skip_comment(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(comment=None)
    await state.set_state(AdminBooking.confirm)
    await callback.message.edit_text(await _confirm_text(state), reply_markup=get_admin_booking_confirm_keyboard())
    await callback.answer()


@router.message(AdminBooking.comment, F.text)
async def msg_ab_comment(message: Message, state: FSMContext) -> None:
    comment = (message.text or "").strip()
    if len(comment) > 300:
        await message.answer("Комментарий не должен превышать 300 символов:")
        return
    await state.update_data(comment=comment)
    await state.set_state(AdminBooking.confirm)
    await message.answer(await _confirm_text(state), reply_markup=get_admin_booking_confirm_keyboard())


async def _confirm_text(state: FSMContext) -> str:
    data = await state.get_data()
    phone = data.get("client_phone") or "—"
    comment = data.get("comment") or "—"
    start = data["slot"]
    duration = data["duration"]
    h, m = start.split(":")
    from datetime import time, timedelta, datetime as dt
    start_dt = dt.combine(date.today(), time(int(h), int(m)))
    end_dt = start_dt + timedelta(minutes=duration)
    end_str = end_dt.strftime("%H:%M")
    return (
        "📋 <b>Проверьте новую запись</b>\n\n"
        f"👤 Клиент: <b>{escape(data['client_name'])}</b>\n"
        f"📱 Телефон: {escape(phone)}\n\n"
        f"✂️ Услуга: <b>{escape(data['service_name'])}</b>\n"
        f"💈 Мастер: <b>{escape(data['master_name'])}</b>\n\n"
        f"📅 {format_date_ru(data['day'])}\n"
        f"🕐 {start}–{end_str}\n\n"
        f"💰 Стоимость: <b>{format_price(data['service_price'])}</b>\n\n"
        f"📌 Источник: Ручная запись\n"
        f"📝 Комментарий: {escape(comment)}"
    )


@router.callback_query(AdminBooking.confirm, F.data == "adm_bk:confirm")
async def cb_ab_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    admin = callback.from_user
    booking_id = await create_booking(
        client_id=None,
        client_name=data["client_name"],
        client_phone=data.get("client_phone"),
        master=data["master_key"],
        service=data["service_key"],
        service_id=data["service_id"],
        service_name=data["service_name"],
        service_price=data["service_price"],
        service_duration=data["duration"],
        day=data["day"],
        start_hhmm=data["slot"],
        source="admin",
        comment=data.get("comment"),
        created_by=admin.id,
    )
    if not booking_id:
        free = await get_free_slots(data["master_key"], data["day"], data["duration"])
        if not free:
            await state.clear()
            await callback.message.edit_text(
                "😔 Слот заняли, и на этот день больше нет свободных.",
                reply_markup=get_back_to_admin_keyboard(),
            )
        else:
            await state.set_state(AdminBooking.slot)
            await callback.message.edit_text(
                "😔 Слот только что заняли. Выберите другое время:",
                reply_markup=get_admin_booking_slots_keyboard(free),
            )
        await callback.answer()
        return

    await state.clear()
    await callback.message.edit_text(
        f"✅ <b>Запись #{booking_id} создана!</b>\n\n"
        f"👤 {escape(data['client_name'])}\n"
        f"📅 {format_date_ru(data['day'])} в {data['slot']}\n"
        f"✂️ {escape(data['service_name'])} · {escape(data['master_name'])}\n"
        f"💰 {format_price(data['service_price'])}",
        reply_markup=get_back_to_admin_keyboard(),
    )
    await callback.answer("Запись создана")


@router.callback_query(AdminBooking.confirm, F.data == "adm_bk:cancel")
async def cb_ab_cancel_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Создание записи отменено.", reply_markup=get_back_to_admin_keyboard())
    await callback.answer()


# ============ RESCHEDULE ============

@router.callback_query(F.data.startswith("adm:bk:resched:"))
async def cb_resched_start(callback: CallbackQuery, state: FSMContext) -> None:
    from database import get_booking_by_id
    booking_id = int(callback.data.split(":")[3])
    b = await get_booking_by_id(booking_id)
    if not b or b["status"] != "active":
        await callback.answer("Запись не активна", show_alert=True)
        return
    await state.update_data(booking_id=booking_id)
    await state.set_state(AdminReschedule.day)
    await callback.message.edit_text(
        f"🔄 <b>Перенос записи #{booking_id}</b>\n\n"
        f"Клиент: {b['client_name']}\n"
        f"Сейчас: {format_date_ru(b['start_time'][:10])} в {b['start_time'][11:16]}\n\n"
        "Выберите новый день:",
        reply_markup=get_resched_days_keyboard(booking_id),
    )
    await callback.answer()


@router.callback_query(AdminReschedule.day, F.data.startswith("adm_rsch:day:"))
async def cb_resched_day(callback: CallbackQuery, state: FSMContext) -> None:
    from database import get_booking_by_id
    parts = callback.data.split(":")
    booking_id = int(parts[2])
    new_day = parts[3]
    b = await get_booking_by_id(booking_id)
    if not b or b["status"] != "active":
        await callback.answer("Запись не активна", show_alert=True)
        return
    duration = b["service_duration"] or 60
    free = await get_free_slots(b["master"], new_day, duration, exclude_id=booking_id)
    if not free:
        await callback.answer("На этот день нет свободных слотов", show_alert=True)
        return
    await state.update_data(booking_id=booking_id, new_day=new_day)
    await state.set_state(AdminReschedule.slot)
    await callback.message.edit_text(
        f"🔄 <b>Перенос записи #{booking_id}</b>\n\n"
        f"День: <b>{format_date_ru(new_day)}</b>\n\nВыберите время:",
        reply_markup=get_resched_slots_keyboard(booking_id, free),
    )
    await callback.answer()


@router.callback_query(AdminReschedule.slot, F.data.startswith("adm_rsch:slot:"))
async def cb_resched_slot(callback: CallbackQuery, state: FSMContext) -> None:
    from database import get_booking_by_id, reschedule_booking
    parts = callback.data.split(":")
    booking_id = int(parts[2])
    new_slot = parts[3]
    data = await state.get_data()
    new_day = data.get("new_day")
    if not new_day:
        await callback.answer("Ошибка: день не выбран", show_alert=True)
        return
    ok = await reschedule_booking(booking_id, new_day, new_slot)
    if not ok:
        await callback.answer("Слот занят. Выберите другой.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        f"✅ Запись #{booking_id} перенесена на {format_date_ru(new_day)} в {new_slot}.",
        reply_markup=get_back_to_admin_keyboard(),
    )
    b = await get_booking_by_id(booking_id)
    if b and b.get("client_id"):
        try:
            await callback.bot.send_message(
                b["client_id"],
                f"🔄 Ваша запись перенесена.\n\n"
                f"Новое время: {format_date_ru(new_day)} в {new_slot}\n"
                f"Услуга: {b['service_name'] or b['service']}\n"
                f"Мастер: {b['master']}",
            )
        except Exception:
            pass
    await callback.answer("Перенесено")


# ============ EDIT FIELDS ============

@router.callback_query(F.data.startswith("adm:bk:edit:"))
async def cb_edit_start(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    field = parts[3]   # name / phone / comment
    booking_id = int(parts[4])
    await state.update_data(booking_id=booking_id, field=field)
    await state.set_state(AdminEditField.waiting)
    prompts = {
        "name": "Введите новое имя клиента:",
        "phone": "Введите новый телефон (или «-», чтобы очистить):",
        "comment": "Введите новый комментарий (или «-», чтобы очистить):",
    }
    await callback.message.edit_text(
        prompts.get(field, "Введите новое значение:"),
        reply_markup=get_back_to_admin_keyboard(),
    )
    await callback.answer()


@router.message(AdminEditField.waiting, F.text)
async def msg_edit_value(message: Message, state: FSMContext) -> None:
    from database import get_booking_by_id, update_booking_field
    data = await state.get_data()
    booking_id = data["booking_id"]
    field = data["field"]
    raw = (message.text or "").strip()

    if field == "name":
        if not (2 <= len(raw) <= 60) or not any(ch.isalpha() for ch in raw):
            await message.answer("Введите имя (2–60 символов, буквы):")
            return
        await update_booking_field(booking_id, "client_name", raw)
    elif field == "phone":
        if raw == "-":
            await update_booking_field(booking_id, "client_phone", None)
        else:
            digits = "".join(ch for ch in raw if ch.isdigit())
            if not (10 <= len(digits) <= 15):
                await message.answer("Неверный формат телефона. Введите телефон или «-» для очистки:")
                return
            await update_booking_field(booking_id, "client_phone", raw)
    elif field == "comment":
        if raw == "-":
            await update_booking_field(booking_id, "comment", None)
        else:
            if len(raw) > 300:
                await message.answer("Слишком длинный комментарий (макс 300). Попробуйте снова:")
                return
            await update_booking_field(booking_id, "comment", raw)
    await state.clear()
    b = await get_booking_by_id(booking_id)
    await message.answer(
        f"✅ Поле обновлено.\n\nЗапись #{booking_id}: {b['client_name']} · {b['start_time'][:16]}",
        reply_markup=get_back_to_admin_keyboard(),
    )
