"""РџР»Р°РЅРёСЂРѕРІС‰РёРє: РіРµРЅРµСЂР°С†РёСЏ РїР»Р°РЅР° РґРЅСЏ РёР· Р·Р°РјРµС‚РѕРє.

Р Р°Р±РѕС‚Р°РµС‚ С‚РѕР»СЊРєРѕ РЅР°Рґ SQLite (notes), Р±РµР· Ollama Рё РІРµРєС‚РѕСЂРѕРІ.
"""

import os
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta

# py_llm/src РЅР° РїСѓС‚Рё РёРјРїРѕСЂС‚Р°
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from db_schema import init_schema

# Единый источник пути к БД
DB_PATH = os.environ.get("ASSISTANT_DB_PATH", r"C:\Users\Boss\Documents\chat.db")

# Р¤РѕСЂРјР°С‚ РґР°С‚С‹ YYYY-MM-DD
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_date(raw: str) -> date:
    """РџР°СЂСЃРёС‚СЊ СЃС‚СЂРѕРєСѓ РґР°С‚С‹, РІР°Р»РёРґРёСЂРѕРІР°С‚СЊ С„РѕСЂРјР°С‚.

    Raises:
        ValueError: РµСЃР»Рё С„РѕСЂРјР°С‚ РЅРµ YYYY-MM-DD РёР»Рё РґР°С‚Р° РЅРµРІР°Р»РёРґРЅР°.
    """
    if not _DATE_RE.match(raw):
        raise ValueError(
            f"РЅРµРІРµСЂРЅС‹Р№ С„РѕСЂРјР°С‚ РґР°С‚С‹ '{raw}': РЅСѓР¶РµРЅ YYYY-MM-DD"
        )
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(
            f"РЅРµРІР°Р»РёРґРЅР°СЏ РґР°С‚Р° '{raw}'"
        )


def generate_plan(date_str: str = None) -> dict:
    """РЎРіРµРЅРµСЂРёСЂРѕРІР°С‚СЊ РїР»Р°РЅ РґРЅСЏ РёР· Р·Р°РјРµС‚РѕРє.

    Args:
        date_str: С†РµР»РµРІР°СЏ РґР°С‚Р° РІ С„РѕСЂРјР°С‚Рµ YYYY-MM-DD.
                  Р•СЃР»Рё None вЂ” С‚РµРєСѓС‰Р°СЏ Р»РѕРєР°Р»СЊРЅР°СЏ РґР°С‚Р° РјР°С€РёРЅС‹.

    Returns:
        {"date": str, "plan": [...], "total": int}

    Raises:
        ValueError: РµСЃР»Рё date_str РЅРµ РІ С„РѕСЂРјР°С‚Рµ YYYY-MM-DD.
    """
    if date_str is None:
        target = date.today().isoformat()
    else:
        target = _parse_date(date_str).isoformat()

    # Р¤РёР»СЊС‚СЂ: created_at < next_day (СЃС‚СЂРѕРєРѕРІРѕРµ СЃСЂР°РІРЅРµРЅРёРµ ISO8601).
    # "2026-12-13T10:00:00" < "2026-12-14" вЂ” РІРєР»СЋС‡Р°РµС‚СЃСЏ.
    # "2026-12-14" < "2026-12-14" вЂ” РЅРµ РІРєР»СЋС‡Р°РµС‚СЃСЏ (СЃР»РµРґСѓСЋС‰РёР№ РґРµРЅСЊ).
    next_day = (date.fromisoformat(target) + timedelta(days=1)).strftime("%Y-%m-%d")

    init_schema(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute(
            "SELECT id, title, category, summary, created_at "
            "FROM notes "
            "WHERE created_at < ? "
            "ORDER BY id",
            (next_day,),
        ).fetchall()
    finally:
        con.close()

    if not rows:
        return {"date": target, "plan": [], "total": 0}

    # Р“СЂСѓРїРїРёСЂРѕРІРєР° РїРѕ СЂР°Р·РЅРёС†Рµ РґР°С‚
    today = date.fromisoformat(target)
    groups = {"today": [], "yesterday": [], "earlier": []}

    for row in rows:
        nid, title, category, summary, created_at = row
        try:
            created_date = date.fromisoformat(created_at[:10])
        except (ValueError, TypeError):
            # РќРµРІР°Р»РёРґРЅР°СЏ РґР°С‚Р° РІ Р‘Р” вЂ” РїСЂРѕРїСѓСЃРєР°РµРј
            continue

        diff = (today - created_date).days
        if diff == 0:
            reason = "\u0441\u043e\u0437\u0434\u0430\u043d\u0430 \u0441\u0435\u0433\u043e\u0434\u043d\u044f"
            group = "today"
        elif diff == 1:
            reason = "\u0432\u0447\u0435\u0440\u0430"
            group = "yesterday"
        else:
            reason = "\u0440\u0430\u043d\u044c\u0448\u0435"
            group = "earlier"

        groups[group].append({
            "id": nid,
            "title": title or "",
            "category": category or "",
            "summary": summary or "",
            "reason": reason,
            "_created_at": created_at,
        })

    # РЎРѕСЂС‚РёСЂРѕРІРєР° РІРЅСѓС‚СЂРё РіСЂСѓРїРїС‹: category asc, created_at desc
    for g in groups.values():
        g.sort(key=lambda x: (x["category"], x["_created_at"]), reverse=False)
        # created_at desc вЂ” РІС‚РѕСЂРѕР№ РєР»СЋС‡, РёРЅРІРµСЂС‚РёСЂСѓРµРј
        # РџРµСЂРµСЃРѕСЂС‚РёСЂРѕРІРєР°: category asc, created_at desc
        g.sort(key=lambda x: x["_created_at"], reverse=True)
        g.sort(key=lambda x: x["category"])

    # РЎРѕР±РёСЂР°РµРј С„РёРЅР°Р»СЊРЅС‹Р№ РїР»Р°РЅ: СЃРµРіРѕРґРЅСЏ -> РІС‡РµСЂР° -> СЂР°РЅСЊС€Рµ
    plan = []
    for g in ("today", "yesterday", "earlier"):
        for item in groups[g]:
            plan.append({
                "id": item["id"],
                "title": item["title"],
                "category": item["category"],
                "summary": item["summary"],
                "reason": item["reason"],
            })

    return {"date": target, "plan": plan, "total": len(plan)}

