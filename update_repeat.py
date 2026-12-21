from pathlib import Path

handlers_code = r'''"""Client's 'My bookings' section: list, view, cancel, reschedule, repeat."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from data.config import settings
from database import (
    cancel_booking_by_client,
    format_date_ru,
    format_price,
    get_booking_by_id,
    get_client_cancelled,
    get_client_history,
    get_client_upcoming,
    get_free_slots,
    get_master_by_key,
    get_masters_for_service,
    get_service_by_key,
    reschedule_booking_by_client,
    status_label,
)
from keyboards.inline import (
    get_days_keyboard,
    kb_booking_card,
    kb_cancel_confirm,
    kb_cancelled_list,
    kb_history_list,
    kb_my_menu,
    kb_resched_days,
    kb_resched_slots,
    kb_upcoming_list,
)
from states.booking import Booking
from states.client_reschedule import ClientReschedule

router = Router(name="users:my_bookings")


def _day_time(b: dict) -> tuple[str, str]:
    return b["start_time"][:10], b["start_time"][11:16]


@router.callback_query(F.data == "my:list")
async def cb_my_list(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user = callback.from_user
    upcoming = await get_client_upcoming(user.id)
    history = await get_client_history(user.id)
    text = (
        "📅 <b>Мои записи</b>\n\n"
        f"Предстоящих записей: <b>{len(upcoming)}</b>\n"
        f"Завершённых посещений: <b>{len(history)}</b>"
    )
    await callback.message.edit_text(text, reply_markup=kb_my_menu(len(upcoming), len(history)))
    await callback.answer()


@router.callback_query(F.data == "my:upcoming")
async def cb_upcoming(callback: CallbackQuery) -> None:
    user = callback.from_user
    bookings = await get_client_upcoming(user.id)
    if not bookings:
        await callback.message.edit_text("📅 Предстоящих записей нет.", reply_markup=kb_my_menu(0, 0))
        await callback.answer()
        return
    lines = ["📅 <b>Ваши предстоящие записи</b>\n"]
    for i, b in enumerate(bookings, 1):
        day, time_ = _day_time(b)
        master = await get_master_by_key(b["master"])
        master_name = master["name"] if master else b["master"]
        lines.append(
            f"{i}. <b>{escape(b['service_name'] or b['service'])}</b>\n"
            f"{format_date_ru(day)} · {time_}\n"
            f"Мастер: {escape(master_name)}\n"
        )
    await callback.message.edit_text("\n".join(lines), reply_markup=kb_upcoming_list(bookings))
    await callback.answer()


@router.callback_query(F.data == "my:history")
async def cb_history(callback: CallbackQuery) -> None:
    user = callback.from_user
    bookings = await get_client_history(user.id)
    if not bookings:
        await callback.message.edit_text("📜 История посещений пуста.", reply_markup=kb_my_menu(0, 0))
        await callback.answer()
        return
    lines = ["📜 <b>История посещений</b>\n"]
    for b in bookings:
        day, _ = _day_time(b)
        lines.append(
            f"✅ {format_date_ru(day)}\n"
            f"{escape(b['service_name'] or b['service'])} · {format_price(b['service_price'] or 0)}"
        )
    await callback.message.edit_text("\n".join(lines), reply_markup=kb_history_list(bookings))
    await callback.answer()


@router.callback_query(F.data == "my:cancelled")
async def cb_cancelled(callback: CallbackQuery) -> None:
    user = callback.from_user
    bookings = await get_client_cancelled(user.id)
    if not bookings:
        await callback.message.edit_text("❌ Отменённых записей нет.", reply_markup=kb_my_menu(0, 0))
        await callback.answer()
        return
    lines = ["❌ <b>Отменённые записи</b>\n"]
    for b in bookings:
        day, time_ = _day_time(b)
        lines.append(f"🔴 {format_date_ru(day)} {time_} · {escape(b['service_name'] or b['service'])}")
    await callback.message.edit_text("\n".join(lines), reply_markup=kb_cancelled_list(bookings))
    await callback.answer()


@router.callback_query(F.data.startswith("my:view:"))
async def cb_view(callback: CallbackQuery) -> None:
    booking_id = int(callback.data.split(":")[2])
    b = await get_booking_by_id(booking_id)
    if not b or b["client_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    master = await get_master_by_key(b["master"])
    master_name = master["name"] if master else b["master"]
    day, time_ = _day_time(b)
    start = b["start_time"][11:16]
    end = b["end_time"][11:16]
    can_manage = b["status"] in ("pending", "confirmed") and b["start_time"] > datetime.now().strftime("%Y-%m-%d %H:%M")
    text = (
        f"📋 <b>Запись №{b['id']}</b>\n\n"
        f"{status_label(b['status'])}\n\n"
        f"✂️ <b>{escape(b['service_name'] or b['service'])}</b>\n"
        f"👤 {escape(master_name)}\n\n"
        f"📅 {format_date_ru(day)}\n"
        f"🕐 {start}–{end}\n\n"
        f"💰 Стоимость: <b>{format_price(b['service_price'] or 0)}</b>"
    )
    await callback.message.edit_text(text, reply_markup=kb_booking_card(booking_id, can_manage))
    await callback.answer()


@router.callback_query(F.data.startswith("my:cancel:"))
async def cb_cancel(callback: CallbackQuery) -> None:
    booking_id = int(callback.data.split(":")[2])
    b = await get_booking_by_id(booking_id)
    if not b or b["client_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    day, time_ = _day_time(b)
    master = await get_master_by_key(b["master"])
    master_name = master["name"] if master else b["master"]
    await callback.message.edit_text(
        f"⚠️ Вы действительно хотите отменить запись?\n\n"
        f"<b>{escape(b['service_name'] or b['service'])}</b>\n"
        f"{format_date_ru(day)} в {time_}\n"
        f"Мастер: {escape(master_name)}",
        reply_markup=kb_cancel_confirm(booking_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("my:cancel_yes:"))
async def cb_cancel_yes(callback: CallbackQuery) -> None:
    booking_id = int(callback.data.split(":")[2])
    user = callback.from_user
    b = await cancel_booking_by_client(booking_id, user.id)
    if not b:
        await callback.answer("Не удалось отменить (уже отменена или время прошло)", show_alert=True)
        return
    await callback.message.edit_text(
        f"✅ Запись №{booking_id} отменена.\n\nЕсли захотите — /start",
        reply_markup=kb_my_menu(0, 0),
    )
    day, time_ = _day_time(b)
    admin_text = (
        "❌ <b>Клиент отменил запись</b>\n\n"
        f"Запись №{booking_id}\n"
        f"Клиент: {escape(b['client_name'])}\n"
        f"Телефон: {escape(b.get('client_phone') or '—')}\n"
        f"Услуга: {escape(b['service_name'] or b['service'])}\n"
        f"Когда: {day} {time_}"
    )
    for admin_id in settings.admins:
        try:
            await callback.bot.send_message(admin_id, admin_text)
        except Exception:
            pass
    await callback.answer("Отменено")


@router.callback_query(F.data.startswith("my:resched:"))
async def cb_resched_start(callback: CallbackQuery, state: FSMContext) -> None:
    booking_id = int(callback.data.split(":")[2])
    b = await get_booking_by_id(booking_id)
    if not b or b["client_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if b["status"] not in ("pending", "confirmed"):
        await callback.answer("Эту запись нельзя перенести", show_alert=True)
        return
    await state.update_data(booking_id=booking_id)
    await state.set_state(ClientReschedule.day)
    await callback.message.edit_text(
        f"🔄 <b>Перенос записи №{booking_id}</b>\n\nВыберите новый день:",
        reply_markup=kb_resched_days(booking_id),
    )
    await callback.answer()


@router.callback_query(ClientReschedule.day, F.data.startswith("my:resched_day:"))
async def cb_resched_day(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    booking_id = int(parts[2])
    new_day = parts[3]
    b = await get_booking_by_id(booking_id)
    if not b or b["client_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    duration = b["service_duration"] or 60
    free = await get_free_slots(b["master"], new_day, duration, exclude_id=booking_id)
    if not free:
        await callback.answer("На этот день нет свободных слотов", show_alert=True)
        return
    await state.update_data(booking_id=booking_id, new_day=new_day)
    await state.set_state(ClientReschedule.slot)
    await callback.message.edit_text(
        f"🔄 <b>Перенос записи №{booking_id}</b>\n\n"
        f"День: <b>{format_date_ru(new_day)}</b>\n\nВыберите время:",
        reply_markup=kb_resched_slots(booking_id, free),
    )
    await callback.answer()


@router.callback_query(ClientReschedule.slot, F.data.startswith("my:resched_slot:"))
async def cb_resched_slot(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    booking_id = int(parts[2])
    new_slot = parts[3]
    data = await state.get_data()
    new_day = data.get("new_day")
    if not new_day:
        await callback.answer("Ошибка: день не выбран", show_alert=True)
        return
    ok = await reschedule_booking_by_client(booking_id, callback.from_user.id, new_day, new_slot)
    if not ok:
        await callback.answer("Слот занят. Выберите другой.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        f"✅ Запись №{booking_id} перенесена на {format_date_ru(new_day)} в {new_slot}.",
        reply_markup=kb_my_menu(0, 0),
    )
    b = await get_booking_by_id(booking_id)
    admin_text = (
        "🔄 <b>Клиент перенёс запись</b>\n\n"
        f"Запись №{booking_id}\n"
        f"Клиент: {escape(b['client_name'])}\n"
        f"Новое время: {new_day} {new_slot}"
    )
    for admin_id in settings.admins:
        try:
            await callback.bot.send_message(admin_id, admin_text)
        except Exception:
            pass
    await callback.answer("Перенесено")


@router.callback_query(F.data == "my:repeat")
async def cb_repeat(callback: CallbackQuery, state: FSMContext) -> None:
    """Повтор последней записи: предзаполняем услугу и мастера, показываем выбор дня."""
    user = callback.from_user
    history = await get_client_history(user.id)
    if not history:
        await callback.answer("У вас ещё нет завершённых записей для повтора.", show_alert=True)
        return

    last = history[0]
    service = await get_service_by_key(last["service"])
    if not service or not service["is_active"]:
        await callback.answer("Услуга из последней записи сейчас недоступна. Выберите заново.", show_alert=True)
        # запускаем обычный сценарий записи
        from handlers.users.booking import cmd_book  # не используем, просто fallback
        await callback.message.edit_text(
            "Услуга из последней записи недоступна. Нажмите /book, чтобы выбрать заново.",
        )
        return

    master = await get_master_by_key(last["master"])
    if not master:
        await callback.answer("Мастер больше не работает.", show_alert=True)
        return
    masters_for_service = await get_masters_for_service(service["id"])
    if not any(m["key"] == master["key"] for m in masters_for_service):
        await callback.answer("Этот мастер больше не выполняет выбранную услугу.", show_alert=True)
        return

    await state.clear()
    await state.set_data({
        "service_id": service["id"],
        "service_key": service["key"],
        "service_name": service["name"],
        "service_price": service["price"],
        "duration": service["duration"],
        "master_key": master["key"],
        "master_name": master["name"],
    })
    await state.set_state(Booking.day)

    await callback.message.edit_text(
        f"🔄 <b>Повтор записи</b>\n\n"
        f"✂️ Услуга: <b>{escape(service['name'])}</b> — {format_price(service['price'])}\n"
        f"👤 Мастер: <b>{escape(master['name'])}</b>\n\n"
        f"Выберите день:",
        reply_markup=get_days_keyboard(),
    )
    await callback.answer("Поехали!")
'''

Path("handlers/users/my_bookings.py").write_text(handlers_code, encoding="utf-8")
print("Updated: handlers/users/my_bookings.py (real repeat)")
print("DONE! Now run: python -c \"import app; print('app OK')\"")
