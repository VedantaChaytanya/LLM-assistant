# Отчёт: задача [21] шаг 1 — багфикс №3, инициализация схемы

**Дата:** 2026-12-12
**Баг:** `sqlite3.OperationalError: no such table: note_vectors`

## Причина

`reindex_vectors.py` подключался к БД напрямую через `sqlite3.connect()` и сразу
делал `SELECT FROM notes` и `INSERT INTO note_vectors` — но ни разу не вызывал
`init_schema()`, который создаёт таблицы и триггеры.

`server.py` (строка 270) вызывает `init_schema(DB_PATH)` при старте — поэтому при
работе через сервер всё работало, а при прямом запуске скрипта — нет.

## Решение

Добавить вызов `init_schema()` в начало каждого скрипта, который работает с БД.

## Изменения

### py_llm/src/reindex_vectors.py

| Было | Стало |
|------|-------|
| Без импорта db_schema | `from db_schema import init_schema` (строка 15) |
| Сразу `con = sqlite3.connect(DB_PATH)` | `init_schema(DB_PATH)` перед подключением (строка 26) |

### py_llm/src/vec_search.py

| Было | Стало |
|------|-------|
| Без импорта db_schema | `from db_schema import init_schema` (строка 13) |
| Сразу `con = sqlite3.connect(db_path)` | `init_schema(db_path)` перед подключением (строка 42) |

## Почему init_schema безопасен

- `init_schema` использует `CREATE TABLE IF NOT EXISTS` — повторный вызов не ломает БД
- Триггеры тоже `CREATE TRIGGER IF NOT EXISTS`
- Разовый бэкфилл FTS (`INSERT OR IGNORE`) — безопасен при повторном вызове
- Вызов `init_schema` на каждый вход — паттерн, используемый в `server.py` (строка 270)

## Консистентность

Теперь все три компонента, работающие с note_vectors, гарантируют инициализацию:
1. `server.py` — `init_schema()` при запуске (строка 270)
2. `reindex_vectors.py` — `init_schema()` в начале `main()` (строка 26)
3. `vec_search.py` — `init_schema()` в начале `search_by_vector()` (строка 42)
