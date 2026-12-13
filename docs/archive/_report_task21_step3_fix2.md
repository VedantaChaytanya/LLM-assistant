# Отчёт: задача [21] шаг 3, багфикс №2

**Дата:** 2026-12-12
**Баги:** пустые title/summary у vector-only заметок, FTS-специальные символы в чатах

## Причины и исправления

### Баг 1: пустые title/summary у vector-only заметок

**Причина:** `hybrid_search` брал текст заметок только из `fts_map` (результат FTS-канала).
Для vector-only заметок (`nid not in fts_ids`) `title` и `summary` оставались пустыми строками.

**Исправление:** после обоих каналов — единый SELECT:
```sql
SELECT id, title, summary FROM notes WHERE id IN (?, ?, ...)
```
по всем найденным `id` (union fts_ids | vec_ids). Результат в `text_map[nid] = (title, summary)`,
используется в цикле сведения для всех каналов.

### Баг 2: FTS-специальные символы в чатах → 500

**Причина:** `_sanitize_fts()` применялся только в `hybrid_search` (FTS-канал заметок).
В `server.py` FTS-поиск по чатам делал `q.replace('"', '""')` без санитизации спецсимволов.
Скобки `(`, `)`, `*`, `+`, `-` доходили до FTS5 → `fts5: syntax error`.

**Исправление:**
- `server.py` импортирует `_sanitize_fts` из `search_hybrid`.
- Перед FTS-поиском по чатам: `q_chat = _sanitize_fts(q)`.
- Расширен regex `_FTS_SPECIAL`: `[\(\)\*\+\-\"\'\<\>\~\[\]\{\}]` — покрывает все спецсимволы FTS5.

## Что изменилось

### py_llm/src/search_hybrid.py

| Было | Стало |
|------|-------|
| Текст только из `fts_map` | Единый `SELECT ... WHERE id IN (...)` по всем найденным id |
| `_FTS_SPECIAL = r"[\(\)\*\+\-]"` | `_FTS_SPECIAL = r"[\(\)\*\+\-\"\'\<\>\~\[\]\{\}]"` |
| Без `text_map` | `text_map[nid] = (title, summary)` для всех id |

### py_llm/src/server.py

| Было | Стало |
|------|-------|
| `q_escaped = q.replace('"', '""')` | `q_chat = _sanitize_fts(q)` → `q_escaped = q_chat.replace('"', '""')` |
| Без импорта `_sanitize_fts` | `from search_hybrid import hybrid_search, _sanitize_fts` |

## Результат

- `GET /search?q=дедлайн` → vector-only заметки (id 28, 23, 8...) теперь с заполненными title/summary.
- `GET /search?q=привет "мир" и (скобки)` → 200 (пустой или частичный результат, без ошибки).
- `GET /search?q=бегал утром по парку` → id 30 channels "vector" с текстом.
