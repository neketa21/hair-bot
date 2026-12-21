from pathlib import Path

REQUIRED = ["datetime", "date", "time", "timedelta", "timezone"]

def fix_file(p: Path):
    text = p.read_text(encoding="utf-8")
    if "datetime" not in text:
        return False

    lines = text.splitlines()
    found_idx = None
    for i, line in enumerate(lines):
        if line.startswith("from datetime import"):
            found_idx = i
            break

    if found_idx is not None:
        line = lines[found_idx].strip()
        # Разбираем текущие импорты
        # формат: from datetime import a, b, c
        prefix = "from datetime import"
        items_part = line[len(prefix):].strip()
        items = [x.strip() for x in items_part.replace("(", "").replace(")", "").split(",") if x.strip()]
        changed = False
        for req in REQUIRED:
            if req not in items:
                items.append(req)
                changed = True
        if changed:
            lines[found_idx] = "from datetime import " + ", ".join(items)
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"FIXED IMPORT: {p}")
            return True
    else:
        # Нет импорта datetime вообще — вставляем после __future__ или в начало
        if "from __future__ import annotations" in text:
            text = text.replace(
                "from __future__ import annotations\n",
                "from __future__ import annotations\nfrom datetime import datetime, date, time, timedelta, timezone\n",
                1
            )
        else:
            text = "from datetime import datetime, date, time, timedelta, timezone\n" + text
        p.write_text(text, encoding="utf-8")
        print(f"ADDED IMPORT: {p}")
        return True

    return False

changed_files = []
for p in Path(".").rglob("*.py"):
    if "venv" in p.parts or "__pycache__" in p.parts:
        continue
    if fix_file(p):
        changed_files.append(str(p))

print(f"DONE! Fixed {len(changed_files)} files.")
print("Now run: python -c \"from keyboards.inline.booking import get_days_keyboard; get_days_keyboard(); print('KEYBOARD OK')\"")