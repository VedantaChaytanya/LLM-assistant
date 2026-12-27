"""Тесты FTS-санитайзера: вопросы со знаками не ломают hybrid_search и /search."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import sqlite3

import pytest

from search_hybrid import _sanitize_fts, hybrid_search


# --- Unit: _sanitize_fts ---

def test_sanitize_question_with_question_mark():
    """Знак вопроса убирается, слова через OR, нижний регистр."""
    assert _sanitize_fts("Когда дедлайн?") == "когда OR дедлайн"


def test_sanitize_question_with_colon():
    """Двоеточие убирается."""
    result = _sanitize_fts("спина болит: что делать?")
    assert result == "спина OR болит OR что OR делать"


def test_sanitize_only_punctuation():
    """Только знаки → пустая строка."""
    assert _sanitize_fts("???") == ""
    assert _sanitize_fts("!!!") == ""
    assert _sanitize_fts(". , !") == ""


def test_sanitize_lowercase_operators():
    """AND → нижний регистр, остаётся словом в результате."""
    assert _sanitize_fts("дедлайн AND план") == "дедлайн OR and OR план"
    assert _sanitize_fts("OR NOT") == "or OR not"


def test_sanitize_alphanumeric():
    """Цифры и буквы сохраняются."""
    assert _sanitize_fts("дедлайн 12.01.2026") == "дедлайн OR 12 OR 01 OR 2026"


# --- Integration: hybrid_search на временной БД ---

@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test_fts.db")
    from db_schema import init_schema
    init_schema(db_path)
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO notes (title, summary, created_at) VALUES (?, ?, ?)",
        ("Дедлайн 12.01.2026", "встреча с Иваном", "2026-01-10T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("search_hybrid.DB_PATH", db_path)
    monkeypatch.setattr("vec_search.DB_PATH", db_path)
    monkeypatch.setattr("vec_search.embed_texts", lambda texts: [[0.0] * 1024])
    yield


def test_hybrid_search_with_question_mark():
    """hybrid_search("Когда дедлайн?") не бросает, находит заметку через FTS."""
    results = hybrid_search("Когда дедлайн?")
    assert len(results) >= 1
    ids = [r["id"] for r in results]
    assert 1 in ids


def test_hybrid_search_only_punctuation():
    """hybrid_search("???") не бросает, FTS пропущен, векторный мокнут.
    note_vectors пуст → search_by_vector возвращает [] → гибридный результат []."""
    results = hybrid_search("???")
    assert results == []


def test_hybrid_search_normal_word():
    """hybrid_search("Дедлайн") на БД с заметкой → находит."""
    results = hybrid_search("Дедлайн")
    assert len(results) >= 1
    ids = [r["id"] for r in results]
    assert 1 in ids
