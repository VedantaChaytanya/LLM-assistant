# PROJECT_MAP — проверенная карта проекта LLM-assistant

_Составлено 2026-12-22 по коду GitHub `main`, коммит `5cf8d55` (после гигиены, до шага 1). Строки указаны на этот коммит; при правках кода сверяйте номера._

## 1. Что это

Локальный офлайн-ассистент для Windows: Flutter-клиент с тремя вкладками (Чат, Заметки, Зеркало), Python-сервер на `http.server`, Ollama (генерация `qwen-fast`, эмбеддинги `bge-m3`), SQLite `Documents\chat.db` (FTS5 + векторы).

## 2. Схема потоков

```text
Flutter (lib/main.dart, notes_screen.dart, mirror_screen.dart)
 │   ├─ POST /api/chat {"text"} ───► server.py:185 ─► assistant.answer() ─► Ollama /api/chat
 │   ├─ GET  /notes, POST /organize, /note_feedback ─► server.py ─► SQLite (notes)
 │   ├─ GET  /search, /plan, /digest, POST /search/semantic (клиент может вызывать, но UI их сейчас не использует)
 │   └─ DIRECT SQLite: chat.db (чтение истории/заметок, запись chats) ─► Documents\chat.db

py_llm/src/server.py :8123 (HTTPServer, глобальный Assistant() строка 16)
 ├─ assistant.py ─ guards.py (guard_rerun, guard_facts)
 ├─ search_hybrid.py:31 ─ vec_search.py:29 ─ embedder.py ─► Ollama /api/embed
 ├─ planner.py:42 (generate_plan) ─► SQLite
 └─ db_schema.py (init_schema — вызывается в server.py:341 при старте и ещё в 4 местах горячего пути)

agent.py — отдельный CLI-агент (не импортируется server.py):
   читает /notes, /search, /digest на 8123, сам вызывает Ollama /api/chat (read-only, max 5 шагов)

backend/main.py — FastAPI :8000, НЕ подключён к Flutter; свои /chat и /health, свой RAG (RRF).
   Заморожен. Импортирует только db_schema. Тесты py_llm от него зависят (test_sanitize.py:12).
```

## 3. Модули

| Файл | Роль | Статус |
|---|---|---|
| `py_llm/src/server.py` | HTTP-мост порт 8123: `/notes`, `/search`, `/plan`, `/digest`, `/api/chat`, `/api/extract`, `/warmup`, `/organize`, `/note_feedback`, `/search/semantic` | работает |
| `py_llm/src/assistant.py` | `Assistant._chat`, `.answer` (98), `.extract_note` (140); system-промпт, fallback, sanitize | работает |
| `py_llm/src/guards.py` | `guard_rerun` (288), `guard_facts` (315), `run_guards` (344); `_check_facts_against_notes` (225) — мёртвый код | работает |
| `py_llm/src/search_hybrid.py` | `hybrid_search` (31): FTS5 + векторы, буст 2.0 | работает |
| `py_llm/src/vec_search.py` | `search_by_vector` (29): косинус по `note_vectors` | работает |
| `py_llm/src/embedder.py` | `embed_texts`: Ollama `/api/embed`, модель `bge-m3` | работает |
| `py_llm/src/planner.py` | `generate_plan` (42), `DB_PATH` (18) | работает |
| `py_llm/src/db_schema.py` | `init_schema` (5): таблицы chats, notes, notes_fts, chats_fts, note_vectors, триггеры | работает |
| `py_llm/src/reindex_vectors.py` | разовый бэкфилл `note_vectors`; **баг**: `zip(batch, embeddings)` после фильтра `texts` (48–62) | чинить шагом 1 |
| `py_llm/src/agent.py` | CLI-цикл read-only с tool calling; к серверу/клиенту не подключён | есть, не в UI |
| `py_llm/src/fence.py`, `trust_levels.py` | скелеты, никем не импортируются | мёртвые |
| `backend/main.py` | FastAPI :8000, альтернативный RAG с RRF, `/chat` + `/health` | заморожен, не подключён |
| `lib/main.dart` | `MyApp`, вкладки, `ChatScreen` (kBackendUrl 15–18; история/запись в `chat.db` 88–89; `/api/chat` 173–185) | работает; `guard_failed` не читается (184–185) |
| `lib/notes_screen.dart` | список/организация заметок: `/notes`, `/organize`, `/note_feedback` | работает |
| `lib/mirror_screen.dart`, `mirror_main.dart` | «Зеркало»: читает `chat.db` read-only (91–92), темы — заглушка `topics` (18) | демо |
| `lib/services/assistant_api.dart` | класс `AssistantApi`, никем не импортируется | мёртвый |

## 4. Что главное знать

- **RAG не подключён к чату:** `assistant.answer()` (assistant.py:105–108) шлёт `[system, user]` без поиска и без истории; `sources` в ответе нет.
- **Клиент игнорирует** `guard_failed`, `guards`, `source` (lib/main.dart:184–185): fallback-эхо показывается как обычный ответ.
- **`init_schema()`** вызывается: `server.py:341` (старт — правильно), `search_hybrid.py:41`, `vec_search.py:39`, `guards.py:199` (через `_notes_text_and_stems`, только при отрицании в ответе), `guards.py:230` (мёртвая функция `_check_facts_against_notes`), `planner.py:65`, `reindex_vectors.py:25`.
- **Путь к БД:** `planner.py:18` — `ASSISTANT_DB_PATH` уже читается, но fallback зашит: `C:\Users\Boss\Documents\chat.db`; Flutter открывает `Documents\chat.db` через `getApplicationDocumentsDirectory` (main.dart:87–88).
- **URL Ollama:** `assistant.py:16` и `embedder.py:10` зашиты; `backend/main.py:29` читает `OLLAMA_URL` из env.
- **Противоречия в старой документации:** README пишет «CI — в планах» (CI уже есть), `state.md` — 4/8 ГБ и разные «следующие шаги». Смотреть на код и `STATUS.md`, не на `state.md`.

## 5. Где что искать (карта файлов)

- Запуск: `ollama serve` → `python py_llm/src/server.py` → `flutter run -d windows`.
- Конфиг/пути: `planner.py` (DB_PATH), `db_schema.py` (схема), `embedder.py` (модель/URL эмбеддингов).
- Тесты: `py_llm/tests/test_guards.py`, `test_planner.py`, `test_smoke.py` (требуют Ollama), `test_sanitize.py` (импортирует `backend/`), `run_eval.py`, `test_dialogs.json`, `test_prompt_time.py`.
- CI: `.github/workflows/ci.yml` (ruff + py_compile + pytest; триггер по `py_llm/**` и `.github/workflows/**`).
- Правила работы: `AGENTS.md`, текущая сводка: `STATUS.md`, текущая задача: `NEXT.md`.
