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

    # 1. Заменяем ZoneInfo на фиксированный UTC+3
    if 'ZoneInfo("Europe/Moscow")' in text:
        text = text.replace('ZoneInfo("Europe/Moscow")', 'timezone(timedelta(hours=3))')
        print(f"PATCHED: {path_str} (ZoneInfo -> timezone)")

    # 2. Убедимся, что импортированы timezone и timedelta
    lines = text.splitlines()
    import_line_idx = None
    for i, line in enumerate(lines):
        if line.startswith("from datetime import"):
            import_line_idx = i
            break
    if import_line_idx is not None:
        line = lines[import_line_idx]
        # Добавляем недостающие имена
        for name in ["datetime", "timezone", "timedelta"]:
            if name not in line:
                if line.rstrip().endswith(")"):
                    line = line.replace(")", f", {name})")
                else:
                    line = line + f", {name}"
        lines[import_line_idx] = line
        text = "\n".join(lines) + "\n"
        print(f"PATCHED: {path_str} (added imports)")
    else:
        # Если нет строки from datetime import — добавим в начало
        text = "from datetime import datetime, timezone, timedelta\n" + text
        print(f"PATCHED: {path_str} (added datetime import header)")

    if text != orig:
        p.write_text(text, encoding="utf-8")

print("DONE! Now run: python -c \"import app; print('app OK')\"")