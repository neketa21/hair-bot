"""Admin main menu and views."""
from __future__ import annotations
from zoneinfo import ZoneInfo

from datetime import date, datetime, timezone, timedelta, time

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database import (
    format_date_ru,
    format_price,
    get_all_bookings,
    get_all_masters,
    get_bookings_for_day,
    status_label,
)
from keyboards.inline import get_admin_main_menu_keyboard, get_back_to_admin_keyboard
from utils.admin import IsAdmin

router = Router(name="users:admin_menu")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

SOURCE_LABELS = {
    "telegram": "Telegram",
    "admin": "Ручная запись",
    "phone": "По телефону",
    "offline": "При посещении",
    "other": "Другое",
}


async def _main_menu_text() -> str:
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date().isoformat()
    bookings = await get_bookings_for_day(today)
    now_str = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M")
    total = len(bookings)
    completed = sum(1 for b in bookings if b["end_time"] < now_str)
    upcoming = total - completed
    return (
        f"💈 <b>MANSTYLE | Администрирование</b>\n\n"
        f"📅 Сегодня: <b>{format_date_ru(today)}</b>\n\n"
        f"Записей: <b>{total}</b>\n"
        f"Завершено: <b>{completed}</b>\n"
        f"Предстоит: <b>{upcoming}</b>"
    )


def _booking_short_line(b: dict, master_map: dict[str, str]) -> str:
    start = b["start_time"][11:16]
    end = b["end_time"][11:16]
    master_name = master_map.get(b["master"], b["master"])
    service_name = b["service_name"] or b["service"]
    price = f" · {format_price(b['service_price'])}" if b.get("service_price") else ""
    return f"{start}–{end} · {service_name} · {b['client_name']} ({master_name}){price}"


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(await _main_menu_text(), reply_markup=get_admin_main_menu_keyboard())


