# NEXT — одна задача сейчас

**Задача (GigaCode): `[24]` Память диалога — последние реплики в контекст `/api/chat`.** Шаги `[23]` RAG (`068c808`) и `[23.1]` фикс FTS (`05b22a4`) закрыты. Начни с плана.

## Как работать

1. Сначала **Ask / read-only**: покажи план (`файл:строка`, что меняется) и список тестов — на согласование человеку. В плане явно опиши: откуда берётся история, какие записи в неё попадают, как меняется сигнатура `answer()` и вызов из `/api/chat`.
2. После явного «ок» — **Agent**: правки только в перечисленных файлах.
3. Отчёт: `файл:строка` + цитата до/после, чем проверено, вывод тестов и линтера, SHA.

## Что подтверждено по коду (проверено на `05b22a4`)

- **Памяти диалога нет.** `assistant.py:112` — `answer(self, question: str, concise: bool = False)`; в `_chat` уходят только system и текущий user (`assistant.py:143–146`), и тот же список на retry (`:149–152`). Прошлые реплики в модель не попадают.
- **Клиент шлёт только текст:** `lib/main.dart:180` — `body: utf8.encode(jsonEncode({'text': text}))`. До POST клиент вставляет строку в `chats` со `status: 'pending'` (`main.dart:158–165`) и потом обновляет её после ответа (`:224–234`); статусы — `ok` / `error` / `guard_failed` / `fallback` / `interrupted`. Клиент в эту задачу не трогаем.
- **Одна БД у клиента и сервера.** Клиент открывает `join(getApplicationDocumentsDirectory(), 'chat.db')` (`main.dart:88–89` → `C:\Users\Boss\Documents\chat.db`); `planner.py:17` — `DB_PATH = os.environ.get("ASSISTANT_DB_PATH") or str(Path.home() / "Documents" / "chat.db")`. `server.py:15` уже импортирует `DB_PATH`; сервер уже читает `chats` (`server.py:151`, `:248`). Значит, историю может читать сервер — без изменений клиента и схемы.
- **Таблица `chats`** (`db_schema.py:10–18`): `id, user_text, assistant_text, timestamp, latency_ms, status, error_msg`. Индекса по `status` нет — для LIMIT 3 это не важно.
- **`/api/chat`** (`server.py:187–197`) сейчас: `assistant.answer(data["text"], concise=concise)` — параметра истории нет.
- **Кого заденет новая сигнатура.** `test_server_chat_error.py:96` — `def answer_side_effect(text, concise=False):`; если `/api/chat` начнёт передавать `history=...`, этот мок упадёт с `TypeError` → тест `test_chat_error_then_success` упадёт. Мок нужно обновить (`history=None` в сигнатуре). `run_eval.py:23` зовёт `assistant.answer(d["user_text"])` — при `history=None` по умолчанию всё по-старому. Тесты `test_guards.py`, `test_rag_chat.py`, `test_smoke.py` зовут `answer(...)` без нового аргумента — тоже не должны сломаться.
- **Сейчас:** `python -m pytest py_llm/tests -q` → 84 collected: 80 passed + 4 skipped (skip — `test_smoke.py`: Ollama не отвечала на 11434), ruff clean. Если Ollama запущена — 84 passed.

## Что нужно сделать

### 1. `assistant.py` — принять историю и вставить её в сообщения

```python
def answer(self, question: str, concise: bool = False,
           history: list[dict] | None = None) -> dict:
```

- `history` — список сообщений чата `[{"role": "user"|"assistant", "content": str}, ...]` в хронологическом порядке; `None`/`[]` — как сейчас.
- Сообщения для `_chat`: system → история → текущий user с RAG-блоком:

```python
messages = [{"role": "system", "content": system}]
if history:
    messages.extend(history)
messages.append({"role": "user", "content": user_content})
```

- **Оба** вызова `self._chat` (первый и retry после `guard_rerun` fail) получают один и тот же `messages`.
- `user_content` (с «Найденные заметки…» и вопросом) остаётся только в **текущем** user-сообщении; историю RAG-блоком не дополнять. `sources`, `ttft`, `guards`, `guard_failed` не меняются.

### 2. `server.py` — читать историю из `chats` и передавать её

