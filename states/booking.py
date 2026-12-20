"""FSM states for the barbershop booking flow."""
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
