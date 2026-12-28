"""Тесты обёртки try/except вокруг assistant.answer() в /api/chat."""
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from unittest.mock import patch

from server import Handler, assistant

class _Capture:
    """Хранит последний вызов _send: (payload, status)."""

    def __init__(self):
        self.last = None

    def __call__(self, payload, status=200):
        self.last = (payload, status)


def _make_handler():
    """Создать Handler без сокета."""
    return Handler.__new__(Handler)


@pytest.fixture(autouse=True)
def _no_history(monkeypatch):
    """Отключить реальную БД -- server.py вызывает load_recent_history."""
    monkeypatch.setattr("server.load_recent_history", list)


# ---------- ошибка assistant.answer ----------

def test_chat_error_returns_500():
    """assistant.answer бросает — получаем 500 и {"error": "boom"}."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/api/chat"

    def fake_read_json():
        return {"text": "вопрос"}

    h._read_json = fake_read_json

    with patch.object(assistant, "answer", side_effect=RuntimeError("boom")):
        h.do_POST()

    assert capture.last is not None
    payload, status = capture.last
    assert status == 500
    assert payload == {"error": "boom"}


def test_chat_error_does_not_propagate():
    """Исключение не вылетает из do_POST наружу."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/api/chat"
    h._read_json = lambda: {"text": "вопрос"}

    with patch.object(assistant, "answer", side_effect=ValueError("fail")):
        h.do_POST()  # не должен raise

    assert capture.last is not None
    assert capture.last[1] == 500


# ---------- успешный путь ----------

def test_chat_success_returns_200():
    """assistant.answer вернул словарь — _send получил его с 200."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/api/chat"
    h._read_json = lambda: {"text": "вопрос"}

    expected = {"response": "ok", "ttft": 0.1}
    with patch.object(assistant, "answer", return_value=expected):
        h.do_POST()

    assert capture.last is not None
    payload, status = capture.last
    assert status == 200
    assert payload == expected


# ---------- ошибка не ломает следующий вызов ----------

def test_chat_error_then_success():
    """После ошибки следующий вызов снова работает."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/api/chat"
    h._read_json = lambda: {"text": "вопрос"}

    call_count = [0]

    def answer_side_effect(text, concise=False, history=None):
        call_count[0] += 1
        if call_count[0] == 1:
            raise RuntimeError("boom")
        return {"response": "ok"}

    with patch.object(assistant, "answer", side_effect=answer_side_effect):
        # Первый вызов — ошибка
        h.do_POST()
        assert capture.last[1] == 500

        # Второй вызов — успех
        h.do_POST()
        assert capture.last[1] == 200
        assert capture.last[0] == {"response": "ok"}
