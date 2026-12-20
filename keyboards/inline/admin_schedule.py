from __future__ import annotations
from datetime import date, timedelta
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def kb_schedule_masters(masters: list[dict]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"👤 {m['name']}", callback_data=f"adm_sch:m:{m['key']}")] for m in masters]
    rows.append([InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_schedule_card(master_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Изменить недельный график", callback_data=f"adm_sch:week:{master_key}")],
        [InlineKeyboardButton(text="🗓 Изменить конкретную дату", callback_data=f"adm_sch:date:{master_key}")],
        [InlineKeyboardButton(text="☕ Настроить перерывы", callback_data=f"adm_sch:breaks:{master_key}")],
        [InlineKeyboardButton(text="🔒 Заблокировать время", callback_data=f"adm_sch:block:{master_key}")],
        [InlineKeyboardButton(text="🏖 Отпуск / больничный", callback_data=f"adm_sch:vacation:{master_key}")],
        [InlineKeyboardButton(text="⏱ Интервал / горизонт", callback_data=f"adm_sch:settings:{master_key}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="adm_sch:list")],
    ])


def kb_week_days(master_key: str, week: list[dict]) -> InlineKeyboardMarkup:
    names = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    rows = []
    for d in week:
        wd = d["weekday"]
        if d["is_off"]:
            label = f"{names[wd]} — выходной"
        else:
            label = f"{names[wd]} — {d['start_time']}–{d['end_time']}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"adm_sch:wd:{master_key}:{wd}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_week_day_edit(master_key: str, wd: int, day: dict) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🕐 Изменить начало", callback_data=f"adm_sch:wd_start:{master_key}:{wd}"),
         InlineKeyboardButton(text="🕐 Изменить окончание", callback_data=f"adm_sch:wd_end:{master_key}:{wd}")],
        [InlineKeyboardButton(text="☕ Добавить перерыв", callback_data=f"adm_sch:wd_break:{master_key}:{wd}")],
    ]
    if day["is_off"]:
        rows.append([InlineKeyboardButton(text="🟢 Сделать рабочим", callback_data=f"adm_sch:wd_on:{master_key}:{wd}")])
    else:
        rows.append([InlineKeyboardButton(text="🔴 Сделать выходным", callback_data=f"adm_sch:wd_off:{master_key}:{wd}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:week:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_date_pick(master_key: str, prefix: str) -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = date.today()
    rows = []
    for offset in range(14):
        d = today + timedelta(days=offset)
        rows.append([InlineKeyboardButton(
            text=f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}",
            callback_data=f"{prefix}:{master_key}:{d.isoformat()}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_date_override_actions(master_key: str, day: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🕐 Задать рабочие часы", callback_data=f"adm_sch:date_set:{master_key}:{day}")],
        [InlineKeyboardButton(text="🔴 Сделать выходным", callback_data=f"adm_sch:date_off:{master_key}:{day}")],
        [InlineKeyboardButton(text="♻️ Сбросить (по недельному)", callback_data=f"adm_sch:date_reset:{master_key}:{day}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:date:{master_key}")],
    ])


def kb_cancel_to(callback: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data=callback)]])


def kb_breaks_list(master_key: str, breaks: list[dict]) -> InlineKeyboardMarkup:
    names = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    rows = []
    for b in breaks:
        if b["weekday"] is not None:
            scope = names[b["weekday"]]
        elif b["date"]:
            scope = b["date"]
        else:
            scope = "ежедневно"
        rows.append([InlineKeyboardButton(
            text=f"🗑 {scope} {b['start_time']}–{b['end_time']}",
            callback_data=f"adm_sch:br_del:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="➕ Добавить перерыв", callback_data=f"adm_sch:br_add:{master_key}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_blocks_list(master_key: str, day: str, blocks: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for b in blocks:
        rows.append([InlineKeyboardButton(
            text=f"🗑 {b['start_time']}–{b['end_time']} ({b.get('reason') or '—'})",
            callback_data=f"adm_sch:bl_del:{b['id']}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:block:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_vacations_list(master_key: str, vacations: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for v in vacations:
        kind = "🏖" if v["type"] == "vacation" else "🤒"
        rows.append([InlineKeyboardButton(
            text=f"🗑 {kind} {v['date_from']} — {v['date_to']}",
            callback_data=f"adm_sch:vac_del:{v['id']}",
        )])
    rows.append([InlineKeyboardButton(text="➕ Добавить", callback_data=f"adm_sch:vac_add:{master_key}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_settings_menu(master_key: str, settings: dict) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⏱ Шаг слотов: {settings['slot_step']} мин", callback_data=f"adm_sch:set_step:{master_key}")],
        [InlineKeyboardButton(text=f"📆 Горизонт: {settings['horizon_days']} дн.", callback_data=f"adm_sch:set_horizon:{master_key}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm_sch:m:{master_key}")],
    ])


def kb_block_confirm(master_key: str, day: str, conflicts_count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Всё равно заблокировать ({conflicts_count})", callback_data="adm_sch:bl_force")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"adm_sch:block_pick:{master_key}:{day}")],
    ])


def kb_date_off_confirm(master_key: str, day: str, conflicts_count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Всё равно сделать выходным ({conflicts_count})", callback_data="adm_sch:date_off_force")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"adm_sch:date_pick:{master_key}:{day}")],
    ])


def kb_date_set_confirm(master_key: str, day: str, conflicts_count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Всё равно изменить ({conflicts_count})", callback_data="adm_sch:date_set_force")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"adm_sch:date_pick:{master_key}:{day}")],
    ])


def kb_break_confirm(master_key: str, day: str, conflicts_count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Всё равно добавить ({conflicts_count})", callback_data="adm_sch:br_force")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"adm_sch:m:{master_key}")],
    ])
