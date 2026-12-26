# NEXT — одна задача сейчас

**Задача (GigaCode): `server.py` — обернуть вызов `assistant.answer()` в `/api/chat` в `try/except`.** Закрыты `reindex_vectors` (`8c2766c`), `init_schema` (`f35ed10`), env-настройки (`cb05dfc`). Это следующая задача шага 1.

## Как работать
1. Сначала **Ask / read-only**: покажи план (`файл:строка`, что меняется) и тесты — на согласование человеку.
2. После явного «ок» — **Agent**: правки только в перечисленных файлах. Один коммит.

## Что подтверждено по коду (проверено на `cb05dfc`)
- `server.py:184–190` — `/api/chat`:
  ```python
  if self.path == "/api/chat":
      data = self._read_json()
      if not data or not data.get("text"):
          return self._send({"error": "нужен текст в поле 'text'"}, 400)
      concise = data.get("concise", False)
      return self._send(assistant.answer(data["text"], concise=concise))
  ```
  Вызов `assistant.answer(...)` не обёрнут в `try/except`.
- Что может вылететь из `answer()` (это не `requests.RequestException`, и `answer()` его не ловит):
  - `assistant.py:94–96` `_chat`: `resp.json()` может вернуть не тот тип/форму, чем ожидается: `{"message": "строка"}`, `{"message": null}`, JSON-массив и т.п. → `resp.json().get("message", {}).get(...)` даёт `AttributeError`/`TypeError`. (Сам `JSONDecodeError` от `resp.json()` в requests — подкласс `RequestException`, он перехватывается на `assistant.py:116`; а вот корректный JSON неверной формы — нет.)
  - `assistant.py:122–130`: `run_guards(text)` обёрнут только в `except sqlite3.OperationalError`; любой другой сбой там вылетит наружу.
  - `build_system_prompt`, `sanitize_answer` и т.п. — тоже не защищены.
- **Последствие сейчас:** при таком сбое `do_POST` вылетает с исключением — `HTTPServer` (одиночный, `server.py:345`) не отдаёт клиенту JSON-ошибку, ответ обрывается; Flutter получает пустой ответ/ошибку соединения. Другие эндпоинты (`/digest`, `/warmup`, `/plan`, `/organize`, `/search`) уже обёрнуты в `try/except → {"error": str(e)}, 500`.
- `GET /plan`, `GET /search` — уже с `try/except`. `POST /api/extract` (`server.py:196`) и `/organize` без текста (`server.py:218`) тоже без обёртки — **в эту задачу не входят**, отметь как кандидат на потом.
- `ruff.toml` для `src/server.py` уже разрешает `BLE001` (широкий `except Exception`) — так что `except Exception` здесь допустим по стилю проекта.
- Файл `server.py:336–337` — `log_message` печатает строку запроса; `logging`-модуля нет, всё через `print`.

## Что нужно сделать
1. В `server.py` в ветке `/api/chat` обернуть `assistant.answer(...)` в `try/except Exception` (можно `except Exception as e:`), и в случае ошибки:
   - вернуть `self._send({"error": str(e)}, 500)` — в том же формате, что остальные эндпоинты;
   - напечатать в консоль сообщение об ошибке с типом/трейсбеком (например, `traceback.print_exc()` или `print(f"[api/chat] {type(e).__name__}: {e}")`), чтобы сбой было видно в логе сервера. Выбери один вариант, кратко.
   - НЕ менять поведение успешного пути: тот же ответ 200 и то же тело, что и сейчас.
2. **Не менять** `assistant.py` (никаких правок `answer()`/`_chat()` в этой задаче). `answer()` по-прежнему возвращает `{"response", "ttft", "source", "guards", "guard_failed"}`.
3. **Не менять** `lib/main.dart` — отображение `guard_failed`/fallback в клиенте это следующая отдельная задача.
4. **Тест** (новый файл `py_llm/tests/test_server_chat_error.py` или по вашему выбору — но отдельный от чужих тестов):
   - `assistant.answer` бросает исключение (например, `RuntimeError("boom")`) → `POST /api/chat` не пробрасывает исключение, а возвращает 500 и `{"error": "boom"}` (проверить `status` и `payload`);
   - успешный путь: `assistant.answer` вернул словарь → `_send` получил его с кодом 200, как раньше;
   - (по желанию) после ошибки следующий вызов снова работает.
   - Как дёшево тестировать без реального сокета: взять `Handler.__new__(Handler)`, задать `h.path = "/api/chat"`, подменить `Handler._read_json` (возвращает `{"text": "вопрос"}`) и `Handler._send` (складывает `(payload, status)` в список), подменить `server.assistant`. Сеть, Ollama и реальная `chat.db` не нужны.

## Границы
- Менять только `py_llm/src/server.py` (+ новый тестовый файл).
- Не трогать: `assistant.py`, `guards.py`, `planner.py`, `search_hybrid.py`, `vec_search.py`, `db_schema.py`, `reindex_vectors.py`, `embedder.py`, `agent.py`, `lib/**`, `backend/**`, `docs/specs/`, «Рамаяну», «Зеркало», eval-набор.
- Не менять тексты/коды существующих ошибок (400 «нужен текст в поле 'text'» и т.п.).
- Один коммит: `fix: handle assistant.answer errors in /api/chat` (или близкий по смыслу).

## Готово, когда
- `python -m pytest py_llm/tests -q` — все зелёные (64 + новые).
- `python -m ruff check py_llm/ --output-format=concise` — чисто.
- В отчёте: `файл:строка` + цитата до/после, вывод тестов и линтера, SHA коммита, что именно теперь попадёт в лог при сбое.

## После этой задачи
Клиент Flutter: показывать `guard_failed` и fallback явно, а не как обычный ответ (`lib/main.dart:182–185`) — отдельная задача. Потом `[23]` RAG в `/api/chat` (sources + порог) и память диалога. Переписать `NEXT.md` под одну из них.
