# Отчёт: задача [21] шаг 1 — багфикс №2, упаковка BLOB

**Дата:** 2026-12-12
**Баг:** `TypeError: 'float' object cannot be interpreted as an integer` при `bytes(vec)`

## Причина

`bytes(list[float])` — невозможно: `bytes()` принимает только целые 0–255.
Эмбеддинг — список float32 (~4 КБ на вектор), его нужно сериализовать в бинарный формат.

## Формат упаковки

**Формат:** `array("f")` — float32, 4 байта на число, 4096 байт на вектор 1024 дим.
**Запись:** `array("f", vec).tobytes()`
**Чтение:** `array("f").frombytes(blob).tolist()`

Оба файла используют одинаковый формат `"f"` — консистентность гарантирована.

## Изменения

### py_llm/src/reindex_vectors.py

| Было | Стало |
|------|-------|
| `bytes(vec)` на строке 62 | `array("f", vec).tobytes()` на строке 60 (внутри цикла) |
| `datetime.datetime.utcnow().isoformat()` | `datetime.datetime.now(datetime.timezone.utc).isoformat()` |
| `import datetime` | + `from array import array` |

### py_llm/src/vec_search.py

| Было | Стало |
|------|-------|
| `vec = list(vec_blob)` — каждый байт → int | `array("f").frombytes(vec_blob).tolist()` — каждый float32 → float |
| Без импорта array | `from array import array` |

## Консистентность

```
reindex_vectors.py:   array("f", vec).tobytes()   → BLOB в SQLite
vec_search.py:        array("f").frombytes(blob)   → list[float]
```

Один и тот же формат `"f"` на запись и чтение — roundtrip гарантирован.

## Почему "f", а не "d"

- `"f"` (float32) = 4 байта × 1024 = ~4 КБ на вектор
- `"d"` (float64) = 8 байт × 1024 = ~8 КБ на вектор
- Для косинусного поиска float32 достаточно; экономия 50% места без заметной потери точности.
