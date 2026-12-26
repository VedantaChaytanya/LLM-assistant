"""Проверка: init_schema НЕ вызывается внутри горячего пути."""
import os
import sqlite3
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    """Изолированная временная БД с одной заметкой."""
    db_path = str(tmp_path / "test_hot.db")
    from db_schema import init_schema

    init_schema(db_path)
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Тест", "категория", "Тестовая заметка", "2026-12-20T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("planner.DB_PATH", db_path)
    monkeypatch.setattr("search_hybrid.DB_PATH", db_path)
    monkeypatch.setattr("vec_search.DB_PATH", db_path)
    monkeypatch.setattr("guards.DB_PATH", db_path)


def test_hot_path_does_not_call_db_schema_init_schema(monkeypatch):
    """Рабочие функции не вызывают db_schema.init_schema (импорт из него удалён)."""
    import db_schema
    import guards
    import planner
    import search_hybrid
    import vec_search

    for module in (planner, search_hybrid, vec_search, guards):
        assert not hasattr(module, "init_schema"), module.__name__

    calls = []
    monkeypatch.setattr(db_schema, "init_schema", lambda path: calls.append(path))

    with patch("vec_search.embed_texts", return_value=[[0.0] * 1024]):
        search_hybrid.hybrid_search("Тест")
        vec_search.search_by_vector("Тест")
    planner.generate_plan("2026-12-20")
    guards._notes_text_and_stems()

    assert calls == []


def test_dead_function_removed():
    """Мёртвая _check_facts_against_notes удалена."""
    import guards

    assert not hasattr(guards, "_check_facts_against_notes")