from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class AdminServiceEdit(StatesGroup):
    waiting_value = State()
