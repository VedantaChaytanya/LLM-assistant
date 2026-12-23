#!/usr/bin/env python3
"""Пересчёт эмбеддингов для всех заметок — бэкфилл note_vectors."""

import os
import sys
import time
import sqlite3
import datetime
from array import array

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from embedder import embed_texts
from db_schema import init_schema
from planner import DB_PATH
BATCH_SIZE = 8
DIM = 1024


def main() -> None:
    print(f"База: {DB_PATH}")

    # Инициализация схемы (CREATE TABLE IF NOT EXISTS, триггеры)
    init_schema(DB_PATH)

    con = sqlite3.connect(DB_PATH)
    try:
        notes = con.execute(
            "SELECT id, title, summary FROM notes ORDER BY id"
        ).fetchall()
    finally:
        con.close()

    total = len(notes)
    if total == 0:
        print("Заметок нет — выход.")
        return

    print(f"Заметок: {total}")
    t0 = time.perf_counter()
    updated = 0

    for batch_start in range(0, total, BATCH_SIZE):
        batch = notes[batch_start : batch_start + BATCH_SIZE]
        batch_idx = batch_start // BATCH_SIZE + 1
        count = len(batch)

        # Строим пары (note, text) и фильтруем вместе — чтобы векторы
        # не «съезжали» к чужим note_id при пустых заметках.
        paired = [(n, f"{n[1] or ''}\n{n[2] or ''}".strip()) for n in batch]
        paired = [(n, t) for n, t in paired if t]

        if not paired:
            print(f"  [{batch_idx}/{(total + BATCH_SIZE - 1) // BATCH_SIZE}] "
                  f"пропуск {batch_start + 1}–{batch_start + count} (пустой текст)")
            continue

        filtered_notes, texts = zip(*paired)
        count_nonempty = len(texts)

        print(f"  [{batch_idx}/{(total + BATCH_SIZE - 1) // BATCH_SIZE}] "
              f"эмбеддим {count_nonempty} заметок ({batch_start + 1}–{batch_start + count})...")
        embeddings = embed_texts(texts)

        # Страховка: количество векторов == количеству непустых текстов
        if len(embeddings) != count_nonempty:
            raise RuntimeError(
                f"Ожидается {count_nonempty} векторов, получено {len(embeddings)}"
            )

        now = datetime.datetime.now(datetime.UTC).isoformat()
        db = sqlite3.connect(DB_PATH)
        try:
            for (note_id, _title, _summary), vec in zip(filtered_notes, embeddings):
                vec_blob = array("f", vec).tobytes()
                db.execute(
                    "INSERT OR REPLACE INTO note_vectors (note_id, vec, dim, updated_at) "
                    "VALUES (?, ?, ?, ?)",
                    (note_id, vec_blob, DIM, now),
                )
            db.commit()
        finally:
            db.close()

        updated += count_nonempty

    elapsed = time.perf_counter() - t0
    print(f"Готово за {elapsed:.1f} с. Обновлено {updated} векторов.")


if __name__ == "__main__":
    main()
