"""Тесты для planner.py — Планировщик."""

import sys
import os
import sqlite3
import pytest

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from planner import generate_plan


# --- Фикстура: изолированная временная БД ---


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    """Каждый тест получает временную БД с заметками;
    planner.DB_PATH подменяется на этот путь."""
    db_path = tmp_path / "test_chat.db"
    from db_schema import init_schema
    init_schema(str(db_path))
    con = sqlite3.connect(str(db_path))
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Сдать проект", "задача", "Дедлайн 12.01.2026", "2026-12-10T10:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Встреча с Иваном", "встреча", "Обсудить план на февраль", "2026-12-11T14:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Купить хлеб", "быт", "Молоко и хлеб", "2026-12-12T08:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Позвонить маме", "напоминание", "В пятницу", "2026-12-12T18:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Заметка без даты", "заметка", "Без даты", "2026-12-13T06:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Будущая заметка", "задача", "Не в плане", "2026-12-14T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("planner.DB_PATH", str(db_path))
    yield


# --- Тест 1: пустая база ---


def test_empty_db(monkeypatch, tmp_path):
    """Пустая база -> plan = [], total = 0."""
    db_path = str(tmp_path / "empty.db")
    from db_schema import init_schema
    init_schema(db_path)
    monkeypatch.setattr("planner.DB_PATH", db_path)
    result = generate_plan("2026-12-13")
    assert result["plan"] == []
    assert result["total"] == 0
    assert result["date"] == "2026-12-13"


# --- Тест 2: заметки за сегодня/вчера/раньше ---


def test_groups_today_yesterday_earlier(monkeypatch, tmp_path):
    """Три группы, порядок и reason верны."""
    db_path = str(tmp_path / "groups.db")
    from db_schema import init_schema
    init_schema(db_path)
    con = sqlite3.connect(db_path)
    # Сегодня
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Сегодняшняя", "а", "Текст сегодня", "2026-12-13T10:00:00"),
    )
    # Вчера
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Вчерашняя", "б", "Текст вчера", "2026-12-12T10:00:00"),
    )
    # Раньше
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Ранняя", "в", "Текст раньше", "2026-12-10T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("planner.DB_PATH", db_path)

    result = generate_plan("2026-12-13")
    assert result["total"] == 3

    reasons = [item["reason"] for item in result["plan"]]
    assert reasons[0] == "\u0441\u043e\u0437\u0434\u0430\u043d\u0430 \u0441\u0435\u0433\u043e\u0434\u043d\u044f"
    assert reasons[1] == "\u0432\u0447\u0435\u0440\u0430"
    assert reasons[2] == "\u0440\u0430\u043d\u044c\u0448\u0435"


# --- Тест 3: заметки разных категорий ---


def test_sorting_by_category(monkeypatch, tmp_path):
    """Сортировка внутри группы по category asc, created_at desc."""
    db_path = str(tmp_path / "cat.db")
    from db_schema import init_schema
    init_schema(db_path)
    con = sqlite3.connect(db_path)
    # Разные категории, один день
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Б заметка", "б", "Текст", "2026-12-13T10:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("А заметка", "а", "Текст", "2026-12-13T08:00:00"),
    )
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("А вторая", "а", "Текст", "2026-12-13T12:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("planner.DB_PATH", db_path)

    result = generate_plan("2026-12-13")
    assert result["total"] == 3

    # Сначала категория "а", потом "б"
    assert result["plan"][0]["category"] == "\u0430"
    assert result["plan"][1]["category"] == "\u0430"
    assert result["plan"][2]["category"] == "\u0431"

    # Внутри категории "а": created_at desc (12:00 перед 08:00)
    assert result["plan"][0]["title"] == "\u0410 \u0432\u0442\u043e\u0440\u0430\u044f"
    assert result["plan"][1]["title"] == "\u0410 \u0437\u0430\u043c\u0435\u0442\u043a\u0430"


# --- Тест 4: заметка с вектором и без ---


def test_with_and_without_vector(monkeypatch, tmp_path):
    """Результат одинаков: вектор не влияет на планирование."""
    db_path = str(tmp_path / "vec.db")
    from db_schema import init_schema
    init_schema(db_path)
    # Вставляем заметку
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("С заметкой", "задача", "Текст", "2026-12-13T10:00:00"),
    )
    con.commit()
    con.close()

    # Добавляем вектор для этой заметки
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO note_vectors (note_id, vec, dim, updated_at) VALUES (?, ?, ?, ?)",
        (1, b"\x00" * 4096, 1024, "2026-12-13T10:00:00"),
    )
    con.commit()
    con.close()

    monkeypatch.setattr("planner.DB_PATH", db_path)
    result = generate_plan("2026-12-13")
    assert result["total"] == 1
    assert result["plan"][0]["title"] == "\u0421 \u0437\u0430\u043c\u0435\u0442\u043a\u043e\u0439"


# --- Тест 5: кривая date ---


def test_invalid_date(monkeypatch, tmp_path):
    """Кривая дата -> ValueError."""
    db_path = str(tmp_path / "bad.db")
    from db_schema import init_schema
    init_schema(db_path)
    monkeypatch.setattr("planner.DB_PATH", db_path)

    with pytest.raises(ValueError):
        generate_plan("2026-13-45")

    with pytest.raises(ValueError):
        generate_plan("\u0437\u0430\u0432\u0442\u0440\u0430")

    with pytest.raises(ValueError):
        generate_plan("not-a-date")


# --- Тест 6: created_at в будущем ---


def test_future_notes_excluded(monkeypatch, tmp_path):
    """Заметка с created_at в будущем не попадает в план."""
    db_path = str(tmp_path / "future.db")
    from db_schema import init_schema
    init_schema(db_path)
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
        ("Будущая", "задача", "Не в плане", "2026-12-14T10:00:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr("planner.DB_PATH", db_path)

    result = generate_plan("2026-12-13")
    assert result["total"] == 0
    assert result["plan"] == []

