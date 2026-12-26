# STATUS — LLM-assistant

_Текущее состояние. Обновляется в конце каждой задачи; история — `docs/state.md`._

- **Обновлено:** 2026-12-26 · база: `cb05dfc` (`main`); аудит 21.12.2026 — по `324b103`
- **Стадия:** рабочий прототип / ранний MVP (1,5–2 из 4), не продукт.
- **Работает:** Flutter → `py_llm/src/server.py` (8123) → Ollama `qwen-fast` → SQLite; история переживает перезапуск; заметки; FTS5; векторный поиск `bge-m3`; гибрид; guards; CI Python зелёный.
- **Разрыв №1:** RAG не подключён к `/api/chat` — `assistant.answer()` не вызывает поиск, `sources` нет.
- **Разрыв №2:** нет памяти диалога — в модель идут только system + текущий вопрос.
- **Долг:** второй бэкенд `backend/` (FastAPI, 8000) заморожен, тесты от него зависят; eval-набор `test_dialogs.json` повреждён.
- **Сделано (шаг 1):**
  - `reindex_vectors.py` — выравнивание векторов с заметками (парная фильтрация, `RuntimeError`, закрытие соединения), тест `test_reindex_vectors.py`; коммит `8c2766c`;
  - `init_schema()` убран из горячего пути (`search_hybrid.py`, `vec_search.py`, `planner.py`, `guards.py`), удалена мёртвая `_check_facts_against_notes`, инициализация осталась в точках входа (`server.py:341`, `reindex_vectors.py:25`); тест `test_hot_path_no_init_schema.py`; коммит `f35ed10`;
  - пути и адреса из env (`cb05dfc`): `planner.py` — `DB_PATH` от `Path.home()`; `assistant.py` — `OLLAMA_URL`, `ASSISTANT_MODEL` (+ `rstrip("/")`); `embedder.py` — `OLLAMA_URL` + `/api/embed`; `agent.py` — `SERVER_URL`, `OLLAMA_URL`, `ASSISTANT_MODEL`, `TIMEOUT`, `MAX_STEPS` (int); пустые строки → дефолты; тест `test_env_config.py` (16); pytest 64 passed, ruff clean.
- **Сейчас (шаг 1, задача 4):** `server.py` — обернуть `assistant.answer()` в `/api/chat` (`server.py:190`) в `try/except` с ответом 500 `{"error": ...}` и логом; задача в `NEXT.md`.
- **Правила работы:** `AGENTS.md` · **Карта:** `PROJECT_MAP.md` · **Одна текущая задача:** `NEXT.md`
