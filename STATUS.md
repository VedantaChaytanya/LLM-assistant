# STATUS — LLM-assistant

_Текущее состояние. Обновляется в конце каждой задачи; история — `docs/state.md`._

- **Обновлено:** 2026-12-27 · база: `05b22a4` (`main`); аудит 21.12.2026 — по `324b103`
- **Стадия:** рабочий прототип / ранний MVP (1,5–2 из 4), не продукт.
- **Работает:** Flutter → `py_llm/src/server.py` (8123) → Ollama `qwen-fast` → SQLite; история переживает перезапуск; заметки; FTS5; векторный поиск `bge-m3`; гибрид; guards; RAG в чате (`sources`) — в т.ч. на вопросах со знаками препинания (фикс `05b22a4`); CI Python зелёный.
- **Разрыв №1 (закрыт):** RAG подключён к `/api/chat` — `assistant.answer()` вызывает `hybrid_search`, кладёт найденные заметки в промпт и возвращает `sources` (`068c808`). Живая проверка 27.12 нашла баг FTS на `? : . !` — исправлено (`05b22a4`), живая проверка после фикса прошла.
- **Разрыв №2:** нет памяти диалога — в модель идут только system + текущий вопрос; история `chats` не читается.
- **Долг:** второй бэкенд `backend/` (FastAPI, 8000) заморожен, тесты от него зависят; eval-набор `test_dialogs.json` повреждён; порог RAG (0.4) не калиброван; клиент `sources` пока не показывает.
- **Сделано (шаг 1, стабилизация — закрыт):**
  - `reindex_vectors.py` — выравнивание векторов с заметками; `test_reindex_vectors.py`; коммит `8c2766c`;
  - `init_schema()` убран из горячего пути, удалена мёртвая `_check_facts_against_notes`; `test_hot_path_no_init_schema.py`; коммит `f35ed10`;
  - env-настройки (`planner` DB_PATH от `Path.home()`, `OLLAMA_URL`, `ASSISTANT_MODEL`, `SERVER_URL`, `TIMEOUT`, `MAX_STEPS`); `test_env_config.py` (16); коммит `cb05dfc`;
  - `server.py` — `assistant.answer()` в `/api/chat` в `try/except` → 500 `{"error"}` + traceback; `test_server_chat_error.py` (4); коммиты `4bbfc9c`, `1a47f6f`;
  - Flutter-клиент: `chat_reply.dart` (`parseChatReply`/`parseChatError`), статусы `ok`/`error`/`guard_failed`/`fallback`, метки в пузыре, `error_msg` в БД и истории; `test/chat_reply_test.dart` (11); коммит `16732d2`.
- **Сделано (шаг 2):**
  - `[23]` RAG в `/api/chat` (`068c808`): в `assistant.answer()` — поиск `hybrid_search(question, top_k=10)`, фильтр `score >= RAG_THRESHOLD` (0.4), `[:RAG_TOP_K]` (3), блок «Найденные заметки» в user-сообщении, `user_content` в обоих `_chat` (retry сохраняет заметки), `sources` (id/title/score) в ответе, `sources=[]` при fallback, ошибка поиска ловится (`# noqa: BLE001`) и не роняет чат; тесты `test_rag_chat.py` (6) + патч `hybrid_search` в фикстуре `test_guards.py`; pytest 74 passed, ruff clean.
- **Сделано (шаг 3):**
  - `[23.1]` фикс FTS-санитайзера (`05b22a4`): `_sanitize_fts` теперь `_WORD_RE = re.compile(r"\w+", re.UNICODE)` → слова в нижнем регистре через `" OR "`; `hybrid_search` и `/search` (FTS чатов) не выполняют `MATCH` при пустом результате; `q_escaped.replace('"','""')` убран. Тесты `test_fts_sanitize.py` (8) и `test_fts_search_endpoint.py` (2). **pytest: 80 passed, 4 skipped** (skip — `test_smoke.py` 4 теста: Ollama не отвечал на 11434 во время прогона; всего 84). ruff clean.
  - **Живая проверка после фикса (27.12, копия `chat.db`, временная Ollama на 11436 с `D:\ollama_models`):** «Когда дедлайн по проекту и что с ним?» → гибрид нашёл 10 (`top: 20, 23, 28`), `sources` = 3 (`Перенесение дедлайна по проекту`, `Работа с проектом до ночи`, `Не успевает закрыть задачу по проекту`), ответ «Дедлайн по проекту перенесли на неделю.», `source=ollama`, `guard_failed=false`; «спина болит: что делать?» → top `id=21` `Болит спина…`; ошибок `[RAG] поиск упал` нет.
- **Окружение:** Ollama 0.40.26: при обычном запуске её сервер видел только `sb_model` (в логе `OLLAMA_MODELS=C:\Users\Boss\.ollama\models`), хотя в пользовательской переменной `OLLAMA_MODELS=D:\ollama_models`, где лежат `qwen-fast`, `qwen-organize`, `bge-m3`, `qwen2.5:1.5b`. Чтобы взять модели проекта: выйти из Ollama в трее и `ollama serve` в окне, где `$env:OLLAMA_MODELS="D:\ollama_models"` (проверено: так видны все модели). На 16:20 порт 11434 не отвечал (Ollama была остановлена).
- **Сейчас (шаг 4):** `[24]` память диалога — последние реплики в контекст `/api/chat`; задача в `NEXT.md`.
- **Правила работы:** `AGENTS.md` · **Карта:** `PROJECT_MAP.md` · **Одна текущая задача:** `NEXT.md`
