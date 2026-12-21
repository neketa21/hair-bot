from pathlib import Path

files = {}

# ---------- database/db.py ----------
files["database/db.py"] = r'''"""SQLite storage for bookings + free-slot calculation."""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta, timezone

import aiosqlite

WORKDAY_START_HOUR = 10
WORKDAY_END_HOUR = 20
SLOT_STEP_MINUTES = 30

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "barber.db"))

MONTHS_RU = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


def format_date_ru(iso_day: str) -> str:
    d = date.fromisoformat(iso_day)
    return f"{d.day} {MONTHS_RU[d.month - 1]}"


SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS bookings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id     INTEGER,
    client_name   TEXT    NOT NULL,
    client_phone  TEXT,
    master        TEXT    NOT NULL,
    service       TEXT    NOT NULL,
    service_id    INTEGER,
    service_name  TEXT,
    service_price INTEGER,
    service_duration INTEGER,
    start_time    TEXT    NOT NULL,
    end_time      TEXT    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'active',
    source        TEXT    NOT NULL DEFAULT 'telegram',
    comment       TEXT,
    created_by    INTEGER,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_bookings_master_day
    ON bookings (master, start_time, status);
"""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='bookings'") as cur:
            has_table = await cur.fetchone() is not None
        if not has_table:
            await db.executescript(SCHEMA_V2)
            await db.commit()
            return

        async with db.execute("PRAGMA table_info(bookings)") as cur:
            cols = {row[1] for row in await cur.fetchall()}
        if "source" not in cols:
            await db.executescript("""
                CREATE TABLE bookings_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER,
                    client_name TEXT NOT NULL,
                    client_phone TEXT,
                    master TEXT NOT NULL,
                    service TEXT NOT NULL,
                    service_id INTEGER,
                    service_name TEXT,
                    service_price INTEGER,
                    service_duration INTEGER,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    source TEXT NOT NULL DEFAULT 'telegram',
                    comment TEXT,
                    created_by INTEGER,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                INSERT INTO bookings_v2
                (id, client_id, client_name, client_phone, master, service,
                 service_id, service_name, service_price, service_duration,
                 start_time, end_time, status, created_at)
                SELECT id, client_id, client_name, client_phone, master, service,
                       service_id, service_name, service_price, service_duration,
                       start_time, end_time, status, created_at
                FROM bookings;
                DROP TABLE bookings;
                ALTER TABLE bookings_v2 RENAME TO bookings;
                CREATE INDEX IF NOT EXISTS idx_bookings_master_day
                    ON bookings (master, start_time, status);
            """)
        await db.commit()


def _to_dt(day: str, hhmm: str) -> datetime:
    h, m = hhmm.split(":")
    return datetime.combine(date.fromisoformat(day), time(int(h), int(m)))


def _to_db(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def _all_slot_starts(day: str, duration_min: int) -> list[datetime]:
    day_start = datetime.combine(date.fromisoformat(day), time(WORKDAY_START_HOUR, 0))
    day_end = datetime.combine(date.fromisoformat(day), time(WORKDAY_END_HOUR, 0))
    duration = timedelta(minutes=duration_min)
    slots: list[datetime] = []
    cursor = day_start
    while cursor + duration <= day_end:
        slots.append(cursor)
        cursor += timedelta(minutes=SLOT_STEP_MINUTES)
    return slots


async def get_free_slots(master: str, day: str, duration_min: int, exclude_id: int | None = None) -> list[str]:
    duration = timedelta(minutes=duration_min)
    now = datetime.now()
    async with aiosqlite.connect(DB_PATH) as db:
        query = "SELECT start_time, end_time FROM bookings WHERE master = ? AND status = 'active' AND start_time LIKE ?"
        params: list = [master, f"{day}%"]
        if exclude_id is not None:
            query += " AND id != ?"
            params.append(exclude_id)
        async with db.execute(query, params) as cursor:
            busy = [
                (datetime.strptime(row[0], "%Y-%m-%d %H:%M"),
                 datetime.strptime(row[1], "%Y-%m-%d %H:%M"))
                for row in await cursor.fetchall()
            ]
    free: list[str] = []
    for start in _all_slot_starts(day, duration_min):
        end = start + duration
        if start < now:
            continue
        if any(start < b_end and end > b_start for b_start, b_end in busy):
            continue
        free.append(start.strftime("%H:%M"))
    return free


async def create_booking(
    *,
    client_id: int | None,
    client_name: str,
    client_phone: str | None,
    master: str,
    service: str,
    service_id: int,
    service_name: str,
    service_price: int,
    service_duration: int,
    day: str,
    start_hhmm: str,
    source: str = "telegram",
    comment: str | None = None,
    created_by: int | None = None,
) -> int | None:
    start_dt = _to_dt(day, start_hhmm)
    end_dt = start_dt + timedelta(minutes=service_duration)
    start_s = _to_db(start_dt)
    end_s = _to_db(end_dt)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute(
                "SELECT 1 FROM bookings "
                "WHERE master = ? AND status = 'active' "
                "  AND start_time < ? AND end_time > ?",
                (master, end_s, start_s),
            ) as cursor:
                if await cursor.fetchone() is not None:
                    await db.rollback()
                    return None

            cur = await db.execute(
                "INSERT INTO bookings "
                "(client_id, client_name, client_phone, master, service, "
                " service_id, service_name, service_price, service_duration, "
                " start_time, end_time, source, comment, created_by) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (client_id, client_name, client_phone, master, service,
                 service_id, service_name, service_price, service_duration,
                 start_s, end_s, source, comment, created_by),
            )
            new_id = cur.lastrowid
            await db.commit()
            return new_id
        except Exception:
            await db.rollback()
            raise


async def get_booking_by_id(booking_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_bookings_for_day(day: str, master: str | None = None) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM bookings WHERE start_time LIKE ? AND status = 'active'"
        params: list = [f"{day}%"]
        if master:
            query += " AND master = ?"
            params.append(master)
        query += " ORDER BY start_time"
        async with db.execute(query, params) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def get_all_bookings(limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT COUNT(*) FROM bookings") as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT * FROM bookings ORDER BY start_time DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ) as cur:
            rows = [dict(row) for row in await cur.fetchall()]
        return rows, total


async def cancel_booking(booking_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            booking = dict(row)
        if booking["status"] != "active":
            return None
        await db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        await db.commit()
        return booking


async def reschedule_booking(booking_id: int, new_day: str, new_start_hhmm: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)) as cur:
            row = await cur.fetchone()
            if not row or row["status"] != "active":
                return False
            booking = dict(row)

        duration = booking["service_duration"] or 60
        start_dt = _to_dt(new_day, new_start_hhmm)
        end_dt = start_dt + timedelta(minutes=duration)
        start_s = _to_db(start_dt)
        end_s = _to_db(end_dt)

        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute(
                "SELECT 1 FROM bookings "
                "WHERE master = ? AND status = 'active' AND id != ? "
                "  AND start_time < ? AND end_time > ?",
                (booking["master"], booking_id, end_s, start_s),
            ) as cur:
                if await cur.fetchone() is not None:
                    await db.rollback()
                    return False
            await db.execute(
                "UPDATE bookings SET start_time = ?, end_time = ? WHERE id = ?",
                (start_s, end_s, booking_id),
            )
            await db.commit()
            return True
        except Exception:
            await db.rollback()
            raise


async def update_booking_field(booking_id: int, field: str, value: object) -> None:
    allowed = {"client_name", "client_phone", "comment"}
    if field not in allowed:
        raise ValueError(f"Field {field} is not allowed")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE bookings SET {field} = ? WHERE id = ?", (value, booking_id))
        await db.commit()
'''

