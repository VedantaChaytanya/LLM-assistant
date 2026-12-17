"""Guard_Indra: проверка ответов LLM перед отправкой.

Расширяет примитивы fence.py (Message, verdict-паттерн) для валидации
ответов ассистента. Все guards возвращают единый контракт:
    (passed: bool, reason: str)
"""

import os
import re
import sqlite3
import sys
from dataclasses import dataclass

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from db_schema import init_schema

# Импортируем DB_PATH из planner.py — единый источник пути к БД
from planner import DB_PATH

# --- Утилиты ---


@dataclass
class GuardResult:
    """Единый контракт всех guards: (passed, reason)."""
    passed: bool
    reason: str

    def __iter__(self):
        """Поддержка распаковки: passed, reason = guard(...)"""
        yield self.passed
        yield self.reason


# Стоп-лист частых русских слов с заглавной буквы — не имена
_NAME_STOPLIST = frozenset({
    # Начало предложений / обычные слова
    "Ответ", "Проект", "Дедлайн", "Встреча", "План", "Сдать", "Обсудить",
    "Привет", "Спасибо", "Заметил", "Сделал", "Начинаю", "Лучший",
    "Повторяется", "Напоминание", "Коммит", "Привычка", "Наблюдение",
    "Третью", "Пять", "Третью", "Пятую", "Первую", "Вторую", "Третью",
    "Четвертую", "Пятую", "Шестую", "Седьмую", "Восьмую", "Девятую", "Десятую",
    "Один", "Два", "Три", "Четыре", "Пять", "Шесть", "Семь", "Восемь", "Девять",
    "Сегодня", "Завтра", "Вчера", "Понедельник", "Вторник", "Среда",
    "Четверг", "Пятница", "Суббота", "Воскресенье", "Январь", "Февраль",
    "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь",
    "Октябрь", "Ноябрь", "Декабрь", "Утро", "День", "Вечер", "Ночь",
    "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота",
    "Воскресенье", "Минута", "Час", "День", "Неделя", "Месяц", "Год",
    "Потому", "Поэтому", "Однако", "Значит", "Значит", "Конечно",
    "Действительно", "Наверное", "Возможно", "Может", "Просто",
    "Только", "Всего", "Много", "Мало", "Сейчас", "Там", "Здесь",
    "Где", "Куда", "Откуда", "Как", "Когда", "Почему", "Зачем",
    "После", "Посреди", "Скоро", "Раньше", "Позже", "Всегда", "Никогда",
})

# Паттерны для извлечения фактов из текста
_FACT_PATTERNS = {
    "date": re.compile(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4}\b"),
    "name": re.compile(r"\b[A-Z\u0410-\u042F\u0410-\u042f][a-z\u0430-\u044f]{2,}\b"),
    "amount": re.compile(r"\b\d+[\s,]\d{3}\b"),
}

# Тексты, которые означают «пустой / безответный» ответ
_EMPTY_MARKERS = frozenset(
    ("", "?", "...", "???", "???", "—", "— ", "  ", "\n", "\r\n")
)


def _extract_facts(text: str) -> dict:
    """Извлечь факты из текста ответа."""
    facts = {k: p.findall(text) for k, p in _FACT_PATTERNS.items()}
    # Фильтруем стоп-лист из имён
    facts["name"] = [w for w in facts.get("name", []) if w not in _NAME_STOPLIST]
    return facts


def _check_facts_against_notes(facts: dict) -> list[str]:
    """Проверить извлечённые факты против заметок.

    Возвращает список «не найденных фактов» вида ["date:12.01.2026", "name:Иван"].
    """
    init_schema(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute(
            "SELECT title, summary FROM notes"
        ).fetchall()
    finally:
        con.close()

    all_text = " ".join(f"{t} {s}" for t, s in rows if t or s)

    missing: list[str] = []
    for kind, items in facts.items():
        for item in items:
            if item not in all_text:
                missing.append(f"{kind}:{item}")
    return missing


# --- Guards ---


def guard_rerun(response: str) -> GuardResult:
    """Проверка: если LLM вернул пустой ответ или ответ без ответной части —
    один повторный запрос (не больше).

    Args:
        response: ответ LLM (строка).

    Returns:
        GuardResult: (False, "пустой ответ, требуется повторный запрос")
                     если ответ пуст/без ответа;
                     (True, "ok") если ответ валиден.
    """
    if not response or not response.strip():
        return GuardResult(False, "пустой ответ, требуется повторный запрос")

    if response.strip() in _EMPTY_MARKERS:
        return GuardResult(False, "пустой ответ, требуется повторный запрос")

    # Ответ без ответной части: только вопросы, многоточия, прочая «вода»
    # без содержательного ответа
    stripped = response.strip()
    if re.match(r"^[\?\.\-\?\u2026]+$", stripped):
        return GuardResult(False, "ответ без ответной части, требуется повторный запрос")

    return GuardResult(True, "ok")


def guard_facts(response: str) -> GuardResult:
    """Ответы, содержащие факты (даты, имена, суммы), проходят через
    проверку наличия в заметках. Если факты не найдены — помечается
    «needs_review».

    Args:
        response: ответ LLM (строка).

    Returns:
        GuardResult: (False, "needs_review: факты не найдены в заметках: ...")
                     если факты не подтверждены;
                     (True, "ok") если факты подтверждены или фактов нет.
    """
    facts = _extract_facts(response)

    # Если нет фактов — ответ проходит
    if not any(facts.values()):
        return GuardResult(True, "ok")

    missing = _check_facts_against_notes(facts)

    if missing:
        return GuardResult(
            False,
            f"needs_review: факты не найдены в заметках: {', '.join(missing)}",
        )

    return GuardResult(True, "ok")


def run_guards(response: str) -> dict:
    """Обёртка: вызывает guard_rerun и guard_facts, возвращает единый dict.

    Args:
        response: ответ LLM (строка).

    Returns:
        {"rerun": {"passed": bool, "reason": str},
         "facts": {"passed": bool, "reason": str},
         "all_passed": bool}
    """
    rerun_result = guard_rerun(response)
    facts_result = guard_facts(response)
    any_failed = not rerun_result.passed or not facts_result.passed
    return {
        "rerun": {"passed": rerun_result.passed, "reason": rerun_result.reason},
        "facts": {"passed": facts_result.passed, "reason": facts_result.reason},
        "all_passed": not any_failed,
    }