@router.callback_query(F.data == "adm:main")
async def cb_main(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(await _main_menu_text(), reply_markup=get_admin_main_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "adm:close")
async def cb_close(callback: CallbackQuery) -> None:
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()


@router.callback_query(F.data == "adm:schedule_today")
async def cb_schedule_today(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    today = datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None).date().isoformat()
    bookings = await get_bookings_for_day(today)
    masters = await get_all_masters(active_only=False)
    master_map = {m["key"]: m["name"] for m in masters}

    if not bookings:
        await callback.message.edit_text(
            f"📅 <b>Расписание на {format_date_ru(today)}</b>\n\nЗаписей нет.",
            reply_markup=get_back_to_admin_keyboard(),
        )
        await callback.answer()
        return

    lines = [f"📅 <b>Расписание на {format_date_ru(today)}</b>\n"]
    for b in bookings:
        lines.append("• " + _booking_short_line(b, master_map))
    text = "\n".join(lines)

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    rows = [
        [InlineKeyboardButton(
            text=f"{b['start_time'][11:16]} · {b['client_name']} · {(b['service_name'] or b['service'])[:20]}",
            callback_data=f"adm:bk:view:{b['id']}",
        )]
        for b in bookings
    ]
    rows.append([InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main")])

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:all_bookings:"))
async def cb_all_bookings(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    page = int(callback.data.split(":")[2])
    per_page = 10
    offset = page * per_page
    rows, total = await get_all_bookings(limit=per_page, offset=offset)
    pages = max(1, (total + per_page - 1) // per_page)

    if not rows:
        await callback.message.edit_text(
            f"👥 <b>Все записи</b>\n\nВсего: {total}. Записей нет.",
            reply_markup=get_back_to_admin_keyboard(),
        )
        await callback.answer()
        return

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    lines = [f"👥 <b>Все записи</b> (всего: {total})", f"Стр. {page + 1}/{pages}\n"]
    buttons: list[list[InlineKeyboardButton]] = []
    for b in rows:
        status_mark = {"pending": "🟡", "confirmed": "🟢", "completed": "✅", "cancelled": "🔴", "no_show": "⚫"}.get(b["status"], "⚪")
        date_str = b["start_time"][:10]
        time_str = b["start_time"][11:16]
        service_name = (b["service_name"] or b["service"])[:20]
        lines.append(f"{status_mark} #{b['id']} · {date_str} {time_str} · {service_name} · {b['client_name']}")
        buttons.append([InlineKeyboardButton(
            text=f"#{b['id']} · {date_str} {time_str} · {b['client_name']}",
            callback_data=f"adm:bk:view:{b['id']}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀ Назад", callback_data=f"adm:all_bookings:{page - 1}"))
    if page + 1 < pages:
        nav.append(InlineKeyboardButton(text="Вперёд ▶", callback_data=f"adm:all_bookings:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main")])

    await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:bk:view:"))
async def cb_view_booking(callback: CallbackQuery, state: FSMContext) -> None:
    from database import get_booking_by_id, get_master_by_key
    from keyboards.inline import get_booking_detail_keyboard

    await state.clear()
    booking_id = int(callback.data.split(":")[3])
    b = await get_booking_by_id(booking_id)
    if not b:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    master = await get_master_by_key(b["master"])
    master_name = master["name"] if master else b["master"]
    source_label = SOURCE_LABELS.get(b.get("source", "telegram"), b.get("source", "—"))
    start = b["start_time"][11:16]
    end = b["end_time"][11:16]
    day = b["start_time"][:10]

    lines = [
        f"📋 <b>Запись #{b['id']}</b>",
        f"Статус: {status_label(b['status'])}\n",
        f"👤 Клиент: <b>{b['client_name']}</b>",
    ]
    if b.get("client_phone"):
        lines.append(f"📱 Телефон: {b['client_phone']}")
    if b.get("client_id"):
        lines.append(f"🆔 Telegram ID: {b['client_id']}")
    lines.append("")
    lines.append(f"✂️ Услуга: <b>{b['service_name'] or b['service']}</b>")
    lines.append(f"💈 Мастер: <b>{master_name}</b>")
    lines.append(f"📅 {format_date_ru(day)}")
    lines.append(f"🕐 {start}–{end}")
    if b.get("service_price"):
        lines.append(f"💰 Стоимость: <b>{format_price(b['service_price'])}</b>")
    if b.get("service_duration"):
        lines.append(f"⏱ Длительность: {b['service_duration']} мин")
    lines.append("")
    lines.append(f"📌 Источник: {source_label}")
    if b.get("comment"):
        lines.append(f"📝 Комментарий: {b['comment']}")

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=get_booking_detail_keyboard(booking_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:bk:cancel:"))
async def cb_cancel_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    from database import get_booking_by_id
    from keyboards.inline import get_booking_cancel_confirm_keyboard

    booking_id = int(callback.data.split(":")[3])
    b = await get_booking_by_id(booking_id)
    if not b:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if b["status"] not in ("pending", "confirmed"):
        await callback.answer("Запись уже отменена", show_alert=True)
        return
    await callback.message.edit_text(
        f"❓ Отменить запись #{b['id']} ({b['client_name']}, {b['start_time'][:16]})?",
        reply_markup=get_booking_cancel_confirm_keyboard(booking_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:bk:cancel_yes:"))
async def cb_cancel_yes(callback: CallbackQuery, state: FSMContext) -> None:
    from database import cancel_booking, format_date_ru

    booking_id = int(callback.data.split(":")[3])
    b = await cancel_booking(booking_id)
    if not b:
        await callback.answer("Не удалось отменить (уже отменена?)", show_alert=True)
        return

    await callback.message.edit_text(
        f"✅ Запись #{booking_id} отменена.",
        reply_markup=get_back_to_admin_keyboard(),
    )

    if b.get("client_id"):
        try:
            await callback.bot.send_message(
                b["client_id"],
                f"❌ Ваша запись отменена.\n\n"
                f"Услуга: {b['service_name'] or b['service']}\n"
                f"Мастер: {b['master']}\n"
                f"Когда: {format_date_ru(b['start_time'][:10])} в {b['start_time'][11:16]}\n\n"
                f"Если это ошибка — свяжитесь с нами.",
            )
        except Exception:
            pass

    await callback.answer("Отменено")