# ---------- database/__init__.py ----------
files["database/__init__.py"] = r'''from .db import (
    DB_PATH,
    cancel_booking,
    create_booking,
    format_date_ru,
    get_all_bookings,
    get_booking_by_id,
    get_bookings_for_day,
    get_free_slots,
    init_db,
    reschedule_booking,
    update_booking_field,
)
from .services import (
    format_price,
    get_active_services,
    get_all_masters,
    get_all_services,
    get_master_by_key,
    get_masters_for_service,
    get_service_by_id,
    get_service_by_key,
    get_service_masters_keys,
    init_services_db,
    set_service_masters,
    toggle_service,
    update_service,
)

__all__ = [
    "DB_PATH",
    "cancel_booking",
    "create_booking",
    "format_date_ru",
    "get_all_bookings",
    "get_booking_by_id",
    "get_bookings_for_day",
    "get_free_slots",
    "init_db",
    "reschedule_booking",
    "update_booking_field",
    "format_price",
    "get_active_services",
    "get_all_masters",
    "get_all_services",
    "get_master_by_key",
    "get_masters_for_service",
    "get_service_by_id",
    "get_service_by_key",
    "get_service_masters_keys",
    "init_services_db",
    "set_service_masters",
    "toggle_service",
    "update_service",
]
'''

