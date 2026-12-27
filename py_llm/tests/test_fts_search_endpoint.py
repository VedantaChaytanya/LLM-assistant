"""Тесты /search endpoint после фикса FTS-санитайзера."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import sqlite3

import pytest

from db_schema import init_schema


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test_search.db")
    init_schema(db_path)
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO notes (title, summary, created_at) VALUES (?, ?, ?)",
        ("Дедлайн 12.01.2026", "встреча с Иваном", "2026-01-10T10:00:00"),
    )
    con.execute(
        "INSERT INTO chats (user_text, assistant_text, timestamp) VALUES (?, ?, ?)",
        ("дедлайн проекта", "ответ", "2026-01-10T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("server.DB_PATH", db_path)
    monkeypatch.setattr("search_hybrid.DB_PATH", db_path)
    monkeypatch.setattr("vec_search.DB_PATH", db_path)
    monkeypatch.setattr("vec_search.embed_texts", lambda texts: [[0.0] * 1024])
    yield


def test_search_with_question_mark():
    """GET /search?q=дедлайн? → 200, не 400/500."""
    from server import Handler

    h = Handler.__new__(Handler)
    h.path = "/search?q=%D0%B4%D0%B5%D0%B4%D0%BB%D0%B0%D0%B9%D0%BD?"
    h._sent = {}

    def fake_send(data, status=200):
        h._sent = {"data": data, "status": status}
    h._send = fake_send

    h.do_GET()
    assert h._sent["status"] == 200
    assert isinstance(h._sent["data"], list)
    assert len(h._sent["data"]) >= 1


def test_search_only_punctuation():
    """GET /search?q=??? → 200 [], не 400/500."""
    from server import Handler

    h = Handler.__new__(Handler)
    h.path = "/search?q=%3F%3F%3F"
    h._sent = {}

    def fake_send(data, status=200):
        h._sent = {"data": data, "status": status}
    h._send = fake_send

    h.do_GET()
    assert h._sent["status"] == 200
    assert h._sent["data"] == []
