# Отчёт: задача [21] шаг 1 — векторный слой над заметками

**Дата:** 2026-12-12
**Статус:** код написан, живая проверка требует запущенного Ollama с bge-m3

## Что создано

### 1. py_llm/src/embedder.py
- Функция `embed_texts(texts: list[str]) -> list[list[float]]`
- POST на `http://127.0.0.1:11434/api/embed`
- Тело: `{"model": EMBED_MODEL, "input": texts}`, модель из `os.environ.get("EMBED_MODEL", "bge-m3")`
- При недоступности Ollama — `RuntimeError` с понятным сообщением (не тихий pass)
- Ответ парсится из `.embeddings`, проверяется `len == 1024`

### 2. py_llm/src/db_schema.py (изменения)
- Добавлена таблица `note_vectors`:
  ```sql
  CREATE TABLE IF NOT EXISTS note_vectors (
      note_id INTEGER PRIMARY KEY,
      vec BLOB NOT NULL,
      dim INTEGER NOT NULL,
      updated_at TEXT,
      FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
  )
  ```
- `CREATE TABLE IF NOT EXISTS` — без DROP
- Триггер `notes_vd` — при удалении заметки удаляется её вектор (CASCADE на уровне БД + явный триггер)
- Вектор при вставке заметки НЕ считается — индексируем отдельно через reindex_vectors.py

### 3. py_llm/src/reindex_vectors.py
- Читает все заметки из `notes` (текст = `title + summary`)
- Считает эмбеддинги через `embedder.embed_texts()` пакетами по 8
- Пишет `INSERT OR REPLACE` в `note_vectors`
- Прогресс `N/M` в консоль, общий замер времени в конце
- Путь БД через `ASSISTANT_DB_PATH` (дефолт: `~/Documents/chat.db`)

### 4. py_llm/src/vec_search.py
- Функция `search_by_vector(query_text: str, top_k: int = 5) -> list[tuple[int, float]]`
- Эмбеддинг запроса → косинусная близость ко всем векторам `note_vectors`
- Чистый Python (заметок < 100 — цикл достаточен)
- Возвращает `(note_id, score)`, сортировка по убыванию score
- **Эндпоинт НЕ добавлен** — гибридный поиск и эндпоинт это задача [22]

### 5. py_llm/src/__init__.py
- Создан пустой файл для корректной работы пакета

## Проверки кодом

- `db_schema.py`: подтверждено, что `init_schema` использует `CREATE TABLE IF NOT EXISTS` для notes и chats, без DROP; триггеры FTS5 на месте (ai/au/ad для notes, ai/au/ad для chats).
- `embedder.py`: `EMBED_MODEL` берётся из `os.environ.get("EMBED_MODEL", "bge-m3")`; URL = `http://127.0.0.1:11434/api/embed`; ответ парсится из `body["embeddings"]`; проверка `len(vec) != 1024`.
- `reindex_vectors.py`: текст для эмбеддинга = `title + summary`; батч = 8; `INSERT OR REPLACE`; прогресс `[{batch_idx}/{total_batches}]`; замер `time.perf_counter()`.
- `vec_search.py`: `_cosine_sim` — dot / (norm_a * norm_b); `search_by_vector` читает `note_vectors`, сортирует по убыванию, возвращает `[:top_k]`.

## Что дальше

- [22] RAG-гибрид: векторный поиск + FTS, эндпоинт /search с гибридом
- [23] Сборка RAG в ответы ассистента

## Известные ограничения

- bge-m3 должен быть установлен в Ollama (`ollama pull bge-m3`)
- Эмбеддинги не пересчитываются автоматически при изменении заметки — нужен ручной запуск `reindex_vectors.py` или вызов из кода