# ---------- utils/admin.py ----------
files["utils/admin.py"] = r'''from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message

from data.config import settings


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return event.from_user is not None and event.from_user.id in settings.admins
'''

# ---------- states/admin_booking.py ----------
files["states/admin_booking.py"] = r'''from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class AdminBooking(StatesGroup):
    service = State()
    master = State()
    day = State()
    slot = State()
    name = State()
    phone = State()
    comment = State()
    confirm = State()


class AdminReschedule(StatesGroup):
    day = State()
    slot = State()


class AdminEditField(StatesGroup):
    waiting = State()
'''

# ---------- keyboards/inline/admin_booking.py ----------
files["keyboards/inline/admin_booking.py"] = r'''from __future__ import annotations

from datetime import date, timedelta

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.services import format_price


def get_admin_booking_services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{s['name']} — {format_price(s['price'])}",
            callback_data=f"adm_bk:service:{s['key']}",
        )]
        for s in services
    ]
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="adm_bk:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_masters_keyboard(masters: list[dict]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=m["name"], callback_data=f"adm_bk:master:{m['key']}")] for m in masters]
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="adm_bk:back_service")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_days_keyboard() -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = date.today()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        label = f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"adm_bk:day:{d.isoformat()}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="adm_bk:back_master")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_slots_keyboard(free_slots: list[str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for slot in free_slots:
        row.append(InlineKeyboardButton(text=slot, callback_data=f"adm_bk:slot:{slot}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="adm_bk:back_day")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_booking_skip_keyboard(back_cb: str, skip_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Пропустить", callback_data=skip_cb),
        InlineKeyboardButton(text="⬅ Назад", callback_data=back_cb),
    ]])


def get_admin_booking_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Создать запись", callback_data="adm_bk:confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_bk:cancel")],
    ])


def get_admin_booking_cancel_only_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="adm_bk:cancel"),
    ]])


def get_booking_detail_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Перенести", callback_data=f"adm:bk:resched:{booking_id}"),
         InlineKeyboardButton(text="❌ Отменить", callback_data=f"adm:bk:cancel:{booking_id}")],
        [InlineKeyboardButton(text="✏️ Имя", callback_data=f"adm:bk:edit:name:{booking_id}"),
         InlineKeyboardButton(text="✏️ Телефон", callback_data=f"adm:bk:edit:phone:{booking_id}"),
         InlineKeyboardButton(text="✏️ Комментарий", callback_data=f"adm:bk:edit:comment:{booking_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="adm:main")],
    ])


def get_booking_cancel_confirm_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Да, отменить", callback_data=f"adm:bk:cancel_yes:{booking_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm:bk:view:{booking_id}")],
    ])


def get_admin_main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Расписание сегодня", callback_data="adm:schedule_today")],
        [InlineKeyboardButton(text="➕ Создать запись", callback_data="adm:create_booking")],
        [InlineKeyboardButton(text="👥 Все записи", callback_data="adm:all_bookings:0")],
        [InlineKeyboardButton(text="✂️ Управление услугами", callback_data="adm:services")],
        [InlineKeyboardButton(text="✖ Закрыть", callback_data="adm:close")],
    ])


def get_back_to_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main"),
    ]])


def get_resched_days_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    today = date.today()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(7):
        d = today + timedelta(days=offset)
        label = f"{weekdays[d.weekday()]} {d.strftime('%d.%m')}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"adm_rsch:day:{booking_id}:{d.isoformat()}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm:bk:view:{booking_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_resched_slots_keyboard(booking_id: int, free_slots: list[str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for slot in free_slots:
        row.append(InlineKeyboardButton(text=slot, callback_data=f"adm_rsch:slot:{booking_id}:{slot}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"adm:bk:resched:{booking_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
'''

