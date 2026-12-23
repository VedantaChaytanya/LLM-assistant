"""Тест reindex_vectors: выравнивание векторов с заметками."""
import sqlite3
from array import array
from pathlib import Path
from unittest.mock import patch

from db_schema import init_schema
from reindex_vectors import DIM, main


def _create_temp_db(path: Path, notes_data: list[tuple]) -> None:
    """Создать временную БД настоящей схемой проекта."""
    init_schema(str(path))
    con = sqlite3.connect(str(path))
    try:
        for nid, title, category, summary, created_at in notes_data:
            con.execute(
                "INSERT INTO notes (id, title, category, summary, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (nid, title, category, summary, created_at),
            )
        con.commit()
    finally:
        con.close()


def test_reindex_empty_notes_in_middle(tmp_path: Path, monkeypatch):
    """Непустая -> пустая -> непустая; векторы не должны съезжать.

    До фикса: падает на assert rows[1] == (3, DIM) — пустая заметка
    получает вектор, векторы съезжают.
    После фикса: rows == [(1, DIM), (3, DIM)], пустая без вектора.
    """
    db_file = tmp_path / "test_reindex.db"
    _create_temp_db(db_file, [
        (1, "Первая", "cat", "Содержимое первой", "2026-12-20T10:00:00"),
        (2, "", "cat", "", "2026-12-21T10:00:00"),
        (3, "Третья", "cat", "Содержимое третьей", "2026-12-22T10:00:00"),
    ])

    import reindex_vectors
    monkeypatch.setattr(reindex_vectors, "DB_PATH", str(db_file))

    with patch("reindex_vectors.embed_texts") as mock_embed:
        mock_embed.return_value = [[1.0] * DIM, [2.0] * DIM]
        main()
        assert mock_embed.call_count == 1
        called_texts = mock_embed.call_args[0][0]
        assert len(called_texts) == 2
        assert "Первая" in called_texts[0]
        assert "Третья" in called_texts[1]

    con = sqlite3.connect(str(db_file))
    try:
        rows = con.execute(
            "SELECT note_id, dim FROM note_vectors ORDER BY note_id"
        ).fetchall()
        assert rows == [(1, DIM), (3, DIM)]
        vec1 = con.execute(
            "SELECT vec FROM note_vectors WHERE note_id = 1"
        ).fetchone()[0]
        vec3 = con.execute(
            "SELECT vec FROM note_vectors WHERE note_id = 3"
        ).fetchone()[0]
        assert list(array("f", vec1)) == [1.0] * DIM
        assert list(array("f", vec3)) == [2.0] * DIM
        assert con.execute(
            "SELECT 1 FROM note_vectors WHERE note_id = 2"
        ).fetchone() is None
    finally:
        con.close()
