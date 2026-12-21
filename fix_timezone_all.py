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

def patch(path_str: str):
    p = Path(path_str)
    if not p.exists():
        print(f"SKIP: {path_str} not found")
        return
    text = p.read_text(encoding="utf-8")
    orig = text

    # 1. Добавляем импорт ZoneInfo
    if "from zoneinfo import ZoneInfo" not in text:
        if "from __future__ import annotations\n" in text:
            text = text.replace(
                "from __future__ import annotations\n",
                "from __future__ import annotations\nfrom zoneinfo import ZoneInfo\n",
                1,
            )
        else:
            text = "from zoneinfo import ZoneInfo\n" + text

    # 2. Заменяем datetime.now() на московское время
    if "datetime.now()" in text:
        text = text.replace(
            "datetime.now()",
            'datetime.now(ZoneInfo("Europe/Moscow"))',
        )

    # 3. Если используется date.today(), заменяем и гарантируем импорт datetime
    if "date.today()" in text:
        text = text.replace(
            "date.today()",
            'datetime.now(ZoneInfo("Europe/Moscow")).date()',
        )
        # Убедимся, что datetime импортирован
        if "from datetime import" in text:
            # простой случай: from datetime import date, timedelta -> добавить datetime
            lines = text.splitlines()
            for i, line in enumerate(lines):
                if line.startswith("from datetime import"):
                    if "datetime" not in line:
                        line = line.rstrip()
                        if not line.endswith(")"):
                            line = line + ", datetime"
                        lines[i] = line
            text = "\n".join(lines) + "\n"
        else:
            text = "from datetime import datetime\n" + text

    if text != orig:
        p.write_text(text, encoding="utf-8")
        print(f"PATCHED: {path_str}")
    else:
        print(f"NO CHANGES: {path_str}")


for f in FILES:
    patch(f)

# 4. Добавляем tzdata в requirements.txt
req = Path("requirements.txt")
if req.exists():
    rtext = req.read_text(encoding="utf-8")
    if "tzdata" not in rtext:
        if not rtext.endswith("\n"):
            rtext += "\n"
        rtext += "tzdata\n"
        req.write_text(rtext, encoding="utf-8")
        print("PATCHED: requirements.txt (added tzdata)")
    else:
        print("requirements.txt already has tzdata")

print("DONE! Now run: python -c \"import app; print('app OK')\"")