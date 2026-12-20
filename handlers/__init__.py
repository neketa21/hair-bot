"""Collects all routers into a single root router."""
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