# ---------- keyboards/inline/admin_services.py (fix back button) ----------
files["keyboards/inline/admin_services.py"] = r'''"""Inline keyboards for admin service management."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database.services import format_price


def get_admin_services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for s in services:
        status = "🟢" if s["is_active"] else "🔴"
        rows.append([InlineKeyboardButton(
            text=f"{status} {s['name']} — {format_price(s['price'])} · {s['duration']} мин",
            callback_data=f"adm:svc:{s['id']}",
        )])
    rows.append([InlineKeyboardButton(text="⬅ В меню", callback_data="adm:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_service_card_keyboard(service: dict) -> InlineKeyboardMarkup:
    sid = service["id"]
    hide_text = "🔴 Скрыть услугу" if service["is_active"] else "🟢 Показать услугу"
    rows = [
        [InlineKeyboardButton(text="✏️ Название", callback_data=f"adm:edit:{sid}:name"),
         InlineKeyboardButton(text="💰 Стоимость", callback_data=f"adm:edit:{sid}:price")],
        [InlineKeyboardButton(text="⏱ Длительность", callback_data=f"adm:edit:{sid}:duration"),
         InlineKeyboardButton(text="📝 Описание", callback_data=f"adm:edit:{sid}:description")],
        [InlineKeyboardButton(text="👤 Назначить мастеров", callback_data=f"adm:masters:{sid}")],
        [InlineKeyboardButton(text=hide_text, callback_data=f"adm:toggle:{sid}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="adm:list")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_masters_keyboard(service_id: int, masters: list[dict], selected: set[str]) -> InlineKeyboardMarkup:
    rows = []
    for m in masters:
        mark = "✅" if m["key"] in selected else "⬜"
        rows.append([InlineKeyboardButton(
            text=f"{mark} {m['name']}",
            callback_data=f"adm:mtoggle:{service_id}:{m['key']}",
        )])
    rows.append([InlineKeyboardButton(text="Готово", callback_data=f"adm:svc:{service_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_cancel_keyboard(service_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅ Отмена", callback_data=f"adm:svc:{service_id}"),
    ]])
'''

# ---------- keyboards/inline/__init__.py ----------
files["keyboards/inline/__init__.py"] = r'''"""Inline keyboards — public API."""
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
from .start_kb import get_start_keyboard

__all__ = [
    "get_admin_booking_cancel_only_keyboard",
    "get_admin_booking_confirm_keyboard",
    "get_admin_booking_days_keyboard",
    "get_admin_booking_masters_keyboard",
    "get_admin_booking_services_keyboard",
    "get_admin_booking_skip_keyboard",
    "get_admin_booking_slots_keyboard",
    "get_admin_main_menu_keyboard",
    "get_back_to_admin_keyboard",
    "get_booking_cancel_confirm_keyboard",
    "get_booking_detail_keyboard",
    "get_resched_days_keyboard",
    "get_resched_slots_keyboard",
    "get_admin_cancel_keyboard",
    "get_admin_masters_keyboard",
    "get_admin_service_card_keyboard",
    "get_admin_services_keyboard",
    "get_cancel_keyboard",
    "get_confirm_keyboard",
    "get_days_keyboard",
    "get_masters_keyboard",
    "get_services_keyboard",
    "get_slots_keyboard",
    "get_start_keyboard",
]
'''

