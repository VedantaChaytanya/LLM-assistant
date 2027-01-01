# NEXT — одна задача сейчас

**Задача (GigaCode): `[28]` Устойчивость `do_POST`: битый JSON в `/note_feedback` и сбой `load_recent_history()` в `/api/chat`.** Шаг `[27]` закрыт (`9dc4323` + `49bc188`). Сначала **Ask / read-only** — пришли план.

## Как работать

1. **Ask / read-only:** покажи план (`файл:строка`, что меняется) и список тестов — на согласование. Ничего не редактируй до «ок».
2. После явного «ок» — **Agent**: правки только в перечисленных файлах.
3. Отчёт: `файл:строка` + цитата до/после, чем проверено, вывод тестов/линтера, SHA, `git show --stat`.

## Что подтверждено по коду (на `49bc188`; `server.py` с `d646d0e` не менялся)

- `server.py:60–66` `_read_json()` при `json.JSONDecodeError` возвращает `None`; пустое тело → `{}`.
- `server.py:316–321` (`/note_feedback`): `data = self._read_json()` → сразу `note_id = data.get("note_id")`. Если `data is None` (битый JSON) или не словарь (например, `[]`), будет `AttributeError`, которое не ловится в `do_POST` — клиент не получит ответа.
- Остальные POST-обработчики проверяют `data` (`/api/chat:220`, `/api/extract:233`, `/search/semantic:334`), а `/note_feedback` — нет.
- `server.py:223–225` (`/api/chat`): `history = load_recent_history()` стоит **до** `try` (`:224`). `load_recent_history` ловит только `sqlite3.Error`; любое другое исключение вылетит из `do_POST`. Перенос этой строки внутрь существующего `try` даёт штатный ответ 500 `{"error": ...}`.
- `approve` в `/note_feedback` сейчас no-op, но менять это в `[28]` **не нужно** — отдельное решение по схеме БД.

## Что нужно сделать (минимальный фикс)

### 1. `py_llm/src/server.py:316–321` — защитить `/note_feedback`

Сразу после `data = self._read_json()` добавить проверку на словарь:

```python
data = self._read_json()
if not isinstance(data, dict):
    return self._send({"error": "нужен корректный JSON-объект"}, 400)
```

- `None` (битый JSON) → 400 с этим сообщением, без исключения.
- Не-объект (`[]`, строка, число) → тот же 400, без исключения.
- Валидный `{}` → прежний путь: 400 `{"error": "нужно поле note_id"}`.
- Логику `reject`/`approve` не менять.

### 2. `py_llm/src/server.py:218–229` — перенести `history` внутрь `try`

Было:
```python
history = load_recent_history()
try:
    answer = assistant.answer(data["text"], concise=concise, history=history)
```

Стало:
```python
try:
    history = load_recent_history()
    answer = assistant.answer(data["text"], concise=concise, history=history)
```

`except Exception` уже есть — не менять его смысл, не менять `load_recent_history`, не «глотать» ошибку.

### 3. Новый офлайн-тест `py_llm/tests/test_server_do_post_guards.py`

Без Ollama и БД; по образцу `test_server_chat_error.py`: `Handler.__new__(Handler)`, подменить `_send` на накопитель, для `/note_feedback` подставить `_read_json`. Ровно **4** тестовые функции (без `parametrize`):

1. `_read_json` → `None` на `/note_feedback`: `do_POST()` не бросает, ответ 400, `payload == {"error": "нужен корректный JSON-объект"}`.
2. `_read_json` → `[]` на `/note_feedback`: `do_POST()` не бросает, тот же 400.
3. `_read_json` → `{}` на `/note_feedback`: `do_POST()` не бросает, 400 и `payload == {"error": "нужно поле note_id"}` (сохраняем прежнее поведение).
4. `/api/chat`: `load_recent_history` бросает `RuntimeError("boom")` (patch `server.load_recent_history`); `do_POST()` не бросает, ответ 500 и `payload == {"error": "boom"}`. `assistant.answer` не должен вызываться.

Итого: `104 + 4 = 108 collected`.

## Границы

- Можно менять: `py_llm/src/server.py` только в `/api/chat` (строки 218–229, перенос `history` внутрь `try`) и `/note_feedback` (строки 316–321, guard); новый `py_llm/tests/test_server_do_post_guards.py`.
- **Не менять:** `assistant.py`, `guards.py`, `search_hybrid.py`, `planner.py`, `db_schema.py`, `lib/**`, `docs/**`, `README.md`, `PROJECT_MAP.md`, `run_eval.py`, `test_dialogs.json`, существующие тесты; не добавлять зависимостей; схему БД не менять.
- `approve`/`reject`, `load_recent_history`, `/organize`, `ThreadingHTTPServer`, logging — вне задачи.

## Готово, когда

- `py -3 -m ruff check py_llm/ --output-format=concise` — чисто.
- `py -3 -m pytest py_llm/tests/test_server_do_post_guards.py -v` — 4 passed.
- `py -3 -m pytest py_llm/tests --collect-only` — 108 collected.
- В отчёте — `файл:строка` до/после, SHA, `git show --stat`, явно: живого прогона с Ollama не было (офлайн-тесты). Желательно также приложить вывод существующего `test_server_chat_error.py` — 4 passed.

## После этой задачи

- История чата: последние 50 записей вместо первых — `lib/main.dart:123` (`ORDER BY id ASC LIMIT 50`; нужно `DESC` + разворот) — пользовательский баг из аудита.
- `/organize` без тела: ограничить число записей/вынести в фон, клиентский таймаут; `/note_feedback` approve — решить (колонка статуса или убрать кнопку).
- `tags` из `extract_note` не пишутся в БД; `ttft` — не time-to-first-token; `DateTime.parse` в `mirror_main.dart:68–70`.
- Шаг 3 (долг): logging вместо print, N+1 в `/digest`, `ThreadingHTTPServer`, CI (smoke через fallback).
- Полный baseline eval (2 fallback: id 3, 15).
- Гигиена: опасные скрипты в корне, `.ruff_cache/`, лишние зависимости (`fastapi`/`uvicorn`, `sqlite3_flutter_libs`), `flutter_lints`.
- Бэклог из `FINDINGS-gpt-review.md`: автоиндексация `note_vectors`; окна «Зеркала»; `conversation_id`; порог RAG; показ `sources`; `mcp_assistant.py` — отдельной задачей, если понадобится.

## Примечание про аудит Koda (01.01.2027)

Не заводить задачи по двум ошибкам аудита: дублей FTS при старте нет (`FTS5.rowid` уникален, `INSERT OR IGNORE` пропускает дубль; проверено в памяти на SQLite 3.53.4), `material_ui` — официальный пакет Flutter. BOM в файлах есть, но docstring в `test_smoke.py` не является docstring из-за `import` на строке 1, а не из-за BOM. `.metadata` — стандартный отслеживаемый файл Flutter, не проблема гигиены.
