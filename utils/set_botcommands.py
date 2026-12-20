"""Bot command menu entries."""
from __future__ import annotations

from aiogram.types import BotCommand

commands = [
    BotCommand(command="start", description="Главное меню"),
    BotCommand(command="help", description="Помощь"),
    BotCommand(command="book", description="Записаться"),
    BotCommand(command="privacy", description="Политика ПД"),
    BotCommand(command="delete_me", description="Удалить мои данные"),
    BotCommand(command="stats", description="Статистика (админ)"),
]
