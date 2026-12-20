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
from .admin_schedule import (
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
from .main_menu import get_main_menu
from .my_bookings import (
    kb_back_to_main,
    kb_booking_card,
    kb_cancel_confirm,
    kb_cancelled_list,
    kb_history_list,
    kb_my_menu,
    kb_resched_days,
    kb_resched_slots,
    kb_upcoming_list,
)
from .start_kb import get_start_keyboard

__all__ = [
    "get_admin_booking_cancel_only_keyboard", "get_admin_booking_confirm_keyboard",
    "get_admin_booking_days_keyboard", "get_admin_booking_masters_keyboard",
    "get_admin_booking_services_keyboard", "get_admin_booking_skip_keyboard",
    "get_admin_booking_slots_keyboard", "get_admin_main_menu_keyboard",
    "get_back_to_admin_keyboard", "get_booking_cancel_confirm_keyboard",
    "get_booking_detail_keyboard", "get_resched_days_keyboard", "get_resched_slots_keyboard",
    "kb_block_confirm", "kb_blocks_list", "kb_break_confirm", "kb_breaks_list",
    "kb_cancel_to", "kb_date_off_confirm", "kb_date_override_actions", "kb_date_pick",
    "kb_date_set_confirm", "kb_schedule_card", "kb_schedule_masters", "kb_settings_menu",
    "kb_vacations_list", "kb_week_day_edit", "kb_week_days",
    "get_admin_cancel_keyboard", "get_admin_masters_keyboard",
    "get_admin_service_card_keyboard", "get_admin_services_keyboard",
    "get_cancel_keyboard", "get_confirm_keyboard", "get_days_keyboard",
    "get_masters_keyboard", "get_services_keyboard", "get_slots_keyboard",
    "get_main_menu",
    "kb_back_to_main", "kb_booking_card", "kb_cancel_confirm", "kb_cancelled_list",
    "kb_history_list", "kb_my_menu", "kb_resched_days", "kb_resched_slots",
    "kb_upcoming_list",
    "get_start_keyboard",
]
