"""Inline keyboards — public API."""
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
