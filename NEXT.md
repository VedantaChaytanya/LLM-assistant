# NEXT — одна задача сейчас

**Задача (GigaCode): `[23]` RAG в `/api/chat` — ответ ассистента должен опираться на заметки, с `sources`.** Шаг 1 (стабилизация) закрыт: `reindex_vectors` (`8c2766c`), `init_schema` (`f35ed10`), env (`cb05dfc`), `try/except` (`4bbfc9c`), клиент (`16732d2`). Это следующая крупная задача — начни с плана.

## Статус: план согласован 27.12.2026 — можно переходить в Agent

План GigaCode (Ask) согласован с правками. Ниже — итоговые решения; выполнять их, а не переспрашивать заново. Отчёт — как раньше: `файл:строка` + цитата до/после, чем проверено, вывод тестов и линтера, SHA.

### Принятые решения (обязательно к исполнению)

**1. `py_llm/src/assistant.py`**
- после строки 11 (`from guards import ...`): `from search_hybrid import hybrid_search`;
- после `DEFAULT_KEEP_ALIVE` (строка 18): `RAG_TOP_K = 3`, `RAG_THRESHOLD = 0.4` (с комментарием, что единый порог для разных шкал — сознательное упрощение, калибровка позже);
- в `answer()` поиск **до** `start = time.perf_counter()` (ttft не включает поиск):
  ```python
  sources: list[dict] = []
  rag_notes: list[dict] = []
  try:
      hits = hybrid_search(question, top_k=10)
      rag_notes = [h for h in hits if h["score"] >= RAG_THRESHOLD][:RAG_TOP_K]
      sources = [
          {"id": h["id"], "title": h["title"], "score": h["score"]}
          for h in rag_notes
      ]
  except Exception as e:  # noqa: BLE001
      print(f"[RAG] поиск упал: {type(e).__name__}: {e}")
  ```
  `top_k=10`, затем фильтр по порогу и `[:RAG_TOP_K]` (а не `hybrid_search(..., top_k=3)`);
- в промпт (user-сообщение) — блок:
  ```python
  notes_block = "Найденные заметки:\n" + "\n".join(
      f"- {n['title']}: {n['summary']}" for n in rag_notes
  )
  user_content = f"{notes_block}\n\nВопрос: {question}"
  ```
  если `rag_notes` пуст — `user_content = question`;
- **оба** вызова `self._chat` — и первый, и повторный (retry после `guard_rerun` fail) — используют `user_content`;
- при `source == "fallback"` → `sources = []`;
- в возвращаемый dict добавить `"sources": sources`; существующие 5 полей не менять.

**2. `py_llm/tests/test_guards.py`** — в фикстуру `_isolated_db`, после `monkeypatch.setattr("guards.DB_PATH", ...)`:
```python
monkeypatch.setattr("assistant.hybrid_search", lambda q, top_k=5: [])
```
(существующие тесты `answer()` не должны ходить в реальный поиск).

**3. `py_llm/tests/test_rag_chat.py`** — 6 тестов, офлайн:
`test_rag_with_relevant_note`, `test_rag_no_relevant_notes`, `test_rag_search_fails`, `test_rag_fallback_sources_empty`, `test_rag_threshold_boundary`, `test_rag_retry_preserves_notes`.
- autouse-фикстура `_isolated_db(tmp_path, monkeypatch)`: `init_schema` временной БД + `monkeypatch.setattr("guards.DB_PATH", str(db_path))` — никакой прод-`chat.db`;
- **ОБЯЗАТЕЛЬНО (исправление перед Agent):** импорт `Assistant` — **на уровне модуля**, в шапке файла, после `sys.path.insert(...)`:
  ```python
  from assistant import Assistant
  ```
  и **не** внутри тест-функций. Причина: декораторы `@patch.object(Assistant, "_chat", ...)` вычисляются при импорте модуля; если `Assistant` импортирован только внутри функций — `NameError: name 'Assistant' is not defined` на сборе, и ruff даёт 6 × `F821`. Импорт из тел функций убрать.

**4. Границы** — без изменений: менять только `py_llm/src/assistant.py`, `py_llm/tests/test_guards.py`, новый `py_llm/tests/test_rag_chat.py`. Не трогать `server.py`, `lib/**`, `backend/**`, `db_schema.py`, eval, «Рамаяну», «Зеркало», `docs/specs/`.

