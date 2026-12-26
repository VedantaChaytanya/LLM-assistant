# NEXT — одна задача сейчас

**Задача (GigaCode): пути и адреса — из окружения, а не из кода.** Закрыты `reindex_vectors` (`8c2766c`) и `init_schema` (`f35ed10`). Это следующая задача шага 1.

## Как работать
1. Сначала **Ask / read-only**: покажи план (`файл:строка`, что меняется) и тесты — на согласование человеку.
2. После явного «ок» — **Agent**: правки только в перечисленных файлах. Один коммит.

## Что подтверждено по коду (проверено на `f35ed10`)
- **`planner.py:16`** — `DB_PATH = os.environ.get("ASSISTANT_DB_PATH", r"C:\Users\Boss\Documents\chat.db")`: переменная окружения уже читается, но запасной путь зашит под конкретного пользователя. Нужно: `Path.home() / "Documents" / "chat.db"` (или `os.path.expanduser("~")` — как в `backend/main.py:25–28`), чтобы работало у любого пользователя Windows.
- **`assistant.py:16`** — `OLLAMA_URL = "http://localhost:11434"` зашит; `DEFAULT_MODEL` (17) и `DEFAULT_KEEP_ALIVE` (18) — сейчас читается из env только `ASSISTANT_KEEP_ALIVE`. `OLLAMA_URL` — в env (`OLLAMA_URL`, как в `backend/main.py:29`); модель — по желанию (`ASSISTANT_MODEL`/`OLLAMA_MODEL`, с текущим значением по умолчанию).
- **`embedder.py:10`** — `OLLAMA_URL = "http://127.0.0.1:11434/api/embed"` зашит (а `EMBED_MODEL` на строке 8 уже читается из env `EMBED_MODEL`). Нужно: базовый `OLLAMA_URL` из env + `/api/embed`; по умолчанию — как сейчас.
- **`agent.py:9–13`** — пять зашитых констант: `SERVER_URL`, `OLLAMA_URL`, `MODEL`, `TIMEOUT`, `MAX_STEPS`. Читать из env с текущими значениями по умолчанию (имена — на ваше усмотрение, но задокументируй).
- `backend/main.py:25–29` — уже правильный образец: `DB_PATH` через `ASSISTANT_DB_PATH` + `PATH.home()`, `OLLAMA_URL` из env. **Этот файл не трогать** (заморожен).
- `py_llm/scripts/mcp_assistant.py:7` — мёртвый скрипт с чужим путём и `body`; в эту задачу не входит, не трогать (кандидат на удаление отдельно).
- `server.py:342–343` — `host, port = "127.0.0.1", 8123` — оставить как есть (это точка входа сервера; менять в этой задаче не нужно).
- `lib/main.dart:15–18` — `kBackendUrl` уже читается из `--dart-define=BACKEND_URL` — клиент уже настроен, не трогать.

## Что нужно сделать
1. `planner.py`: запасной путь к БД — от домашней папки пользователя (`Path.home() / "Documents" / "chat.db"`), переменная `ASSISTANT_DB_PATH` остаётся главной. Поведение по умолчанию на вашей машине не должно измениться.
2. `assistant.py`: `OLLAMA_URL` читать из env (по умолчанию `http://localhost:11434`); при желании — имя модели из env.
3. `embedder.py`: `OLLAMA_URL` собирать из env-базы (по умолчанию `http://127.0.0.1:11434`) + `/api/embed`. Не ломать текущее поведение по умолчанию и сообщение об ошибке (`:32`).
4. `agent.py`: `SERVER_URL`, `OLLAMA_URL`, `MODEL`, `TIMEOUT`, `MAX_STEPS` — из env с текущими значениями по умолчанию. `TIMEOUT`/`MAX_STEPS` привести к числу (`int`/`float`) с безопасным разбором (не падать от пустой строки).
5. **Важно про импорт во время тестов:** значения читаются при импорте модуля (как `EMBED_MODEL`/`DEFAULT_KEEP_ALIVE` уже сделано). Не усложняй; главное — чтобы существующие тесты (патчат `DB_PATH`, `embed_texts`) не сломались. Если для тестов удобнее читать env в момент вызова — обоснуй, но не переписывай чужие тесты.
6. **Тесты** на новое поведение (без сети и без реального Ollama):
   - `planner`: при `ASSISTANT_DB_PATH` — берётся он; без переменной — путь заканчивается на `Documents/chat.db` и строится от домашней папки (проверь через `importlib.reload` или прямой вызов функции, если решишь оставить else-ветку в helper).
   - `embedder`: при `OLLAMA_URL=http://example:9999` собранный адрес — `http://example:9999/api/embed`; без переменной — прежний.
   - `assistant` / `agent`: env меняет значения. Для тестов модулей с импортным чтением env — `monkeypatch.setenv` + `importlib.reload`.
   - Один-два теста достаточно; главное — они реально проверяют env-ветку.

## Границы
- Не менять: `server.py`, `search_hybrid.py`, `vec_search.py`, `guards.py`, `db_schema.py`, `reindex_vectors.py`, `lib/**`, `backend/**`, `docs/specs/`, «Рамаяну», «Зеркало», eval-набор.
- Не добавлять новых зависимостей (только stdlib: `os`, `pathlib`).
- Не менять значения по умолчанию — на вашей машине всё должно работать как раньше.
- Один коммит: `chore: read DB path and Ollama URLs from environment`.

## Готово, когда
- `python -m pytest py_llm/tests -q` — все зелёные (48 + новые).
- `python -m ruff check py_llm/ --output-format=concise` — чисто.
- В отчёте: `файл:строка` + цитата до/после по каждому изменению, какие env-переменные и их значения по умолчанию, вывод тестов и линтера, SHA коммита.
- Живая проверка на вашей машине: сервер стартует, `/api/chat` отвечает как раньше (если Ollama/Flutter запущены) — отметить в отчёте, что проверено, а что нет.

## После этой задачи
Следующая — `try/except` вокруг `assistant.answer()` в `server.py`, затем клиент (`guard_failed`/fallback явно), затем `[23]` RAG в `/api/chat` и память диалога. Переписать `NEXT.md` под одну из них.
