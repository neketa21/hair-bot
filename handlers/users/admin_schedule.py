"""Интерфейс управления расписанием мастера."""
from __future__ import annotations

from datetime import date
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from database import (
    add_block,
    add_break,
    add_vacation,
    delete_block,
    delete_break,
    delete_date_override,
    delete_vacation,
    format_date_ru,
    get_all_breaks,
    get_all_blocks,
    get_all_masters,
    get_blocks,
    get_bookings_for_day,
    get_bookings_in_interval,
    get_break_by_id,
    get_block_by_id,
    get_breaks,
    get_date_override,
    get_day_schedule,
    get_master_by_key,
    get_master_settings,
    get_vacation_by_id,
    get_vacations,
    get_week_schedule,
    set_date_override,
    set_day_schedule,
    set_master_setting,
)
from keyboards.inline import (
    kb_block_confirm,
    kb_blocks_list,
    kb_break_confirm,
    kb_breaks_list,
    kb_cancel_to,
    kb_date_off_confirm,
    kb_date_override_actions,
    kb_date_pick,
    kb_date_set_confirm,
    kb_schedule_card,
    kb_schedule_masters,
    kb_settings_menu,
    kb_vacations_list,
    kb_week_day_edit,
    kb_week_days,
)
from utils.admin import IsAdmin

router = Router(name="users:admin_schedule")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

WEEKDAY_NAMES = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
WEEKDAY_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


class SchState(StatesGroup):
    wait_value = State()


def _parse_hhmm(s: str) -> str | None:
    try:
        h, m = s.split(":")
        h, m = int(h), int(m)
        if 0 <= h < 24 and 0 <= m < 60:
            return f"{h:02d}:{m:02d}"
    except Exception:
        return None
    return None


async def _master_card_text(mk: str) -> str:
    master = await get_master_by_key(mk)
    week = await get_week_schedule(mk)
    settings = await get_master_settings(mk)
    lines = [f"👤 <b>{escape(master['name'] if master else mk)}</b> | Управление графиком\n"]
    for d in week:
        wd = d["weekday"]
        if d["is_off"]:
            lines.append(f"{WEEKDAY_SHORT[wd]} — выходной")
        else:
            lines.append(f"{WEEKDAY_SHORT[wd]} — {d['start_time']}–{d['end_time']}")
    lines.append("")
    lines.append(f"⏱ Шаг: {settings['slot_step']} мин · 📆 Горизонт: {settings['horizon_days']} дн.")
    return "\n".join(lines)


