# STATUS — LLM-assistant

_Текущее состояние. Обновляется в конце каждой задачи; история — `docs/state.md`._

- **Обновлено:** 2026-12-27 · база: `068c808` (`main`); аудит 21.12.2026 — по `324b103`; живая проверка RAG 27.12
- **Стадия:** рабочий прототип / ранний MVP (1,5–2 из 4), не продукт.
- **Работает:** Flutter → `py_llm/src/server.py` (8123) → Ollama `qwen-fast` → SQLite; история переживает перезапуск; заметки; FTS5; векторный поиск `bge-m3`; гибрид; guards; RAG в чате (`sources`); CI Python зелёный.
- **Разрыв №1 (закрыт 27.12, но с багом):** RAG подключён к `/api/chat` — `assistant.answer()` вызывает `hybrid_search`, кладёт найденные заметки в промпт и возвращает `sources`. Живая проверка выявила: на вопросах со знаками `? : . !` поиск падает (`_sanitize_fts`) → `sources=[]`. Фикс — `[23.1]` в `NEXT.md`.
- **Разрыв №2:** нет памяти диалога — в модель идут только system + текущий вопрос; история `chats` не читается.
- **Долг:** второй бэкенд `backend/` (FastAPI, 8000) заморожен, тесты от него зависят; eval-набор `test_dialogs.json` повреждён; порог RAG (0.4) не калиброван; клиент `sources` пока не показывает.
- **Сделано (шаг 1, стабилизация — закрыт):**
  - `reindex_vectors.py` — выравнивание векторов с заметками; `test_reindex_vectors.py`; коммит `8c2766c`;
  - `init_schema()` убран из горячего пути, удалена мёртвая `_check_facts_against_notes`; `test_hot_path_no_init_schema.py`; коммит `f35ed10`;
  - env-настройки (`planner` DB_PATH от `Path.home()`, `OLLAMA_URL`, `ASSISTANT_MODEL`, `SERVER_URL`, `TIMEOUT`, `MAX_STEPS`); `test_env_config.py` (16); коммит `cb05dfc`;
  - `server.py` — `assistant.answer()` в `/api/chat` в `try/except` → 500 `{"error"}` + traceback; `test_server_chat_error.py` (4); коммиты `4bbfc9c`, `1a47f6f`;
  - Flutter-клиент: `chat_reply.dart` (`parseChatReply`/`parseChatError`), статусы `ok`/`error`/`guard_failed`/`fallback`, метки в пузыре, `error_msg` в БД и истории; `test/chat_reply_test.dart` (11); коммит `16732d2`.
- **Сделано (шаг 2):**
  - `[23]` RAG в `/api/chat` (`068c808`): в `assistant.answer()` — поиск `hybrid_search(question, top_k=10)`, фильтр `score >= RAG_THRESHOLD` (0.4), `[:RAG_TOP_K]` (3), блок «Найденные заметки» в user-сообщении, `user_content` в обоих `_chat` (retry сохраняет заметки), `sources` (id/title/score) в ответе, `sources=[]` при fallback, ошибка поиска ловится (`# noqa: BLE001`) и не роняет чат; тесты `test_rag_chat.py` (6) + патч `hybrid_search` в фикстуре `test_guards.py`; pytest **74 passed**, ruff clean. Живая проверка 27.12 выявила баг — см. ниже.
- **Живая проверка RAG 27.12 (копия `chat.db`, временная Ollama на `D:\ollama_models`):** НАЙДЕН БАГ. На вопросе «Когда дедлайн по проекту и что с ним?» `hybrid_search` падает `OperationalError: fts5: syntax error near "?"`; `answer()` ловит исключение → `sources=[]`, модель отвечает без заметок. Причина: `_sanitize_fts` (`search_hybrid.py:22`) не убирает `? : . , !` и прочие; FTS5 на них падает. Без знаков препинания RAG работает (найдено 4 заметки → в ответе `sources` с 3 id). Тот же `_sanitize_fts` ломает FTS-чаты в `/search`. Задача-фикс — `[23.1]` в `NEXT.md`.
- **Окружение:** Ollama 0.40.26 запущена (порт 11434), но её сервер видит только `sb_model` — в логе `OLLAMA_MODELS=C:\Users\Boss\.ollama\models`; модели проекта (`qwen-fast`, `qwen-organize`, `bge-m3`, `qwen2.5:1.5b`) лежат в `D:\ollama_models` (прописано в пользовательской переменной `OLLAMA_MODELS`). Нужно перезапустить Ollama (выйти из трея и запустить `ollama serve` с `OLLAMA_MODELS=D:\ollama_models`), чтобы она их увидела — проверено временным сервером на порту 11436: все модели видны, поиск/ответ работают.
- **Сейчас (шаг 3):** `[23.1]` фикс FTS-санитайзера (RAG на обычных вопросах с знаками препинания) — `NEXT.md`. Память диалога — черновик в `NEXT-dialog-memory-draft.md`, следующая после фикса.
- **Правила работы:** `AGENTS.md` · **Карта:** `PROJECT_MAP.md` · **Одна текущая задача:** `NEXT.md`


