# NEXT — одна задача сейчас

**Задача (GigaCode): `[23.1]` Фикс FTS-санитайзера: RAG не должен падать на обычных вопросах с `?`, `:`, `.` и т.п.** Шаг `[23]` закрыт (`068c808`), но живая проверка 27.12 показала баг: на вопросе «Когда дедлайн по проекту и что с ним?» `hybrid_search` падает с `OperationalError: fts5: syntax error near "?"`, `answer()` ловит исключение (`assistant.py:123–126`) и возвращает `sources=[]` — RAG фактически не работает на обычных вопросах. Эта задача — маленький фикс перед памятью диалога.

## Как работать

1. Сначала **Ask / read-only**: покажи план (`файл:строка`, что меняется) и список тестов — на согласование.
2. После «ок» — **Agent**: правки только в перечисленных файлах.
3. Отчёт: `файл:строка` + цитата до/после, чем проверено, вывод тестов/линтера, SHA.

## Что подтверждено (живая проверка 27.12, копия `chat.db`, Ollama `qwen-fast` + `bge-m3`)

- `search_hybrid.py:22` — regex `_FTS_SPECIAL` убирает только `() * + - " ' < > ~ [ ] { }`, но **не** `? : . , ! ; / @ # $ % ^ & | = \` и т.д.
- `search_hybrid.py:44–53` — после `_sanitize_fts` строка уходит в `notes_fts MATCH ?`; FTS5 трактует `?`, `:`, `.` и прочие как синтаксис → `OperationalError`.
- Результаты живой проверки (до фикса), реальные запросы:
  - «Когда дедлайн по проекту и что с ним?» → `OperationalError: fts5: syntax error near "?"` → `answer()` печатает `[RAG] поиск упал: ...`, `sources=[]`, ответ модели без заметок;
  - «спина болит: что делать?» → `OperationalError: no such column: болит` (двоеточие FTS5 читает как имя колонки);
  - «дедлайн» (без знаков) → работает: hits `[25, 20]`;
  - «Когда дедлайн по проекту и что с ним» (без `?`) → работает.
- Дополнительно ломают FTS5 отдельные слова-операторы `AND`, `OR`, `NOT` (без кавычек) — на них тоже `syntax error`.
- `server.py:78–87` — FTS-поиск по чатам в `/search` использует тот же `_sanitize_fts`, поэтому знак вопроса ломает и его (ответ 400 `ошибка FTS-запроса`, либо 500). Это чинится в том же месте.

## Что нужно сделать

### 1. `py_llm/src/search_hybrid.py` — новый `_sanitize_fts` (проверено в песочнице)

Заменить блок (строки 21–27):

```python
# Спецсимволы FTS5, которые ломают MATCH-запрос
_FTS_SPECIAL = re.compile(r"[\(\)\*\+\-\"\'\<\>\~\[\]\{\}\(\)]")


def _sanitize_fts(q: str) -> str:
    """Убрать спецсимволы FTS5, которые ломают MATCH-синтаксис."""
    return _FTS_SPECIAL.sub(" ", q).strip()
```

на:

```python
# Слова запроса: только \w (буквы/цифры/_), без знаков препинания и FTS-операторов
_WORD_RE = re.compile(r"\w+", re.UNICODE)


def _sanitize_fts(q: str) -> str:
    """Слова запроса через OR: FTS5 не падает на ?, :, ., ! и других знаках."""
    words = _WORD_RE.findall(q.lower())
    return " OR ".join(words)
```

- `q_escaped = q_fts.replace('"', '""')` больше не нужен: кавычек в результате нет — передавать `(q_fts,)`.
- **Пустой запрос:** если после санитизации `q_fts == ""` (например, «???»), **не выполнять** `MATCH` (иначе `fts5: syntax error near ""`) — FTS-канал пропустить (`fts_rows = []`), векторный канал продолжает работать.

```python
q_fts = _sanitize_fts(query)
fts_rows = []
if q_fts:
    fts_rows = con.execute(... "WHERE notes_fts MATCH ? ...", (q_fts,)).fetchall()
```

### 2. `py_llm/src/server.py` — тот же фикс для FTS-чатов в `/search`

В блоке `server.py:78–88` убрать `q_escaped = q_chat.replace(...)`, `MATCH` выполнять только если `q_chat` не пуст (иначе `chat_rows = []`), параметр — `(q_chat,)`. Импорт `_sanitize_fts` из `search_hybrid` оставить. Формат ответа `/search` не менять.

### 3. Тесты (офлайн)

Новый `py_llm/tests/test_fts_sanitize.py`:

- `_sanitize_fts("Когда дедлайн?")` → `"когда OR дедлайн"` (нижний регистр, `?` нет);
- `_sanitize_fts("спина болит: что делать?")` → слова через `OR`; `_sanitize_fts("???")` → `""`; `_sanitize_fts("AND")` → `"and"`;
- `hybrid_search("Когда дедлайн?")` на временной БД (monkeypatch `search_hybrid.DB_PATH`, `vec_search.DB_PATH`, `vec_search.embed_texts` на фейковые векторы) — **не бросает**, находит заметку через FTS;
- `hybrid_search("???")` — не бросает, FTS-канал пропущен, векторный работает (или пусто, если векторов нет);
- `/search?q=...` с `?` в запросе не даёт 400/500 (можно через `Handler.__new__`, как в `test_server_chat_error.py`; monkeypatch `server.DB_PATH` на временную БД).
- Проверить, что существующий `test_hot_path_no_init_schema.py` (он вызывает `hybrid_search("Тест")`) остаётся зелёным: после фикса `"Тест"` → `"тест"` → находит.

### 4. Границы

- Менять: `py_llm/src/search_hybrid.py`, `py_llm/src/server.py`, новый `py_llm/tests/test_fts_sanitize.py`.
- Не менять: `assistant.py`, `lib/**`, `backend/**`, `db_schema.py`, `guards.py`, `planner.py`, `vec_search.py`, `embedder.py`, `agent.py`, `reindex_vectors.py`, `docs/specs/`, «Рамаяну», «Зеркало», eval-набор. Без новых зависимостей.
- Один коммит: `fix: FTS sanitize for chat questions (RAG works with punctuation)`.

## Готово, когда

- `python -m pytest py_llm/tests -q` — все зелёные (74 + новые; число назови), офлайн.
- `python -m ruff check py_llm/ --output-format=concise` — чисто.
- В отчёте: новая `_sanitize_fts` (цитата), как обработан пустой запрос, вывод тестов/линтера, SHA.
- Живая проверка (если Ollama/сервер запущены): вопрос «Когда дедлайн по проекту и что с ним?» → в консоли сервера нет `[RAG] поиск упал`, в ответе `sources` не пуст. Если не проверялось — явно написать.

## После этой задачи

Память диалога — черновик уже готов (файл у ревьюера, вне репозитория; после фикса перенести в `NEXT.md`). Затем eval-набор и один бэкенд.

