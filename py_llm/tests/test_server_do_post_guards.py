"""Тесты устойчивости do_POST: guard JSON в /note_feedback и history внутри try в /api/chat."""
import sys
import os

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


# ---------- /note_feedback: битый JSON ----------


def test_note_feedback_broken_json():
    """_read_json -> None: 400, без исключения."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/note_feedback"
    h._read_json = lambda: None

    h.do_POST()

    assert capture.last is not None
    payload, status = capture.last
    assert status == 400
    assert payload == {"error": "нужен корректный JSON-объект"}


def test_note_feedback_array_json():
    """_read_json -> []: тот же 400."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/note_feedback"
    h._read_json = list

    h.do_POST()

    assert capture.last is not None
    payload, status = capture.last
    assert status == 400
    assert payload == {"error": "нужен корректный JSON-объект"}


def test_note_feedback_empty_dict():
    """_read_json -> {}: старое поведение — 400 note_id."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/note_feedback"
    h._read_json = dict

    h.do_POST()

    assert capture.last is not None
    payload, status = capture.last
    assert status == 400
    assert payload == {"error": "нужно поле note_id"}


# ---------- /api/chat: load_recent_history бросает ----------


def test_chat_history_load_error():
    """load_recent_history бросает RuntimeError — 500, answer не вызывается."""
    h = _make_handler()
    capture = _Capture()
    h._send = capture
    h.path = "/api/chat"
    h._read_json = lambda: {"text": "вопрос"}

    with patch("server.load_recent_history", side_effect=RuntimeError("boom")), \
         patch.object(assistant, "answer") as answer_mock:
        h.do_POST()

    assert capture.last is not None
    payload, status = capture.last
    assert status == 500
    assert payload == {"error": "boom"}
    answer_mock.assert_not_called()
