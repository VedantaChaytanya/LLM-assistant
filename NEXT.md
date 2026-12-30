# NEXT — одна задача сейчас

**Задача (GigaCode): `[26]` Один бэкенд: убрать зависимость тестов от `backend/` и удалить замороженный второй сервер.** Шаг `[25]` eval-набор закрыт (`a179b05`). Сначала **Ask / read-only** — пришли план.

**Решения человека (30.12.2026):** вариант **A** — `backend/` удалить из репозитория (в истории git остаётся); `py_llm/scripts/mcp_assistant.py` **не трогаем** — пользователь им не пользуется.

## Как работать

1. **Ask / read-only:** покажи план (`файл:строка`, что меняется) и список тестов — на согласование. Ничего не редактируй до «ок».
2. После явного «ок» — **Agent**: правки только в перечисленных файлах.
3. Отчёт: `файл:строка` + цитата до/после, чем проверено, вывод тестов/линтера, SHA.

## Что подтверждено по коду (на `a179b05`)

- В репозитории **два сервера** с разными контрактами: `py_llm/src/server.py` (действующий, :8123, клиент ходит сюда) и `backend/main.py` (FastAPI, :8000, к Flutter не подключён, заморожен). В `git ls-files backend`: `Modelfile`, `Modelfile.fast`, `Modelfile.organize`, `main.py`. Локально НЕ в git: `.env`, `app.log`, `main.py.bak`, `__pycache__`.
- **Единственная зависимость тестов от `backend/`** — `py_llm/tests/test_sanitize.py:9–12`: добавляет `../../backend` в `sys.path` и делает `from main import sanitize_answer`. Таких тестов 7 (`test_sanitize_verdict_only`, `_with_content`, `_no_verdict`, `_content_with_word`, `_multiline_verdict`, `_empty_input`, `_case_insensitive`).
- **`sanitize_answer` продублирован:** `py_llm/src/assistant.py:82` и `backend/main.py:221`. В песочнице прогнали все 7 кейсов теста через `assistant.sanitize_answer` — результаты совпадают с тем, что ждёт тест (последняя строка «Вопрос answered: да, сегодня пятница.» не отбрасывается и т.п.). Проверено: замена импорта на `assistant.sanitize_answer` ничего не ломает.
- **`backend/main.py.bak`** — локальный untracked-файл, в `.gitignore` (строка 60) — в git не попадёт. Не трогать.
- **Другие ссылки на backend**, которые стоит привести в порядок в этом же плане (не обязательно трогать код):
  - `README.md:18–31` «Два бэкенда (важно)» таблица; `:42–48` «Возможности FastAPI-бэкенда»; `:83–100` запуск FastAPI и Termux — теперь только историческая часть;
  - `README.md:137` «`backend/` — FastAPI-приложение: гибридный RAG, Modelfiles»;
  - `py_llm/scripts/mcp_assistant.py` — смотрит на `localhost:8000/chat` (`message`) и `backend/notes.db`; **решением человека не трогаем** (он им не пользуется) — в отчёте отметить как известное противоречие, отдельной задачей;
  - `py_llm/src/db_schema.py:1` — докстринг «для server.py и backend/main.py».
- **CI** (`.github/workflows/ci.yml`) гоняет `pytest py_llm/tests/` и `ruff check py_llm/` — `backend/` в CI не проверяется. Поэтому удаление `backend/` тесты не сломает, если `test_sanitize.py` переведён на `assistant`.

## Что нужно сделать (план; пришли его в Ask с точными `файл:строка`)

### 1. `test_sanitize.py` — убрать зависимость от `backend/`

- Строки 9–12: убрать `sys.path.insert(..., "backend")` и `from main import sanitize_answer` → `from assistant import sanitize_answer` (путь `../src` уже добавлен строкой 7).
- Проверить, что все 7 тестов зелёные без `backend/`.

### 2. Судьба второго бэкенда — РЕШЕНО: вариант A (удалить из репозитория)

