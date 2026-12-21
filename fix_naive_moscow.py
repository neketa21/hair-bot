from datetime import datetime, date, time, timedelta, timezone
from pathlib import Path

FILES = [
    "database/db.py",
    "database/reminders.py",
    "database/schedule.py",
    "utils/reminders.py",
    "handlers/users/admin_menu.py",
    "handlers/users/my_bookings.py",
    "keyboards/inline/booking.py",
    "keyboards/inline/my_bookings.py",
    "keyboards/inline/admin_booking.py",
    "keyboards/inline/admin_schedule.py",
]

for path_str in FILES:
    p = Path(path_str)
    if not p.exists():
        print(f"SKIP: {path_str}")
        continue
    text = p.read_text(encoding="utf-8")
    orig = text

    # Заменяем "осведомлённое" время на наивное московское
    text = text.replace(
        'datetime.now(timezone(timedelta(hours=3)))',
        'datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)'
    )
    # Если где-то осталось просто datetime.now() без аргументов — тоже делаем московским наивным
    text = text.replace(
        'datetime.now()',
        'datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)'
    )

    if text != orig:
        p.write_text(text, encoding="utf-8")
        print(f"PATCHED: {path_str}")

print("DONE! Now run: python -c \"import app; print('app OK')\"")