# ---------- handlers/users/admin_menu.py ----------
files["handlers/users/admin_menu.py"] = r'''"""Admin main menu and views."""
from __future__ import annotations

from datetime import date, datetime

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
    today = date.today().isoformat()
    bookings = await get_bookings_for_day(today)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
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
    today = date.today().isoformat()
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
        status_mark = {"active": "🟢", "cancelled": "🔴"}.get(b["status"], "⚪")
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
    status_label = {"active": "🟢 Активна", "cancelled": "🔴 Отменена"}.get(b["status"], b["status"])
    source_label = SOURCE_LABELS.get(b.get("source", "telegram"), b.get("source", "—"))
    start = b["start_time"][11:16]
    end = b["end_time"][11:16]
    day = b["start_time"][:10]

    lines = [
        f"📋 <b>Запись #{b['id']}</b>",
        f"Статус: {status_label}\n",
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
    if b["status"] != "active":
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
'''

# ---------- handlers/users/admin_booking.py ----------
files["handlers/users/admin_booking.py"] = r'''"""Manual booking by admin + booking detail actions (reschedule, edit)."""
from __future__ import annotations

from datetime import date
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
'''

# ---------- handlers/users/admin_services.py (remove /admin cmd, use adm:services callback) ----------
files["handlers/users/admin_services.py"] = r'''"""Admin panel for services and prices."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database import (
    format_price,
    get_all_masters,
    get_all_services,
    get_masters_for_service,
    get_service_by_id,
    get_service_masters_keys,
    set_service_masters,
    toggle_service,
    update_service,
)
from keyboards.inline import (
    get_admin_cancel_keyboard,
    get_admin_masters_keyboard,
    get_admin_service_card_keyboard,
    get_admin_services_keyboard,
)
from states.admin_services import AdminServiceEdit
from utils.admin import IsAdmin

router = Router(name="users:admin_services")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


def _card_text(service: dict, masters: list[dict]) -> str:
    status = "Активна" if service["is_active"] else "Скрыта"
    masters_str = ", ".join(escape(m["name"]) for m in masters) or "—"
    return (
        f"✂️ <b>{escape(service['name'])}</b>\n\n"
        f"💰 Стоимость: <b>{format_price(service['price'])}</b>\n"
        f"⏱ Длительность: <b>{service['duration']} мин</b>\n"
        f"📝 Описание: {escape(service['description'] or '—')}\n"
        f"📌 Статус: <b>{status}</b>\n"
        f"👤 Мастера: {masters_str}"
    )


@router.callback_query(F.data == "adm:services")
async def cb_services_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await get_all_services()
    if not services:
        await callback.message.edit_text("Услуг пока нет.")
        await callback.answer()
        return
    await callback.message.edit_text(
        "⚙️ <b>Управление услугами</b>\n\nВыберите услугу:",
        reply_markup=get_admin_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(F.data == "adm:list")
async def cb_list(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await get_all_services()
    await callback.message.edit_text(
        "⚙️ <b>Управление услугами</b>\n\nВыберите услугу:",
        reply_markup=get_admin_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:svc:"))
async def cb_svc(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    service_id = int(callback.data.split(":")[2])
    service = await get_service_by_id(service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    masters = await get_masters_for_service(service_id)
    await callback.message.edit_text(
        _card_text(service, masters),
        reply_markup=get_admin_service_card_keyboard(service),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:edit:"))
async def cb_edit(callback: CallbackQuery, state: FSMContext) -> None:
    _, _, sid, field = callback.data.split(":")
    service_id = int(sid)
    service = await get_service_by_id(service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    await state.set_state(AdminServiceEdit.waiting_value)
    await state.update_data(service_id=service_id, field=field)
    prompts = {
        "name": "Введите новое название услуги:",
        "price": "Введите новую стоимость в рублях (целое число):",
        "duration": "Введите новую длительность в минутах (целое число):",
        "description": "Введите новое описание услуги:",
    }
    await callback.message.edit_text(
        prompts.get(field, "Введите новое значение:"),
        reply_markup=get_admin_cancel_keyboard(service_id),
    )
    await callback.answer()


@router.message(AdminServiceEdit.waiting_value, F.text)
async def msg_value(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    service_id = data["service_id"]
    field = data["field"]
    raw = (message.text or "").strip()

    if field == "price":
        try:
            value = int(raw)
        except ValueError:
            await message.answer("Цена должна быть целым числом. Попробуйте ещё раз:")
            return
        if value < 0:
            await message.answer("Цена не может быть отрицательной:")
            return
    elif field == "duration":
        try:
            value = int(raw)
        except ValueError:
            await message.answer("Длительность должна быть целым числом:")
            return
        if value <= 0:
            await message.answer("Длительность должна быть больше нуля:")
            return
    elif field == "name":
        if not raw or len(raw) > 100:
            await message.answer("Название должно быть от 1 до 100 символов:")
            return
        value = raw
    elif field == "description":
        if len(raw) > 300:
            await message.answer("Описание не должно превышать 300 символов:")
            return
        value = raw
    else:
        value = raw

    await update_service(service_id, field, value)
    await state.clear()
    service = await get_service_by_id(service_id)
    masters = await get_masters_for_service(service_id)
    await message.answer(
        "✅ Сохранено.\n\n" + _card_text(service, masters),
        reply_markup=get_admin_service_card_keyboard(service),
    )


@router.callback_query(F.data.startswith("adm:toggle:"))
async def cb_toggle(callback: CallbackQuery) -> None:
    service_id = int(callback.data.split(":")[2])
    await toggle_service(service_id)
    service = await get_service_by_id(service_id)
    masters = await get_masters_for_service(service_id)
    await callback.message.edit_text(
        _card_text(service, masters),
        reply_markup=get_admin_service_card_keyboard(service),
    )
    await callback.answer("Статус изменён")


@router.callback_query(F.data.startswith("adm:masters:"))
async def cb_masters(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    service_id = int(callback.data.split(":")[2])
    service = await get_service_by_id(service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    masters = await get_all_masters()
    selected = set(await get_service_masters_keys(service_id))
    await callback.message.edit_text(
        f"👤 <b>Мастера для услуги «{escape(service['name'])}»</b>\n\nНажмите, чтобы включить или отключить мастера:",
        reply_markup=get_admin_masters_keyboard(service_id, masters, selected),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:mtoggle:"))
async def cb_mtoggle(callback: CallbackQuery) -> None:
    _, _, sid, mkey = callback.data.split(":")
    service_id = int(sid)
    selected = set(await get_service_masters_keys(service_id))
    if mkey in selected:
        if len(selected) == 1:
            await callback.answer("Должен быть хотя бы один мастер", show_alert=True)
            return
        selected.remove(mkey)
    else:
        selected.add(mkey)
    await set_service_masters(service_id, list(selected))
    masters = await get_all_masters()
    await callback.message.edit_reply_markup(
        reply_markup=get_admin_masters_keyboard(service_id, masters, selected)
    )
    await callback.answer("Обновлено")
'''