- Удалить из git: `backend/main.py`, `backend/Modelfile`, `backend/Modelfile.fast`, `backend/Modelfile.organize` (`git rm ...`). В истории git (`a179b05` и раньше) они остаются.
- Это удаление файлов в репо — выполнять только в режиме **Agent** после явного «ок» человека.
- Локальные untracked-файлы (`backend/main.py.bak`, `backend/.env`, `backend/app.log`, `backend/__pycache__`) остаются на диске, в git не попадут; их не удалять и не коммитить (`.gitignore` не менять). Упомянуть в отчёте.
- После удаления поправить README: убрать/пометить как исторический раздел «Два бэкенда», убрать впечатление, что FastAPI-бэкенд — вариант запуска; один сервер — `py_llm/src/server.py`, порт 8123.

### 3. `mcp_assistant.py` — РЕШЕНО: не трогать

- Пользователь этим скриптом не пользуется. Файл не менять; в отчёте — одна строка «`mcp_assistant.py` — вне задачи, не трогал». Пометку о нём можно добавить в README (если там уже есть раздел о скриптах) — на усмотрение, отдельным пунктом плана.

### 4. Мелочи в документах

- `db_schema.py:1` — докстринг «для server.py и backend/main.py» → «для server.py» (после удаления `backend`).
- `README.md` — актуализировать под один бэкенд: убрать таблицу «Два бэкенда» (:18–31) и раздел «Возможности FastAPI-бэкенда» (:42–48) либо заменить одной строкой «FastAPI-бэкенд удалён из репозитория 30.12.2026, в истории git остался»; убрать шаг 6 «FastAPI-версия» из запуска (:81–87); в Termux-плане (:89–102) убрать FastAPI-инструкции, оставить план «клиент на телефоне → сервер на ПК по LAN»; строку :137 «`backend/` — FastAPI-приложение…» убрать или заменить пометкой об удалении; в «Дорожной карте» (:147) «Сведение бэкендов» можно отметить `[x]`. Остальное не переписывать.
- `PROJECT_MAP.md` — упоминания `backend/main.py` (строки 39, 57, 136, 145): пометить «удалён из репо в `[26]`»; в строке 145 (`test_sanitize.py`) написать, что тест импортирует `assistant.sanitize_answer`. Другие разделы не переписывать.
- `init_fts.py:9` (комментарий «как в backend/main.py») — не трогать, вне задачи; упомянуть в отчёте.

## Границы

- Можно менять: `py_llm/tests/test_sanitize.py`, `README.md`, `PROJECT_MAP.md`, `py_llm/src/db_schema.py` (только докстринг), удалять `backend/**` (вариант A). `py_llm/scripts/mcp_assistant.py` — **не трогать**.
- **Не менять:** логику `assistant.py`/`server.py`/`search_hybrid.py`/`guards.py`/`planner.py`, `lib/**`, `docs/specs/`, `docs/architecture_agents_ramayana*`, `docs/plan_steps_v2.md`, `docs/mirror_of_habits.txt`; не добавлять зависимостей; схему БД не менять.
- Удаление `backend/` — только после явного «ок» человека (это удаление файлов в репо).

## Готово, когда

- `py -3 -m ruff check py_llm/ --output-format=concise` — чисто; `pytest py_llm/tests --collect-only` — 99 collected (без изменений числа); все зелёные; `test_sanitize.py` не требует `backend/`.
- В отчёте — перечень удалённых/изменённых файлов, `git show --stat`, SHA, и явно: живого прогона не было / был (какой).
- README больше не отправляет пользователя запускать мёртвый FastAPI-бэкенд.

## После этой задачи

Шаг 3 (долг): logging вместо print, N+1 в `/digest`, `ThreadingHTTPServer`, единый обработчик ошибок `/api/chat`, CI; затем — полный baseline eval (2 fallback: id 3, 15) и агентный контур.
Кандидаты из внешнего обзора GPT 6.2 sol (проверены по коду, см. `FINDINGS-gpt-review.md`):
`extract_note` превращает строку `"false"` в `True` (`assistant.py:190`); `note_vectors`
не обновляется при вставке заметки (только ручной `reindex_vectors.py`); окна «Зеркала»
перекрываются на границе (`mirror_screen.dart:166–167, 200–210`); `ttft` — не время
первого токена (`stream: False`). Позже: `conversation_id` и перенос записи истории на
сервер (один владелец `chat.db`), показ `sources` в клиенте.
