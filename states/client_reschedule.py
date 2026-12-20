from __future__ import annotations
from aiogram.fsm.state import State, StatesGroup


class ClientReschedule(StatesGroup):
    day = State()
    slot = State()
