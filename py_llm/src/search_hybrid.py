"""Гибридный поиск по заметкам: FTS5 + векторы (note_vectors).

Сводит результаты лексического (FTS5) и семантического (косинусная близость)
поиска в один ранжированный список без дубликатов.
"""

import os
import re
import sys
import sqlite3

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from vec_search import search_by_vector
from db_schema import init_schema

DB_PATH = os.environ.get(
    "ASSISTANT_DB_PATH",
    os.path.join(os.path.expanduser("~"), "Documents", "chat.db"),
)

# Коэффициент буста для заметок, найденных обоими каналами
_BOOST = 2.0

# Спецсимволы FTS5, которые ломают MATCH-запрос
_FTS_SPECIAL = re.compile(r"[\(\)\*\+\-\"\'\<\>\~\[\]\{\}\(\)]")


def _sanitize_fts(q: str) -> str:
    """Убрать спецсимволы FTS5, которые ломают MATCH-синтаксис."""
    return _FTS_SPECIAL.sub(" ", q).strip()


def hybrid_search(query: str, top_k: int = 5) -> list[dict]:
    """Гибридный поиск по заметкам (FTS5 + векторы).

    Возвращает список словарей:
        [{"id": int, "title": str, "summary": str, "score": float,
          "similarity": float|None, "channels": str}, ...]
    отсортированный по убыванию score.

    Если Ollama недоступна — честно работает только на FTS (лог в консоль).
    """
    init_schema(DB_PATH)
    con = sqlite3.connect(DB_PATH)

    try:
        # ---- Канал FTS ----
        q_fts = _sanitize_fts(query)
        q_escaped = q_fts.replace('"', '""')
        fts_rows = con.execute(
            "SELECT n.id, n.title, n.summary, bm25(notes_fts) AS bm25_score "
            "FROM notes_fts f "
            "JOIN notes n ON n.id = f.rowid "
            "WHERE notes_fts MATCH ? "
            "ORDER BY bm25(notes_fts) LIMIT 10",
            (q_escaped,),
        ).fetchall()
        fts_map = {r[0]: {"id": r[0], "title": r[1], "summary": r[2],
                           "bm25_score": r[3]}
                    for r in fts_rows}
        fts_ids = set(fts_map.keys())
    finally:
        con.close()

    # ---- Канал векторов ----
    vec_ids = set()
    vec_map = {}
    try:
        vec_results = search_by_vector(query, top_k=top_k)
        for note_id, sim in vec_results:
            vec_ids.add(note_id)
            vec_map[note_id] = sim
    except Exception:
        # Любой сбой векторного канала (RuntimeError, OperationalError и т.д.)
        # => деградация на FTS, НЕ ошибка для клиента
        print(f"[search_hybrid] Векторный канал недоступен, работаем на FTS")

    # ---- Загрузка текстов для всех найденных заметок (включая vector-only) ----
    text_map = {}
    for nid in (fts_ids | vec_ids):
        text_map[nid] = ("", "")
    if fts_ids | vec_ids:
        placeholders = ",".join("?" for _ in (fts_ids | vec_ids))
        con2 = sqlite3.connect(DB_PATH)
        try:
            for row in con2.execute(
                f"SELECT id, title, summary FROM notes WHERE id IN ({placeholders})",
                list(fts_ids | vec_ids),
            ):
                text_map[row[0]] = (row[1] or "", row[2] or "")
        finally:
            con2.close()

    # ---- Сведение ----
    all_ids = fts_ids | vec_ids
    results: list[dict] = []

    for nid in all_ids:
        title, summary = text_map[nid]

        if nid not in vec_map:
            # Чистый FTS — FTS5 возвращает отрицательный bm25:
            # более отрицательный = сильнее совпадение.
            # Нормализуем: abs(bm25) / (1.0 + abs(bm25)) ∈ [0, 1), больше = лучше.
            bm25 = abs(fts_map[nid]["bm25_score"])
            score = bm25 / (1.0 + bm25)
            channels = "fts"
            similarity = None
        elif nid in fts_ids:
            # Оба канала — бустим векторный score
            score = vec_map[nid] * _BOOST
            channels = "both"
            similarity = vec_map[nid]
        else:
            # Чистый вектор
            score = vec_map[nid]
            channels = "vector"
            similarity = vec_map[nid]

        results.append({
            "id": nid,
            "title": title,
            "summary": summary,
            "score": round(score, 4),
            "similarity": round(similarity, 4) if similarity is not None else None,
            "channels": channels,
        })

    # Сортировка по убыванию score
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]
