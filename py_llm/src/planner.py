"""Планировщик: генерация плана дня из заметок.

Работает только над SQLite (notes), без Ollama и векторов.
"""

import os
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from db_schema import init_schema

# Единый источник пути к БД
DB_PATH = os.environ.get("ASSISTANT_DB_PATH", r"C:\Users\Boss\Documents\chat.db")

# Формат даты YYYY-MM-DD
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_date(raw: str) -> date:
    """Парсить строку даты, валидировать формат.

    Raises:
        ValueError: если формат не YYYY-MM-DD или дата невалидна.
    """
    if not _DATE_RE.match(raw):
        raise ValueError(
            f"неверный формат даты '{raw}': нужен YYYY-MM-DD"
        )
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(
            f"невалидная дата '{raw}'"
        )


def generate_plan(date_str: str | None = None) -> dict:
    """Сгенерировать план дня из заметок.

    Args:
        date_str: целевая дата в формате YYYY-MM-DD.
                  Если None — текущая локальная дата машины.

    Returns:
        {"date": str, "plan": [...], "total": int}

    Raises:
        ValueError: если date_str не в формате YYYY-MM-DD.
    """
    if date_str is None:
        target = date.today().isoformat()
    else:
        target = _parse_date(date_str).isoformat()

    # Фильтр: created_at < next_day (строковое сравнение ISO8601).
    # "2026-12-13T10:00:00" < "2026-12-14" — включается.
    # "2026-12-14" < "2026-12-14" — не включается (следующий день).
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

    # Группировка по разнице дат
    today = date.fromisoformat(target)
    groups = {"today": [], "yesterday": [], "earlier": []}

    for row in rows:
        nid, title, category, summary, created_at = row
        try:
            created_date = date.fromisoformat(created_at[:10])
        except (ValueError, TypeError):
            # Невалидная дата в БД — пропускаем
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

    # Сортировка внутри группы: category asc, created_at desc
    for g in groups.values():
        g.sort(key=lambda x: (x["category"], x["_created_at"]), reverse=False)
        # created_at desc — второй ключ, инвертируем
        # Пересортировка: category asc, created_at desc
        g.sort(key=lambda x: x["_created_at"], reverse=True)
        g.sort(key=lambda x: x["category"])

    # Собираем финальный план: сегодня -> вчера -> раньше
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
