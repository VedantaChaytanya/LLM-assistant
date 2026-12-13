# Отчёт: задача [21] шаг 1 — багфикс embedder.py

**Дата:** 2026-12-12
**Баг:** `TypeError: Object of type bytes is not JSON serializable` при парсинге ответа Ollama

## Причина

Строка 29 вызывала `__json_bytes(resp.read(), decode=True)` для ответа сервера.
`resp.read()` возвращает `bytes`, а `__json_bytes` внутри делает `json.dumps(obj)` —
попытка сериализовать bytes в JSON → TypeError.

`__json_bytes` предназначен для подготовки тела **запроса**, а не парсинга ответа.

## Что изменено

### py_llm/src/embedder.py

| Было | Стало |
|------|-------|
| `body = __json_bytes(resp.read(), decode=True)` | `body = json.loads(resp.read().decode("utf-8"))` |
| `__json_bytes(payload)` (внутренняя функция с `json.dumps`) | `json.dumps(...).encode("utf-8")` (явный импорт `json` на уровне модуля) |
| `except urllib.error.URLError` | `except (urllib.error.URLError, ConnectionRefusedError)` |
| Проверка: `len(vec) != 1024` → `ValueError` | Проверка: `len(embeddings) != len(texts)` → `RuntimeError`; проверка размерности → `RuntimeError` с перечнем найденных длин |
| `import json` внутри `__json_bytes` | `import json` на уровне модуля (строка 3) |
| Магическое число `1024` | Константа `EMBED_DIM = 1024` (строка 9) |
| Функция `__json_bytes` (5 строк) | Удалена — больше не нужна |

### Почему удалён `__json_bytes`

После правки функция `__json_bytes` не вызывалась нигде в файле:
- строка 19 (payload) заменена на `json.dumps(...).encode("utf-8")` — явная сериализация запроса
- строка 29 (body) заменена на `json.loads(resp.read().decode("utf-8"))` — честный парсинг ответа

Удаление мёртвого кода.

### Обработка ошибок (теперь)

1. **Сеть недоступна** (`URLError`, `ConnectionRefusedError`) → `RuntimeError` с текстом:
   ```
   Ollama недоступна на http://127.0.0.1:11434/api/embed: проверьте, запущен ли `ollama serve`.
   ```
   Не пробрасывает голый traceback.

2. **Мало/много векторов в ответе** → `RuntimeError` с количеством полученных и ожидаемых:
   ```
   Ollama вернул 0 векторов, ожидается 3. Ответ: {...}
   ```

3. **Неверная размерность** → `RuntimeError` с перечнем найденных длин:
   ```
   Неверная размерность вектора: найдены длины [512, 768], ожидается 1024
   ```

## reindex_vectors.py и vec_search.py

Не троганы — ошибка была только в `embedder.py`.
