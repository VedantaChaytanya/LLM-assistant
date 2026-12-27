"""Тесты для guards.py — Guard_Indra."""

import sys
import os
import sqlite3

import pytest
from unittest.mock import patch

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from guards import guard_rerun, guard_facts, run_guards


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
    con.execute(
        "INSERT INTO notes (title, summary, created_at) VALUES (?, ?, ?)",
        ("Привычка: утренняя пробежка", "Пробежка утром является устойчивой привычкой.",
         "2026-01-12T09:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("guards.DB_PATH", str(db_path))
    monkeypatch.setattr("assistant.hybrid_search", lambda q, top_k=5: [])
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
    """Факты не из заметок → pass (новая информация, не противоречие)."""
    result = guard_facts("Дедлайн 01.06.2027, встреча с Петром.")
    assert result.passed is True
    assert result.reason == "ok"


def test_guard_facts_partial_match() -> None:
    """Частичное совпадение: есть факты не из заметок → pass."""
    # "12.01.2026" есть в заметках, "Петр" — нет
    result = guard_facts("Дедлайн 12.01.2026, встреча с Петром.")
    assert result.passed is True
    assert result.reason == "ok"


def test_guard_facts_command_without_facts() -> None:
    """Команда без фактов (глагол с заглавной) → pass."""
    result = guard_facts("Скажи одну фразу: система запущена.")
    assert result.passed is True
    assert result.reason == "ok"


def test_guard_facts_contradiction_with_negation() -> None:
    """Сообщение отрицает факт, который есть в заметках → fail."""
    result = guard_facts("Иван не будет на встрече.")
    assert result.passed is False
    assert "противоречит заметке" in result.reason
    assert "name:Иван" in result.reason


def test_guard_facts_contradiction_negated_topic() -> None:
    """«утренние пробежки не нужны» против заметки про пробежку → fail.

    Регрессия на живой кейс: отрицаемая сущность («пробежки») не попадает
    в date/name/amount и стоит в другом числе/падеже, чем в заметке
    («пробежка»), поэтому проверяется по основе слова при отрицании.
    """
    result = guard_facts("утренние пробежки не нужны")
    assert result.passed is False
    assert "противоречит заметке" in result.reason


def test_guard_facts_negation_without_contradiction() -> None:
    """Отрицание без отмены факта из заметок → pass."""
    result = guard_facts("не забудь проверить письмо")
    assert result.passed is True
    assert result.reason == "ok"


# --- GuardResult: контракт ---


def test_guard_result_unpacking() -> None:
    """GuardResult поддерживает распаковку: passed, reason = result."""
    result = guard_rerun("ok")
    passed, reason = result
    assert passed is True
    assert reason == "ok"


# --- run_guards: обёртка ---


def test_run_guards_both_passed() -> None:
    """Валидный ответ без фактов → оба guard проходят."""
    result = run_guards("Привет, как дела?")
    assert result["all_passed"] is True
    assert result["rerun"]["passed"] is True
    assert result["facts"]["passed"] is True


def test_run_guards_rerun_fails() -> None:
    """Пустой ответ → guard_rerun fails, all_passed = False."""
    result = run_guards("")
    assert result["all_passed"] is False
    assert result["rerun"]["passed"] is False
    assert "повторный запрос" in result["rerun"]["reason"]


def test_run_guards_facts_fails() -> None:
    """Ответ с фактами, противоречащими заметкам → guard_facts fails."""
    result = run_guards("Иван не будет на встрече.")
    assert result["all_passed"] is False
    assert result["facts"]["passed"] is False
    assert "противоречит заметке" in result["facts"]["reason"]
    assert result["reason"] == result["facts"]["reason"]


# --- assistant.answer: интеграция ---


def test_answer_integration_includes_guards() -> None:
    """answer() включает поле guards в результат."""
    from assistant import Assistant
    with patch.object(Assistant, "_chat", return_value="всё в порядке"):
        assistant = Assistant()
        result = assistant.answer("вопрос")
        assert "guards" in result
        assert "guard_failed" in result
        assert result["guards"]["all_passed"] is True
        assert result["guard_failed"] is False


def test_answer_retry_on_empty_response() -> None:
    """Два сценария: retry спасает (первый пуст, второй валиден) и
    retry не спасает (оба пустые → fallback-эхо с фактами).
    Retry теперь по rerun, RequestException — отдельная ветка без retry."""
    from assistant import Assistant

    # Сценарий «retry спас»: первый вызов пуст, второй — валидный
    with patch.object(Assistant, "_chat", side_effect=["", "валидный ответ без фактов"]) as mock_chat:
        assistant = Assistant()
        result = assistant.answer("вопрос")
        assert mock_chat.call_count == 2
        assert result["source"] != "fallback"
        assert result["guard_failed"] is False
        assert result["response"] == "валидный ответ без фактов"

    # Сценарий «retry не спас»: оба вызова пустые → fallback-эхо
    # guard_facts теперь pass (новая семантика: не найдено = pass)
    # guard_failed=True за счёт синтетического rerun от fallback
    question = "Дедлайн 01.06.2027, встреча с Петром."
    with patch.object(Assistant, "_chat", side_effect=["", ""]) as mock_chat:
        assistant = Assistant()
        result = assistant.answer(question)
        assert mock_chat.call_count == 2
        assert result["source"] == "fallback"
        assert result["guard_failed"] is True
        assert result["guards"]["rerun"]["passed"] is False
        assert result["guards"]["facts"]["passed"] is True


def test_answer_retry_on_rerun_fail() -> None:
    """Первый ответ «...» (rerun fail) → retry, второй «нормальный ответ» — pass."""
    from assistant import Assistant
    with patch.object(Assistant, "_chat", side_effect=["...", "нормальный ответ"]) as mock_chat:
        assistant = Assistant()
        result = assistant.answer("вопрос")
        assert mock_chat.call_count == 2
        assert result["source"] == "ollama"
        assert result["response"] == "нормальный ответ"
        assert result["guard_failed"] is False


def test_answer_double_rerun_fail_fallback() -> None:
    """Два rerun-fail («...», «???») → fallback, guard_failed=True."""
    from assistant import Assistant
    with patch.object(Assistant, "_chat", side_effect=["...", "???"]) as mock_chat:
        assistant = Assistant()
        result = assistant.answer("вопрос")
        assert mock_chat.call_count == 2
        assert result["source"] == "fallback"
        assert result["guard_failed"] is True
        assert result["guards"]["rerun"]["passed"] is False
        assert result["guards"]["all_passed"] is False


def test_answer_fallback_without_facts_flagged() -> None:
    """Вопрос БЕЗ фактов («расскажи новости»), оба пустых → fallback,
    rerun.passed=False, reason=no_answer_after_retry."""
    from assistant import Assistant
    with patch.object(Assistant, "_chat", side_effect=["", ""]):
        assistant = Assistant()
        result = assistant.answer("расскажи новости")
        assert result["source"] == "fallback"
        assert result["guard_failed"] is True
        assert result["guards"]["rerun"]["passed"] is False
        assert result["guards"]["rerun"]["reason"] == "no_answer_after_retry"


def test_answer_fallback_with_db_degradation() -> None:
    """Fallback + деградация БД одновременно: guard_failed=True,
    facts.passed=False, rerun.passed=False, response не пуст."""
    import sqlite3
    from assistant import Assistant
    with patch.object(Assistant, "_chat", side_effect=["", ""]), \
         patch("assistant.run_guards", create=True, side_effect=sqlite3.OperationalError("boom")):
        assistant = Assistant()
        result = assistant.answer("вопрос")
        assert result["guard_failed"] is True
        assert result["guards"]["facts"]["passed"] is False
        assert result["guards"]["rerun"]["passed"] is False
        assert result["guards"]["all_passed"] is False
        assert result["response"] != ""


def test_answer_request_exception_no_retry() -> None:
    """requests.RequestException на первом вызове → fallback без retry (1 вызов)."""
    from assistant import Assistant
    import requests
    with patch.object(Assistant, "_chat", side_effect=[requests.RequestException("nope")]) as mock_chat:
        assistant = Assistant()
        result = assistant.answer("вопрос")
        assert mock_chat.call_count == 1
        assert result["source"] == "fallback"
        assert result["guard_failed"] is True