@router.callback_query(F.data == "adm:schedule")
async def cb_schedule_list(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    masters = await get_all_masters(active_only=False)
    await cb.message.edit_text(
        "🗓 <b>Управление расписанием</b>\n\nВыберите мастера:",
        reply_markup=kb_schedule_masters(masters),
    )
    await cb.answer()


@router.callback_query(F.data == "adm_sch:list")
async def cb_list(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    masters = await get_all_masters(active_only=False)
    await cb.message.edit_text(
        "🗓 <b>Управление расписанием</b>\n\nВыберите мастера:",
        reply_markup=kb_schedule_masters(masters),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:m:"))
async def cb_master_card(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    mk = cb.data.split(":")[2]
    await cb.message.edit_text(await _master_card_text(mk), reply_markup=kb_schedule_card(mk))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:week:"))
async def cb_week(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    week = await get_week_schedule(mk)
    await cb.message.edit_text(
        "📅 <b>Недельный график</b>\n\nВыберите день:",
        reply_markup=kb_week_days(mk, week),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd:"))
async def cb_wd(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    wd = int(wd_s)
    day = await get_day_schedule(mk, wd)
    if not day:
        await cb.answer("Нет данных", show_alert=True)
        return
    text = f"📅 <b>{WEEKDAY_NAMES[wd]}</b>\n\n" + ("Выходной" if day["is_off"] else f"{day['start_time']}–{day['end_time']}")
    await cb.message.edit_text(text, reply_markup=kb_week_day_edit(mk, wd, day))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd_off:"))
async def cb_wd_off(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await set_day_schedule(mk, int(wd_s), None, None, True)
    await cb.answer("Выходной установлен")
    await cb_wd(cb, state)


@router.callback_query(F.data.startswith("adm_sch:wd_on:"))
async def cb_wd_on(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await set_day_schedule(mk, int(wd_s), "10:00", "20:00", False)
    await cb.answer("Рабочий день восстановлен")
    await cb_wd(cb, state)


@router.callback_query(F.data.startswith("adm_sch:wd_start:"))
async def cb_wd_start(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="wd_start", mk=mk, wd=int(wd_s))
    await cb.message.edit_text(
        "Введите время начала в формате HH:MM (например, 10:00):",
        reply_markup=kb_cancel_to(f"adm_sch:wd:{mk}:{wd_s}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:wd_end:"))
async def cb_wd_end(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, wd_s = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="wd_end", mk=mk, wd=int(wd_s))
    await cb.message.edit_text(
        "Введите время окончания в формате HH:MM (например, 20:00):",
        reply_markup=kb_cancel_to(f"adm_sch:wd:{mk}:{wd_s}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date:"))
async def cb_date_menu(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await cb.message.edit_text(
        "🗓 <b>Изменение на конкретную дату</b>\n\nВыберите день:",
        reply_markup=kb_date_pick(mk, "adm_sch:date_pick"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date_pick:"))
async def cb_date_pick_day(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    override = await get_date_override(mk, day)
    if override:
        if override["is_off"]:
            text = f"🗓 <b>{format_date_ru(day)}</b>\n\nВыходной"
        else:
            text = f"🗓 <b>{format_date_ru(day)}</b>\n\nРабочие часы: {override['start_time']}–{override['end_time']}"
    else:
        text = f"🗓 <b>{format_date_ru(day)}</b>\n\nИспользуется недельный график"
    await cb.message.edit_text(text, reply_markup=kb_date_override_actions(mk, day))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date_set:"))
async def cb_date_set_start(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="date_set", mk=mk, day=day)
    await cb.message.edit_text(
        f"🗓 {format_date_ru(day)}\n\nВведите рабочие часы в формате HH:MM-HH:MM (например, 12:00-18:00):",
        reply_markup=kb_cancel_to(f"adm_sch:date_pick:{mk}:{day}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:date_off:"))
async def cb_date_off(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    conflicts = await get_bookings_for_day(day, mk)
    if conflicts:
        text = f"⚠️ На {format_date_ru(day)} есть активные записи ({len(conflicts)}).\n\n"
        for b in conflicts[:10]:
            text += f"• {b['start_time'][11:16]}–{b['end_time'][11:16]} — {b['client_name']}\n"
        if len(conflicts) > 10:
            text += f"… и ещё {len(conflicts) - 10}\n"
        text += "\nЗаписи не будут удалены автоматически. Сделать выходным?"
        await state.update_data(kind="date_off_confirm", mk=mk, day=day)
        await cb.message.edit_text(text, reply_markup=kb_date_off_confirm(mk, day, len(conflicts)))
        await cb.answer()
        return
    await set_date_override(mk, day, None, None, True)
    await cb.answer("Выходной установлен")
    await cb_date_pick_day(cb, state)


@router.callback_query(F.data == "adm_sch:date_off_force")
async def cb_date_off_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk, day = data.get("mk"), data.get("day")
    if mk and day:
        await set_date_override(mk, day, None, None, True)
    await state.clear()
    await cb.answer("Выходной установлен")
    if mk and day:
        await cb.message.edit_text(
            f"🗓 <b>{format_date_ru(day)}</b>\n\nВыходной",
            reply_markup=kb_date_override_actions(mk, day),
        )


@router.callback_query(F.data.startswith("adm_sch:date_reset:"))
async def cb_date_reset(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    await delete_date_override(mk, day)
    await cb.answer("Сброшено")
    await cb_date_pick_day(cb, state)


@router.callback_query(F.data.startswith("adm_sch:breaks:"))
async def cb_breaks(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    breaks = await get_all_breaks(mk)
    await cb.message.edit_text(
        "☕ <b>Перерывы мастера</b>\n\nНажмите 🗑 чтобы удалить:",
        reply_markup=kb_breaks_list(mk, breaks),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:br_del:"))
async def cb_br_del(cb: CallbackQuery, state: FSMContext) -> None:
    bid = int(cb.data.split(":")[2])
    br = await get_break_by_id(bid)
    mk = br["master_key"] if br else None
    await delete_break(bid)
    await cb.answer("Удалено")
    if mk:
        breaks = await get_all_breaks(mk)
        await cb.message.edit_text(
            "☕ <b>Перерывы мастера</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_breaks_list(mk, breaks),
        )
    else:
        await cb.message.edit_text("☕ Перерыв удалён.", reply_markup=kb_cancel_to("adm_sch:list"))


@router.callback_query(F.data.startswith("adm_sch:br_add:"))
async def cb_br_add_start(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="br_add", mk=mk)
    await cb.message.edit_text(
        "Введите перерыв в формате: <code>день HH:MM-HH:MM</code>\n\n"
        "Примеры:\n"
        "• <code>ежедневно 14:00-14:30</code> — обед на все дни\n"
        "• <code>пн 14:00-14:30</code> — перерыв по понедельникам\n"
        "• <code>25.12.2026 15:00-16:00</code> — разовый перерыв на дату",
        reply_markup=kb_cancel_to(f"adm_sch:m:{mk}"),
    )
    await cb.answer()


@router.callback_query(F.data == "adm_sch:br_force")
async def cb_br_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk, day, start, end = data.get("mk"), data.get("day"), data.get("start"), data.get("end")
    if mk and day and start and end:
        await add_break(mk, start, end, "", day=day)
    await state.clear()
    await cb.answer("Перерыв добавлен")
    if mk:
        breaks = await get_all_breaks(mk)
        await cb.message.edit_text(
            "☕ <b>Перерывы мастера</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_breaks_list(mk, breaks),
        )


@router.callback_query(F.data.startswith("adm_sch:block:"))
async def cb_block_menu(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await cb.message.edit_text(
        "🔒 <b>Блокировка времени</b>\n\nВыберите дату:",
        reply_markup=kb_date_pick(mk, "adm_sch:block_pick"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:block_pick:"))
async def cb_block_pick_day(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, mk, day = cb.data.split(":")
    blocks = await get_blocks(mk, day)
    lines = [f"🔒 <b>Блокировки на {format_date_ru(day)}</b>"]
    if blocks:
        for b in blocks:
            lines.append(f"• {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})")
    else:
        lines.append("Блокировок нет.")
    lines.append("\nЧтобы добавить — введите время в формате <code>HH:MM-HH:MM причина</code>")
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="bl_add", mk=mk, day=day)
    await cb.message.edit_text("\n".join(lines), reply_markup=kb_blocks_list(mk, day, blocks))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:bl_del:"))
async def cb_bl_del(cb: CallbackQuery, state: FSMContext) -> None:
    bid = int(cb.data.split(":")[2])
    bl = await get_block_by_id(bid)
    mk = bl["master_key"] if bl else None
    day = bl["date"] if bl else None
    await delete_block(bid)
    await cb.answer("Удалено")
    if mk and day:
        blocks = await get_blocks(mk, day)
        lines = [f"🔒 <b>Блокировки на {format_date_ru(day)}</b>"]
        if blocks:
            for b in blocks:
                lines.append(f"• {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})")
        else:
            lines.append("Блокировок нет.")
        lines.append("\nЧтобы добавить — введите время в формате <code>HH:MM-HH:MM причина</code>")
        await state.set_state(SchState.wait_value)
        await state.update_data(kind="bl_add", mk=mk, day=day)
        await cb.message.edit_text("\n".join(lines), reply_markup=kb_blocks_list(mk, day, blocks))
    else:
        await cb.message.edit_text("🔒 Блокировка удалена.", reply_markup=kb_cancel_to("adm_sch:list"))


@router.callback_query(F.data == "adm_sch:bl_force")
async def cb_bl_force(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    mk, day, start, end, reason = data.get("mk"), data.get("day"), data.get("start"), data.get("end"), data.get("reason", "")
    if mk and day and start and end:
        await add_block(mk, day, start, end, reason)
    await state.clear()
    await cb.answer("Заблокировано")
    if mk and day:
        blocks = await get_blocks(mk, day)
        lines = [f"🔒 <b>Блокировки на {format_date_ru(day)}</b>"]
        if blocks:
            for b in blocks:
                lines.append(f"• {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})")
        else:
            lines.append("Блокировок нет.")
        lines.append("\nЧтобы добавить — введите время в формате <code>HH:MM-HH:MM причина</code>")
        await state.set_state(SchState.wait_value)
        await state.update_data(kind="bl_add", mk=mk, day=day)
        await cb.message.edit_text("\n".join(lines), reply_markup=kb_blocks_list(mk, day, blocks))


@router.callback_query(F.data.startswith("adm_sch:vacation:"))
async def cb_vac_menu(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    vac = await get_vacations(mk)
    await cb.message.edit_text(
        "🏖 <b>Отпуска и больничные</b>\n\nНажмите 🗑 чтобы удалить:",
        reply_markup=kb_vacations_list(mk, vac),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:vac_del:"))
async def cb_vac_del(cb: CallbackQuery, state: FSMContext) -> None:
    vid = int(cb.data.split(":")[2])
    v = await get_vacation_by_id(vid)
    mk = v["master_key"] if v else None
    await delete_vacation(vid)
    await cb.answer("Удалено")
    if mk:
        vac = await get_vacations(mk)
        await cb.message.edit_text(
            "🏖 <b>Отпуска и больничные</b>\n\nНажмите 🗑 чтобы удалить:",
            reply_markup=kb_vacations_list(mk, vac),
        )
    else:
        await cb.message.edit_text("🏖 Удалено.", reply_markup=kb_cancel_to("adm_sch:list"))


@router.callback_query(F.data.startswith("adm_sch:vac_add:"))
async def cb_vac_add(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="vac_add", mk=mk)
    await cb.message.edit_text(
        "Введите отпуск в формате: <code>ДД.ММ.ГГГГ-ДД.ММ.ГГГГ [отпуск|больничный]</code>\n\n"
        "Пример: <code>25.12.2026-30.12.2026 отпуск</code>",
        reply_markup=kb_cancel_to(f"adm_sch:m:{mk}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:settings:"))
async def cb_settings(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    s = await get_master_settings(mk)
    await cb.message.edit_text(
        "⏱ <b>Настройки записи</b>\n\n"
        f"Шаг слотов: <b>{s['slot_step']} мин</b>\n"
        f"Горизонт: <b>{s['horizon_days']} дн.</b>",
        reply_markup=kb_settings_menu(mk, s),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:set_step:"))
async def cb_set_step(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="set_step", mk=mk)
    await cb.message.edit_text(
        "Введите шаг слотов в минутах (например, 30):",
        reply_markup=kb_cancel_to(f"adm_sch:settings:{mk}"),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("adm_sch:set_horizon:"))
async def cb_set_horizon(cb: CallbackQuery, state: FSMContext) -> None:
    mk = cb.data.split(":")[2]
    await state.set_state(SchState.wait_value)
    await state.update_data(kind="set_horizon", mk=mk)
    await cb.message.edit_text(
        "Введите горизонт записи в днях (например, 30):",
        reply_markup=kb_cancel_to(f"adm_sch:settings:{mk}"),
    )
    await cb.answer()


@router.message(SchState.wait_value, F.text)
async def msg_wait(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    kind = data.get("kind")
    mk = data.get("mk")
    text = (message.text or "").strip().lower()

    if kind == "wd_start":
        t = _parse_hhmm(text)
        if not t:
            await message.answer("Неверный формат. Введите HH:MM:")
            return
        wd = data["wd"]
        day = await get_day_schedule(mk, wd)
        await set_day_schedule(mk, wd, t, day["end_time"], False)
        await state.clear()
        await message.answer(f"✅ Начало {WEEKDAY_NAMES[wd]}: {t}")
        return

    if kind == "wd_end":
        t = _parse_hhmm(text)
        if not t:
            await message.answer("Неверный формат. Введите HH:MM:")
            return
        wd = data["wd"]
        day = await get_day_schedule(mk, wd)
        await set_day_schedule(mk, wd, day["start_time"], t, False)
        await state.clear()
        await message.answer(f"✅ Окончание {WEEKDAY_NAMES[wd]}: {t}")
        return

    if kind == "date_set":
        parts = text.replace(" ", "").split("-")
        if len(parts) != 2:
            await message.answer("Формат: HH:MM-HH:MM")
            return
        a, b = _parse_hhmm(parts[0]), _parse_hhmm(parts[1])
        if not a or not b:
            await message.answer("Неверное время. HH:MM-HH:MM")
            return
        day = data["day"]
        conflicts = await get_bookings_for_day(day, mk)
        if conflicts:
            await state.update_data(kind="date_set_confirm", start=a, end=b)
            text_w = f"⚠️ На {format_date_ru(day)} есть активные записи ({len(conflicts)}).\n\n"
            for bk in conflicts[:10]:
                text_w += f"• {bk['start_time'][11:16]}–{bk['end_time'][11:16]} — {bk['client_name']}\n"
            if len(conflicts) > 10:
                text_w += f"… и ещё {len(conflicts) - 10}\n"
            text_w += f"\nНовые часы: {a}–{b}. Записи не будут удалены. Применить?"
            await message.answer(text_w, reply_markup=kb_date_set_confirm(mk, day, len(conflicts)))
            return
        await set_date_override(mk, day, a, b, False)
        await state.clear()
        await message.answer(f"✅ На {format_date_ru(day)}: {a}–{b}")
        return

    if kind == "br_add":
        try:
            scope_str, time_str = text.rsplit(" ", 1)
        except ValueError:
            await message.answer("Формат: <день> HH:MM-HH:MM")
            return
        tp = time_str.replace(" ", "").split("-")
        if len(tp) != 2:
            await message.answer("Время: HH:MM-HH:MM")
            return
        a, b = _parse_hhmm(tp[0]), _parse_hhmm(tp[1])
        if not a or not b:
            await message.answer("Неверное время")
            return

        wd_map = {"пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6}
        if scope_str in wd_map:
            await add_break(mk, a, b, "", weekday=wd_map[scope_str])
            await state.clear()
            await message.answer(f"✅ Перерыв {scope_str} {a}–{b}")
            return
        if scope_str == "ежедневно":
            await add_break(mk, a, b, "")
            await state.clear()
            await message.answer(f"✅ Перерыв ежедневно {a}–{b}")
            return
        try:
            dd, mm, yyyy = scope_str.split(".")
            iso = f"{yyyy}-{mm}-{dd}"
            date.fromisoformat(iso)
        except Exception:
            await message.answer("Неверная дата. Формат: 25.12.2026")
            return
        conflicts = await get_bookings_in_interval(mk, iso, a, b)
        if conflicts:
            await state.update_data(kind="br_confirm", day=iso, start=a, end=b)
            text_w = f"⚠️ На {format_date_ru(iso)} в интервал {a}–{b} попадают записи ({len(conflicts)}):\n\n"
            for bk in conflicts[:10]:
                text_w += f"• {bk['start_time'][11:16]}–{bk['end_time'][11:16]} — {bk['client_name']}\n"
            if len(conflicts) > 10:
                text_w += f"… и ещё {len(conflicts) - 10}\n"
            text_w += "\nЗаписи не будут удалены. Всё равно добавить перерыв?"
            await message.answer(text_w, reply_markup=kb_break_confirm(mk, iso, len(conflicts)))
            return
        await add_break(mk, a, b, "", day=iso)
        await state.clear()
        await message.answer(f"✅ Разовый перерыв {iso} {a}–{b}")
        return

    if kind == "vac_add":
        try:
            range_str, *rest = text.split(" ", 1)
            d1, d2 = range_str.split("-")
            dd, mm, yyyy = d1.split(".")
            from_iso = f"{yyyy}-{mm}-{dd}"
            dd, mm, yyyy = d2.split(".")
            to_iso = f"{yyyy}-{mm}-{dd}"
            date.fromisoformat(from_iso)
            date.fromisoformat(to_iso)
        except Exception:
            await message.answer("Формат: ДД.ММ.ГГГГ-ДД.ММ.ГГГГ [отпуск|больничный]")
            return
        kind_type = "vacation"
        if rest and rest[0].startswith("больнич"):
            kind_type = "sick"
        await add_vacation(mk, from_iso, to_iso, kind_type)
        await state.clear()
        await message.answer(f"✅ Добавлено: {from_iso} — {to_iso}")
        return

    if kind == "set_step":
        try:
            v = int(text)
            if 5 <= v <= 120:
                await set_master_setting(mk, "slot_step", v)
                await state.clear()
                await message.answer(f"✅ Шаг слотов: {v} мин")
                return
        except ValueError:
            pass
        await message.answer("Введите число от 5 до 120:")
        return

    if kind == "set_horizon":
        try:
            v = int(text)
            if 1 <= v <= 180:
                await set_master_setting(mk, "horizon_days", v)
                await state.clear()
                await message.answer(f"✅ Горизонт: {v} дн.")
                return
        except ValueError:
            pass
        await message.answer("Введите число от 1 до 180:")
        return

    if kind == "bl_add":
        # формат: HH:MM-HH:MM причина (причина может отсутствовать)
        parts = text.split(" ", 1)
        time_part = parts[0]
        reason = parts[1] if len(parts) > 1 else ""
        tp = time_part.split("-")
        if len(tp) != 2:
            await message.answer("Формат: HH:MM-HH:MM причина")
            return
        a, b = _parse_hhmm(tp[0]), _parse_hhmm(tp[1])
        if not a or not b:
            await message.answer("Неверное время. HH:MM-HH:MM")
            return
        day = data["day"]
        conflicts = await get_bookings_in_interval(mk, day, a, b)
        if conflicts:
            await state.update_data(kind="bl_confirm", start=a, end=b, reason=reason)
            text_w = f"⚠️ На {format_date_ru(day)} в интервал {a}–{b} попадают записи ({len(conflicts)}):\n\n"
            for bk in conflicts[:10]:
                text_w += f"• {bk['start_time'][11:16]}–{bk['end_time'][11:16]} — {bk['client_name']}\n"
            if len(conflicts) > 10:
                text_w += f"… и ещё {len(conflicts) - 10}\n"
            text_w += "\nПеред блокировкой их нужно перенести или отменить."
            await message.answer(text_w, reply_markup=kb_block_confirm(mk, day, len(conflicts)))
            return
        await add_block(mk, day, a, b, reason)
        await state.clear()
        await message.answer(f"✅ Заблокировано {format_date_ru(day)} {a}–{b} ({reason or '—'})")
        return

    if kind == "date_set_confirm":
        await state.clear()
        await message.answer("Отменено.")
        return

    if kind == "br_confirm":
        await state.clear()
        await message.answer("Отменено.")
        return

    if kind == "bl_confirm":
        await state.clear()
        await message.answer("Отменено.")
        return

    await state.clear()
    await message.answer("Неизвестное действие.")