# ---------- handlers/__init__.py ----------
files["handlers/__init__.py"] = r'''"""Collects all routers into a single root router."""
from __future__ import annotations

from aiogram import Router

from . import channels, errors, groups
from .users import (
    admin_booking,
    admin_menu,
    admin_services,
    booking,
    callbacks,
    echo,
    help,
    start,
)


def setup_routers() -> Router:
    router = Router(name="main")
    router.include_routers(
        start.router,
        help.router,
        callbacks.router,
        admin_menu.router,
        admin_services.router,
        admin_booking.router,
        booking.router,
        groups.router,
        channels.router,
        errors.router,
        echo.router,
    )
    return router
'''

# ---------- app.py ----------
files["app.py"] = r'''"""Bot entry point."""
from __future__ import annotations

import asyncio
import logging
import sys

from aiogram.types import BotCommandScopeAllPrivateChats

from database import init_db, init_services_db
from handlers import setup_routers
from loader import bot, dp
from middlewares.logging import LoggingMiddleware
from utils.notify_admins import on_shutdown, on_startup
from utils.set_botcommands import commands


async def main() -> None:
    dp.message.middleware(LoggingMiddleware())
    dp.include_router(setup_routers())
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    await init_db()
    await init_services_db()

    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands(commands, scope=BotCommandScopeAllPrivateChats())

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(main())
'''

# ---------- update handlers/users/booking.py: create_booking now returns int|None ----------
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
    booking_id = await create_booking(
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
        source="telegram",
    )
    if not booking_id:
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
    p = Path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    print("Updated:", name)

print("DONE! Now run: python app.py")
