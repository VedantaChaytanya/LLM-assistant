"""Тесты памяти диалога: assistant.answer(history=...), load_recent_history(),
передача history из /api/chat. Офлайн, без Ollama и прод-БД."""

import sys
import os
import sqlite3

import pytest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from assistant import Assistant
from server import Handler


# --- Фикстура: изолированная временная БД ---


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    """Временная БД с таблицей chats + monkeypatch server.DB_PATH и guards.DB_PATH."""
    db_path = str(tmp_path / "test_chat.db")
    from db_schema import init_schema
    init_schema(db_path)
    monkeypatch.setattr("server.DB_PATH", db_path)
    monkeypatch.setattr("guards.DB_PATH", db_path)
    yield db_path


@pytest.fixture(autouse=True)
def _no_rag(monkeypatch):
    """Все офлайн-тесты: hybrid_search -> [] (кроме теста RAG+history)."""
    monkeypatch.setattr("assistant.hybrid_search", lambda q, top_k=5: [])


# --- Хелперы (дубликат из test_server_chat_error.py) ---


class _Capture:
    def __init__(self):
        self.last = None

    def __call__(self, payload, status=200):
        self.last = (payload, status)


def _make_handler():
    return Handler.__new__(Handler)


# --- load_recent_history ---


def test_load_recent_history_respects_limit(tmp_db):
    """ORDER BY id DESC LIMIT 2 -> последние 2 пары (q8/a8, q9/a9).
    reversed() -> хронология: q8, a8, q9, a9."""
    con = sqlite3.connect(tmp_db)
    for i in range(10):
        con.execute(
            "INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'ok')",
            (f"q{i}", f"a{i}"),
        )
    con.commit()
    con.close()
    from server import load_recent_history
    result = load_recent_history(2)
    assert len(result) == 4
    assert result[0] == {"role": "user", "content": "q8"}
    assert result[1] == {"role": "assistant", "content": "a8"}
    assert result[2] == {"role": "user", "content": "q9"}
    assert result[3] == {"role": "assistant", "content": "a9"}


def test_load_recent_history_excludes_non_ok(tmp_db):
    """status='error', 'guard_failed', 'interrupted', 'fallback',
       'pending', 'ok' с пустым assistant_text -- все исключаются."""
    con = sqlite3.connect(tmp_db)
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, '', 'ok')", ("ok_empty",))
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'error')", ("err", "ans"))
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'guard_failed')", ("gf", "ans"))
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'interrupted')", ("int", "ans"))
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'fallback')", ("fb", "ans"))
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'pending')", ("pend", "ans"))
    con.execute("INSERT INTO chats (user_text, assistant_text, status) VALUES (?, ?, 'ok')", ("good", "answer"))
    con.commit()
    con.close()
    from server import load_recent_history
    result = load_recent_history(10)
    assert len(result) == 2
    assert result[0] == {"role": "user", "content": "good"}
    assert result[1] == {"role": "assistant", "content": "answer"}


def test_load_recent_history_db_error(monkeypatch):
    """Ошибка БД -> return [], не 500."""
    monkeypatch.setattr("server.sqlite3.connect", lambda path: (_ for _ in ()).throw(sqlite3.OperationalError("no such table")))
    from server import load_recent_history
    result = load_recent_history()
    assert result == []


# --- answer(..., history=...) ---


@patch("assistant.build_system_prompt", return_value="system prompt")
@patch.object(Assistant, "_chat", return_value="ответ")
def test_answer_includes_history(mock_chat, mock_system):
    """history=[prev_user, prev_assistant] -> messages = [system, prev_user, prev_assistant, current_user]."""
    a = Assistant()
    history = [
        {"role": "user", "content": "prev question"},
        {"role": "assistant", "content": "prev answer"},
    ]
    a.answer("current question", history=history)
    messages = mock_chat.call_args[0][0]
    assert len(messages) == 4
    assert messages[0]["role"] == "system"
    assert messages[0]["content"] == "system prompt"
    assert messages[1] == {"role": "user", "content": "prev question"}
    assert messages[2] == {"role": "assistant", "content": "prev answer"}
    assert messages[3] == {"role": "user", "content": "current question"}


@patch("assistant.build_system_prompt", return_value="system")
@patch.object(Assistant, "_chat", return_value="ok")
def test_answer_history_none(mock_chat, mock_system):
    """history=None -> только system + user (2 сообщения)."""
    a = Assistant()
    a.answer("q")
    messages = mock_chat.call_args[0][0]
    assert len(messages) == 2


@patch("assistant.build_system_prompt", return_value="system")
@patch.object(Assistant, "_chat", return_value="ok")
def test_answer_history_empty_list(mock_chat, mock_system):
    """history=[] -> только system + user (2 сообщения)."""
    a = Assistant()
    a.answer("q", history=[])
    messages = mock_chat.call_args[0][0]
    assert len(messages) == 2


@patch("assistant.build_system_prompt", return_value="system")
@patch.object(Assistant, "_chat", side_effect=["...", "норм"])
def test_answer_retry_has_history(mock_chat, mock_system):
    """Retry: оба _chat получили одинаковую messages с history."""
    a = Assistant()
    history = [{"role": "user", "content": "h"}]
    a.answer("q", history=history)
    assert mock_chat.call_count == 2
    msgs1 = mock_chat.call_args_list[0][0][0]
    msgs2 = mock_chat.call_args_list[1][0][0]
    assert len(msgs1) == 3
    assert msgs1 == msgs2


# --- /api/chat передаёт history ---


def test_chat_passes_history():
    """do_POST вызывает assistant.answer с kwarg history."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/api/chat"
    h._read_json = lambda: {"text": "вопрос"}

    with (
        patch("server.load_recent_history", return_value=[
            {"role": "user", "content": "prev"}
        ]),
        patch("server.assistant.answer", return_value={"response": "ok"}) as mock_answer,
    ):
        h.do_POST()

    mock_answer.assert_called_once()
    call_kwargs = mock_answer.call_args
    assert call_kwargs.kwargs["history"] == [{"role": "user", "content": "prev"}]


# --- RAG + history ---


@patch("assistant.build_system_prompt", return_value="system")
@patch("assistant.hybrid_search", return_value=[
    {"id": 1, "title": "Заметка", "summary": "сумм",
     "score": 0.7, "similarity": 0.35, "channels": "both"},
])
@patch.object(Assistant, "_chat", return_value="ответ")
def test_rag_and_history_together(mock_chat, mock_search, mock_system):
    """RAG + history: заметки только в messages[-1], history не изменена,
    sources заполнены, текущий вопрос не заменён."""
    a = Assistant()
    history = [
        {"role": "user", "content": "prev question"},
        {"role": "assistant", "content": "prev answer"},
    ]
    result = a.answer("текущий вопрос", history=history)

    messages = mock_chat.call_args[0][0]
    # 4 сообщения: system + 2 history + current user
    assert len(messages) == 4
    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "prev question"}
    assert messages[2] == {"role": "assistant", "content": "prev answer"}

    # Заметки только в последнем user-сообщении
    assert messages[3]["role"] == "user"
    assert "Заметка" in messages[3]["content"]
    assert "сумм" in messages[3]["content"]
    assert "Найденные заметки" in messages[3]["content"]
    assert "текущий вопрос" in messages[3]["content"]

    assert result["sources"] == [{"id": 1, "title": "Заметка", "score": 0.7}]
    mock_search.assert_called_once_with("текущий вопрос", top_k=10)
