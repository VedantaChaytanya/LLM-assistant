"""Тесты RAG в assistant.answer() — офлайн, без Ollama и прод-БД."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import sqlite3

import pytest
from unittest.mock import patch

from assistant import Assistant


# --- Фикстура: изолированная временная БД (чтобы guards.DB_PATH / run_guards
# не лезли в прод-chat.db). run_guards мокаем — он читает notes/notes_fts,
# а не note_vectors, поэтому достаточно пустой init_schema. ---

@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test_chat.db"
    from db_schema import init_schema
    init_schema(str(db_path))
    con = sqlite3.connect(str(db_path))
    con.execute(
        "INSERT INTO notes (title, summary, created_at) VALUES (?, ?, ?)",
        ("Дедлайн 12.01.2026", "встреча с Иваном", "2026-01-10T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("guards.DB_PATH", str(db_path))
    yield


def _user_content(messages):
    """Извлечь content первого user-сообщения."""
    return next(m for m in messages if m["role"] == "user")["content"]


@patch("assistant.hybrid_search")
@patch.object(Assistant, "_chat", return_value="ответ модели")
def test_rag_with_relevant_note(mock_chat, mock_search):
    """Есть релевантная заметка → она в промпте и в sources."""
    mock_search.return_value = [
        {"id": 42, "title": "Дедлайн", "summary": "сдать проект",
         "score": 0.7, "similarity": 0.35, "channels": "both"},
    ]
    a = Assistant()
    result = a.answer("когда дедлайн?")

    messages = mock_chat.call_args[0][0]
    uc = _user_content(messages)
    assert "Дедлайн" in uc
    assert "сдать проект" in uc

    assert result["sources"] == [{"id": 42, "title": "Дедлайн", "score": 0.7}]


@patch("assistant.hybrid_search")
@patch.object(Assistant, "_chat", return_value="ответ модели")
def test_rag_no_relevant_notes(mock_chat, mock_search):
    """Все hits ниже порога → заметки не в промпте, sources=[]."""
    mock_search.return_value = [
        {"id": 1, "title": "Ничего общего", "summary": "...",
         "score": 0.2, "similarity": 0.1, "channels": "vector"},
    ]
    a = Assistant()
    result = a.answer("вопрос про другое")

    messages = mock_chat.call_args[0][0]
    uc = _user_content(messages)
    assert uc == "вопрос про другое"
    assert result["sources"] == []


@patch("assistant.hybrid_search")
@patch.object(Assistant, "_chat", return_value="ответ модели")
def test_rag_search_fails(mock_chat, mock_search):
    """hybrid_search бросил → answer не падает, sources=[]."""
    mock_search.side_effect = RuntimeError("boom")
    a = Assistant()
    result = a.answer("вопрос")
    assert result["sources"] == []
    assert "response" in result


@patch("assistant.hybrid_search")
@patch.object(Assistant, "_chat", side_effect=["", ""])
def test_rag_fallback_sources_empty(mock_chat, mock_search):
    """Fallback → sources=[] даже если поиск нашёл заметки."""
    mock_search.return_value = [
        {"id": 5, "title": "Тема", "summary": "сумм",
         "score": 0.8, "similarity": 0.4, "channels": "vector"},
    ]
    a = Assistant()
    result = a.answer("вопрос")
    assert result["source"] == "fallback"
    assert result["sources"] == []


@patch("assistant.hybrid_search")
@patch.object(Assistant, "_chat", return_value="ответ")
def test_rag_threshold_boundary(mock_chat, mock_search):
    """score == порога → включается; score < порога → нет."""
    mock_search.return_value = [
        {"id": 1, "title": "A", "summary": "x", "score": 0.4, "similarity": None, "channels": "fts"},
        {"id": 2, "title": "B", "summary": "y", "score": 0.39, "similarity": None, "channels": "fts"},
    ]
    a = Assistant()
    result = a.answer("вопрос")
    assert len(result["sources"]) == 1
    assert result["sources"][0]["id"] == 1

    messages = mock_chat.call_args[0][0]
    uc = _user_content(messages)
    assert "A" in uc
    assert "B" not in uc


@patch("assistant.hybrid_search")
@patch.object(Assistant, "_chat", side_effect=["...", "нормальный ответ"])
def test_rag_retry_preserves_notes(mock_chat, mock_search):
    """Ретрайд после guard_rerun fail: оба _chat содержат заметки."""
    mock_search.return_value = [
        {"id": 10, "title": "Привычка: утренняя пробежка",
         "summary": "Пробежка утром является устойчивой привычкой.",
         "score": 0.6, "similarity": 0.3, "channels": "vector"},
    ]
    a = Assistant()
    result = a.answer("моя привычка")

    assert mock_chat.call_count == 2
    assert result["source"] == "ollama"
    assert result["sources"] == [
        {"id": 10, "title": "Привычка: утренняя пробежка", "score": 0.6}
    ]

    # Первый вызов: ["...", "нормальный ответ"] → первый вернул "...", rerun fail
    # → retry, второй вернул "нормальный ответ" → pass
    messages_first = mock_chat.call_args_list[0][0][0]
    messages_second = mock_chat.call_args_list[1][0][0]

    uc1 = _user_content(messages_first)
    uc2 = _user_content(messages_second)

    assert "Привычка: утренняя пробежка" in uc1
    assert "Пробежка утром" in uc1
    assert "Привычка: утренняя пробежка" in uc2
    assert "Пробежка утром" in uc2
