"""Векторный поиск по заметкам (косинусная близость)."""

import os
import sys
import sqlite3
import math
from array import array

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from embedder import embed_texts
from db_schema import init_schema

DIM = 1024


def _cosine_sim(a: list[float], b: list[float]) -> float:
    """Косинусная близость двух векторов."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def search_by_vector(query_text: str, top_k: int = 5) -> list[tuple[int, float]]:
    """Найти top_k наиболее похожих заметок по текстовому запросу.

    Returns:
        Список кортежей (note_id, score), отсортированный по убыванию score.
    """
    # 1. Получить эмбеддинг запроса
    query_vec = embed_texts([query_text])[0]

    # 2. Инициализация схемы (на случай если сервер не запускался)
    db_path = os.environ.get(
        "ASSISTANT_DB_PATH",
        os.path.join(os.path.expanduser("~"), "Documents", "chat.db"),
    )
    init_schema(db_path)

    con = sqlite3.connect(db_path)
    try:
        rows = con.execute(
            "SELECT note_id, vec, dim FROM note_vectors ORDER BY note_id"
        ).fetchall()
    finally:
        con.close()

    if not rows:
        return []

    # 3. Вычислить косинусную близость для каждой заметки
    scores: list[tuple[int, float]] = []
    for note_id, vec_blob, dim in rows:
        if dim != DIM:
            continue
        arr = array("f")
        arr.frombytes(vec_blob)
        vec = arr.tolist()  # BLOB -> list[float]
        sim = _cosine_sim(query_vec, vec)
        scores.append((note_id, sim))

    # 4. Отсортировать по убыванию и вернуть top_k
    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:top_k]
