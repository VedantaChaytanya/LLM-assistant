# NEXT — одна задача сейчас

**Задача (GigaCode): `[27]` `extract_note`: строка `"false"` превращается в `True` — нормализовать `should_extract`.** Шаг `[26]` один бэкенд закрыт (`8d0de94` + `85d6092`). Сначала **Ask / read-only** — пришли план.

## Как работать

1. **Ask / read-only:** покажи план (`файл:строка`, что меняется) и список тестов — на согласование. Ничего не редактируй до «ок».
2. После явного «ок» — **Agent**: правки только в перечисленных файлах.
3. Отчёт: `файл:строка` + цитата до/после, чем проверено, вывод тестов/линтера, SHA.

## Что подтверждено по коду (на `85d6092`)

- `py_llm/src/assistant.py:190`:
  `data["should_extract"] = bool(data.get("should_extract"))`.
  Это классическая ловушка Python: `bool("false")` → `True`. Прогон в песочнице (mock `_chat`):
  | ответ модели | `should_extract` сейчас |
  |---|---|
  | `{"should_extract": "false"}` | **True** ← баг |
  | `{"should_extract": "true"}` | True |
  | `{"should_extract": false}` | False |
  | `{"should_extract": true}` | True |
  | `{"should_extract": 0}` | False |
  | `{"should_extract": 1}` | True |
  | `{}` | False |
- Чем это опасно: `server.py:260` (`/organize`) и `server.py:300` (фоновый `/organize` по последним 20 записям) решают по `result.get("should_extract")` — при строке `"false"` заметка **создастся**. Модель `qwen-fast` при `format="json"` обычно отдаёт настоящий bool, но не гарантированно; это именно защита от мусорного ответа.
- Eval это не ловит: `run_eval.py:49` проверяет `isinstance(se, bool)`, а после `bool(...)` значение **всегда** bool; `"false"`→True проходит как валидный True. `skipped_extract` (`"error"`/`"raw"`) тоже не срабатывает.
- `grep bool(` по `py_llm/src` — это единственное место такого приведения.

## Что нужно сделать (минимальный фикс)

### 1. `py_llm/src/assistant.py:190` — нормализовать `should_extract`

- Строка `"false"` (в любом регистре, с пробелами по краям) → `False`; `"true"` → `True`.
- Настоящие bool и числа — как сейчас (`false`→False, `true`→True, `0`→False, `1`→True); отсутствие ключа → `False`.
- Не расширять словарь (`"да"`, `"0"`-строка и т.п.) — это вне задачи; не менять `EXTRACT_SYSTEM`, не трогать `_chat`/`answer`/guards.
- Предлагаемая форма (на согласование):
  ```python
  se = data.get("should_extract")
  if isinstance(se, str):
      se = se.strip().lower() == "true"
  data["should_extract"] = bool(se)
  ```
- Строка `187–188` (`if not match: return {"should_extract": False, "raw": ...}`) и `except` (`197`) — не менять.

### 2. Новый офлайн-тест `py_llm/tests/test_extract_note_bool.py`

- `Assistant()` + подмена `_chat` (mock на уровне экземпляра) — без Ollama и без БД.
- Кейсы (5): `"false"` → `False`; `"true"` → `True`; `false`/`true` → bool; нет ключа → `False`; не-JSON → `{"should_extract": False, "raw": ...}`.
- В песочнице такой набор уже прогнан: **5 passed**, ruff clean. Имя файла и число тестов фиксируй в отчёте (`collect-only` станет 104 = 99 + 5).

## Границы

- Можно менять: `py_llm/src/assistant.py` (только `extract_note`, строки 189–190), новый `py_llm/tests/test_extract_note_bool.py`.
- **Не менять:** `EXTRACT_SYSTEM` (:34–62), `server.py`, `guards.py`, `search_hybrid.py`, `planner.py`, `db_schema.py`, `lib/**`, `docs/**`, `run_eval.py`, `test_dialogs.json`; не добавлять зависимостей; схему БД не менять.

## Готово, когда

- `py -3 -m ruff check py_llm/ --output-format=concise` — чисто.
- `py -3 -m pytest py_llm/tests/test_extract_note_bool.py -v` — 5 passed; `pytest py_llm/tests --collect-only` — 104 collected.
- В отчёте — `файл:строка` до/после, SHA, `git show --stat`, явно: живого прогона не было / был (какой).

## После этой задачи

- Шаг 3 (долг): logging вместо print, N+1 в `/digest`, `ThreadingHTTPServer`, `history = load_recent_history()` внутрь `try` (`server.py:223`), CI (smoke через fallback).
- Полный baseline eval (2 fallback: id 3, 15).
- Бэклог из `FINDINGS-gpt-review.md`: автоиндексация `note_vectors` при вставке заметки; окна «Зеркала» (`mirror_screen.dart:166–167, 200–210`); `conversation_id`; порог RAG 0.4; показ `sources` в клиенте; `fastapi`/`uvicorn` в `py_llm/requirements.txt` скорее всего уже лишние; `mcp_assistant.py` (ходит на `:8000` и `backend/notes.db`) — отдельной задачей, если понадобится.
