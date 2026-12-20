"""Inline keyboards — public API."""
from __future__ import annotations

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
