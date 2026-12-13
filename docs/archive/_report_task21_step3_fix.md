# Отчёт: задача [21] шаг 3, багфикс №1

**Дата:** 2026-12-12
**Баги:** векторный канал не отрабатывает, FTS-синтаксис → 500, нет `similarity` в ответе

## Причины и исправления

### Баг 1: векторный канал молча падает

**Причина:** `except RuntimeError` в `hybrid_search` (строка 64 оригинала) не ловил
`sqlite3.OperationalError` / `ValueError` из `search_by_vector`. Исключение улетало
в `server.py` → 500, либо `search_by_vector` возвращал пустой список.

**Исправление:** `except RuntimeError` → `except Exception`. Любой сбой векторного
канала => деградация на FTS, лог `[search_hybrid] Векторный канал недоступен...`.

### Баг 2: FTS-синтаксис → 500

**Причина:** спецсимволы FTS5 (`(`, `)`, `*`, `+`, `-`) шли в MATCH без санитизации.

**Исправление:**
- `search_hybrid.py`: `_sanitize_fts()` — regex `[\(\)\*\+\-]` → пробел.
- `server.py`: `except sqlite3.OperationalError` → 400 «ошибка FTS-запроса: ...»
  (если в сообщении есть `fts5`), иначе 500.

### Баг 3: нет `similarity` в ответе

**Причина:** в ответе заметок было только `score` (комбинированный), но не было
сырой косинусной близости — логику сведения нельзя было проверить.

**Исправление:** добавлено поле `similarity` (float|None):
- чистый FTS → `null`
- чистый вектор / оба канала → косинусная близость (округлённая до 4 знаков)

## Что изменилось

### py_llm/src/search_hybrid.py

| Было | Стало |
|------|-------|
| `except RuntimeError` | `except Exception` — ловит любой сбой векторного канала |
| `q_escaped = query.replace('"', '""')` | `q_fts = _sanitize_fts(query)` → `q_escaped = q_fts.replace('"', '""')` |
| Без `similarity` | `similarity: float|None` в каждом результате |
| Без `import re` | `import re`, `_FTS_SPECIAL = re.compile(r"[\(\)\*\+\-]")` |

### py_llm/src/server.py

| Было | Стало |
|------|-------|
| `except Exception` → 500 | `except sqlite3.OperationalError` → 400 (если `fts5`), иначе 500 |
| Без `similarity` | `"similarity": nr.get("similarity")` |

## Лог деградации

При недоступности векторного канала (Ollama, база, и т.д.):
```
[search_hybrid] Векторный канал недоступен, работаем на FTS
```
Клиент получает 200 с FTS-результатами — это не ошибка, а снижение качества.
