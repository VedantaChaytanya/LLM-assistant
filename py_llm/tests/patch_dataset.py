"""Patch датасета: id=5 и id=11 переклассифицированы как заметки."""
import json
from pathlib import Path

path = Path(__file__).parent / "test_dialogs.json"
data = json.loads(path.read_text(encoding="utf-8-sig"))

changed = []
for d in data["dialogs"]:
    if d["id"] in (5, 11):
        d.setdefault("expect", {})["should_extract"] = True
        changed.append(d["id"])

path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"обновлено диалогов: {changed}")
