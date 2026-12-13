"""Тесты для guards.py — Guard_Indra."""

import sys
import os
import sqlite3
import tempfile

import pytest

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guards import guard_rerun, guard_facts, GuardResult


# --- Фикстура: изолированная временная БД ---


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    """Каждый тест получает временную БД с заметками;
    guards.DB_PATH подменяется на этот путь (guards импортирует
    DB_PATH из server.py на этапе импорта модуля, поэтому setenv
    не сработает — нужна setattr)."""
    db_path = tmp_path / "test_chat.db"
    from db_schema import init_schema
    init_schema(str(db_path))
    con = sqlite3.connect(str(db_path))
    con.execute(
        "INSERT INTO notes (title, summary, created_at) VALUES (?, ?, ?)",
        ("Дедлайн 12.01.2026", "встреча с Иваном", "2026-01-10T10:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, summary, created_at) VALUES (?, ?, ?)",
        ("Встреча с Иваном", "Обсудить план на февраль", "2026-01-11T14:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("guards.DB_PATH", str(db_path))
    yield


# --- GuardRerun: позитивные кейсы ---


def test_guard_rerun_non_empty() -> None:
    """Валидный ответ проходит."""
    result = guard_rerun("Проект готов, дедлайн 12.01.2026.")
    assert result.passed is True
    assert result.reason == "ok"


def test_guard_rerun_multiline() -> None:
    """Многострочный ответ проходит."""
    response = """Ответ:
Проект готов.
Дедлайн — 12 января."""
    result = guard_rerun(response)
    assert result.passed is True
    assert result.reason == "ok"


# --- GuardRerun: негативные кейсы ---


def test_guard_rerun_empty_string() -> None:
    """Пустая строка → retry."""
    result = guard_rerun("")
    assert result.passed is False
    assert "повторный запрос" in result.reason


def test_guard_rerun_none() -> None:
    """None → retry."""
    result = guard_rerun(None)
    assert result.passed is False
    assert "повторный запрос" in result.reason


def test_guard_rerun_just_punctuation() -> None:
    """Только вопросы/многоточия → retry."""
    result = guard_rerun("...???")
    assert result.passed is False
    assert "повторный запрос" in result.reason


# --- GuardFacts: позитивные кейсы ---


def test_guard_facts_no_facts() -> None:
    """Ответ без фактов проходит."""
    result = guard_facts("Привет, как дела?")
    assert result.passed is True
    assert result.reason == "ok"


def test_guard_facts_facts_in_notes() -> None:
    """Факты из заметок → pass."""
    result = guard_facts("Дедлайн 12.01.2026, встреча с Иваном.")
    assert result.passed is True
    assert result.reason == "ok"


# --- GuardFacts: негативные кейсы ---


def test_guard_facts_facts_not_in_notes() -> None:
    """Факты не из заметок → needs_review."""
    result = guard_facts("Дедлайн 01.06.2027, встреча с Петром.")
    assert result.passed is False
    assert "needs_review" in result.reason
    assert "date:01.06.2027" in result.reason
    assert "name:Петр" in result.reason


def test_guard_facts_partial_match() -> None:
    """Частичное совпадение: найденные факты игнорируются, ненайденные — fail."""
    # "12.01.2026" есть в заметках, "Петр" — нет
    result = guard_facts("Дедлайн 12.01.2026, встреча с Петром.")
    assert result.passed is False
    assert "needs_review" in result.reason
    assert "name:Петр" in result.reason
    # "date:12.01.2026" НЕ должно быть в missing (он найден)
    assert "date:12.01.2026" not in result.reason


# --- GuardResult: контракт ---


def test_guard_result_unpacking() -> None:
    """GuardResult поддерживает распаковку: passed, reason = result."""
    result = guard_rerun("ok")
    passed, reason = result
    assert passed is True
    assert reason == "ok"
