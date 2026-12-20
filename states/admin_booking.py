from __future__ import annotations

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