**5. Проверка перед отчётом:** `python -m pytest py_llm/tests -q` → 68 + 6 = **74 passed**; `python -m ruff check py_llm/ --output-format=concise` → чисто. Один коммит: `feat: ground /api/chat answers in notes (RAG sources)`.

## Как работать (общие правила)
1. План уже согласован — **Agent**: правки только в перечисленных файлах.
2. Формат отчёта: `файл:строка` + цитата до/после, чем проверено, вывод тестов и линтера, SHA.
3. Один коммит.

## Что подтверждено по коду (проверено на `16732d2`)
- **RAG не подключён к чату.** `assistant.py:98–117` — `answer()` строит сообщения только из system + текущий вопрос:
  ```python
  system = build_system_prompt(concise)
  text = self._chat([{"role": "system", "content": system},
                     {"role": "user", "content": question}])
  ```
  поиска по заметкам в `answer()` нет. Возврат (`assistant.py:136–138`) — `{"response", "ttft", "source", "guards", "guard_failed"}`; поля `sources` нет.
- **Поиск уже есть и работает как API:** `search_hybrid.py:30` `hybrid_search(query, top_k=5) -> list[dict]`, каждый элемент: `{"id", "title", "summary", "score", "similarity", "channels"}` (`:116–123`), отсортировано по `score`; `channels` ∈ `"fts" | "vector" | "both"`; при недоступной Ollama деградация на FTS (внутри функции).
- **Порога релевантности нет.** `hybrid_search` возвращает `results[:top_k]` (`:127`) без отсечения по score; чистый векторный score — косинус (может быть мал), чистый FTS — `abs(bm25)/(1+abs(bm25))`, `both` — косинус × 2.0. Внимание: шкалы разные — сравнивать напрямую числа разных каналов нужно осторожно.
- `/search` (`server.py:54–...`) уже отдаёт эти поля клиенту; `/api/chat` (`server.py:186–196`) просто проксирует словарь `assistant.answer(...)` — поэтому добавление `sources` в возвращаемый словарь автоматически доедет до клиента (но клиент Flutter пока `sources` не читает — его менять в эту задачу не будем).
- Системный промпт (`assistant.py:51–65`) уже говорит «Опирайся прежде всего на заметки из базы… если заметок по теме нет — так и скажи» — но заметки в промпт не попадают. Нужно добавить их в сообщения.
- **Тесты, которые могут задеть изменения.** `test_guards.py:203–307` вызывают `Assistant.answer(...)` с `patch.object(Assistant, "_chat", ...)`, а фикстура `_isolated_db` (`:19–45`) создаёт временную БД и делает `monkeypatch.setattr("guards.DB_PATH", ...)`. При добавлении поиска в `answer()` он пойдёт в `hybrid_search` → `planner.DB_PATH` (по умолчанию `C:\Users\Boss\Documents\chat.db`) и → `vec_search.embed_texts` (сеть к Ollama) — **это может сломать существующие тесты** (поиск по настоящей базе пользователя / сетевой вызов). В плане обязательно предусмотри, как этого избежать: monkeypatch `DB_PATH`/`hybrid_search`/`embed_texts` в тестах или безопасный вызов поиска. Тесты должны остаться офлайн (не лезть в сеть и в прод-`chat.db`).
- Схема БД (`db_schema.py:5–...)`: `chats` (id, user_text, assistant_text, timestamp, latency_ms, status, error_msg), `notes`, `note_vectors`. Для источников в ответе **менять схему не нужно** — `sources` живёт в JSON-ответе.

## Готово, когда

- `python -m pytest py_llm/tests -q` — **74 passed** (68 существующих + 6 новых), офлайн, без сети.
- `python -m ruff check py_llm/ --output-format=concise` — чисто.
- В отчёте: `файл:строка` + цитата до/после по каждому изменению, контракт `sources` (пример JSON), вывод тестов/линтера, SHA коммита.
- Живая проверка (если Ollama и сервер запущены): вопрос по заметке → в ответе `sources` не пуст; вопрос не по теме → `sources == []`. Если не проверялось — явно написать.

## После этой задачи

Память диалога: последние N сообщений в контекст (клиент шлёт только `{"text": ...}` — решить, читает ли сервер историю из `chats` или расширяем запрос). Потом eval-набор и один бэкенд. `NEXT.md` переписать под одну задачу.