- Константа `HISTORY_TURNS = 3` — последние **3 пары** (6 сообщений). Обоснование в отчёте: локальная 1.5b и контекст 4096 токенов — больше не нужно.
- Хелпер `load_recent_history(limit: int = HISTORY_TURNS) -> list[dict]`:
  - SQL: только завершённые успешные ответы — `status = 'ok'` и `assistant_text` не NULL/пустой; `ORDER BY id DESC LIMIT ?`, затем развернуть в хронологический порядок;
  - из каждой строки — два сообщения: `{"role": "user", "content": user_text}`, `{"role": "assistant", "content": assistant_text}`;
  - ошибка БД (`sqlite3.Error`) → `return []` (+ `print`), чат не падает.
- **Почему только `status='ok'`:** текущий вопрос клиент уже вставил как `pending` до POST — он не попадёт в историю; `error`/`fallback` (заглушки «Привет! Ты спросил: …»)/`guard_failed` (ответ забракован guard)/`interrupted` в контекст не берём. Это решение зафиксировано — не менять.
- `/api/chat` (`server.py:187–197`):

```python
history = load_recent_history()
answer = assistant.answer(data["text"], concise=concise, history=history)
```

  Если `load_recent_history` упал — не 500, а ответ без истории (`[]`).
- Историю читать в `/api/chat` **до** `assistant.answer(...)`; клиент и `db_schema.py` не менять.

### 3. Тесты — офлайн, без Ollama и прод-БД

Новый `py_llm/tests/test_dialog_memory.py` (можно разбить на два файла, но тогда скажи в отчёте):

- `answer(..., history=[...])`: в `_chat` сообщения идут в порядке system → history(user/assistant) → текущий user; история не попадает в system и не заменяет текущий вопрос; `sources` работает как раньше (заметки — только в текущем user-сообщении);
- `history=None` / `history=[]`: в `_chat` только system + user (как было);
- retry: повторный `_chat` тоже содержит историю;
- `load_recent_history` на временной БД (monkeypatch `server.DB_PATH` на `tmp_path`): возвращает только `ok`-строки с непустым `assistant_text`, в хронологическом порядке парами user/assistant; исключает `pending`, `error`, `fallback`, `guard_failed`, `interrupted` и пустой `assistant_text`; соблюдает `limit`; при ошибке БД возвращает `[]`;
- `/api/chat` передаёт `history` в `assistant.answer` (замокать `server.load_recent_history` и `server.assistant.answer`, проверить kwarg).

Плюс:

- обновить мок в `test_server_chat_error.py:96` → `def answer_side_effect(text, concise=False, history=None):`;
- все существующие тесты (`test_guards.py`, `test_rag_chat.py`, `test_server_chat_error.py`, `test_fts_*.py`, остальные) остаются зелёными; 84 + новые. В тестах, где `answer()` вызывается напрямую, `history` не передаётся — должно работать по умолчанию (`history=None`).

### 4. Границы

- Менять: `py_llm/src/assistant.py`, `py_llm/src/server.py`, `py_llm/tests/test_server_chat_error.py`, новый `py_llm/tests/test_dialog_memory.py`.
- Не менять: `lib/**`, `backend/**`, `db_schema.py`, `guards.py`, `planner.py`, `search_hybrid.py`, `vec_search.py`, `embedder.py`, `agent.py`, `reindex_vectors.py`, `docs/specs/`, «Рамаяну», «Зеркало», eval-набор.
- Не добавлять зависимостей; схему БД не менять.
- Один коммит: `feat: add dialog history to /api/chat`.

## Готово, когда

- `python -m pytest py_llm/tests -q` — все зелёные (84 + новые; число назови в отчёте), офлайн.
- `python -m ruff check py_llm/ --output-format=concise` — чисто.
- В отчёте: сигнатура `answer`, как формируется `messages`, SQL `load_recent_history`, что исключено из истории и почему, вывод тестов/линтера, SHA.
- Живая проверка (если Ollama и сервер запущены): задать вопрос → задать уточняющий вопрос («а почему?») → во втором запросе в `_chat` есть предыдущая пара. Если не проверялось — явно написать.

## После этой задачи

eval-набор и один бэкенд; затем `NEXT.md` переписать под одну задачу.
