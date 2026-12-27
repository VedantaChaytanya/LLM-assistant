# STATUS — LLM-assistant

_Текущее состояние. Обновляется в конце каждой задачи; история — `docs/state.md`._

- **Обновлено:** 2026-12-26 · база: `16732d2` (`main`); аудит 21.12.2026 — по `324b103`
- **Стадия:** рабочий прототип / ранний MVP (1,5–2 из 4), не продукт.
- **Работает:** Flutter → `py_llm/src/server.py` (8123) → Ollama `qwen-fast` → SQLite; история переживает перезапуск; заметки; FTS5; векторный поиск `bge-m3`; гибрид; guards; CI Python зелёный.
- **Разрыв №1:** RAG не подключён к `/api/chat` — `assistant.answer()` не вызывает поиск, `sources` нет.
- **Разрыв №2:** нет памяти диалога — в модель идут только system + текущий вопрос.
- **Долг:** второй бэкенд `backend/` (FastAPI, 8000) заморожен, тесты от него зависят; eval-набор `test_dialogs.json` повреждён.
- **Сделано (шаг 1, стабилизация — закрыт):**
  - `reindex_vectors.py` — выравнивание векторов с заметками; тест `test_reindex_vectors.py`; коммит `8c2766c`;
  - `init_schema()` убран из горячего пути, удалена мёртвая `_check_facts_against_notes`; тест `test_hot_path_no_init_schema.py`; коммит `f35ed10`;
  - env-настройки (`planner` DB_PATH от `Path.home()`, `OLLAMA_URL`, `ASSISTANT_MODEL`, `SERVER_URL`, `TIMEOUT`, `MAX_STEPS`); тест `test_env_config.py` (16); коммит `cb05dfc`;
  - `server.py` — `assistant.answer()` в `/api/chat` в `try/except` → 500 `{"error"}` + traceback; тест `test_server_chat_error.py` (4); коммиты `4bbfc9c`, `1a47f6f`;
  - Flutter-клиент: `chat_reply.dart` (`parseChatReply`/`parseChatError`), статусы `ok`/`error`/`guard_failed`/`fallback`, метки в пузыре, `error_msg` в БД и истории; `test/chat_reply_test.dart` (11); коммит `16732d2`; pytest 68 passed, flutter test 11 + 1 passed, анализ — 3 pre-existing deprecation в `mirror_*.dart`.
- **Сейчас (шаг 2):** `[23]` RAG в `/api/chat` — `hybrid_search` в `assistant.answer()`, порог релевантности, `sources` в ответе; задача в `NEXT.md`.
- **Правила работы:** `AGENTS.md` · **Карта:** `PROJECT_MAP.md` · **Одна текущая задача:** `NEXT.md`
