# Отчёт по задаче [17] — телеметрия таймингов

## Что сделано

1. **Коммит** `ee63e2f` — `py_llm/src/server.py`:
   - Добавлен импорт `from time import perf_counter`
   - `/digest`: замер вокруг `assistant._chat`, поле `elapsed_ms` в JSON, строка `[timings]` в консоль
   - `/organize` (3 ветки): замер только вокруг `extract_note`, `total_ms` — сумма вызовов, дедуп/INSERT не считаются
   - Fallback `/digest` при 0 заметок — `elapsed_ms: 0`

2. **docs/state.md** — добавлен блок `[17]` со снапшотом, замерами и бэклогом

## Коммит

```
[gigacode-fixes ee63e2f] timings: perf_counter around model calls in /digest and /organize (task 17)
 1 file changed, 20 insertions(+), 4 deletions(-)
```

## Изменения в server.py

- Импорт: `from time import perf_counter` (строка 8)
- `/digest` fallback: `elapsed_ms: 0` (строка 111)
- `/digest` замер: t0/t1 вокруг `_chat`, `elapsed_ms` в ответ (строки 134-148)
- `/organize` ветка `should_extract=false`: фактическое время, не 0 (строки 175-180)
- `/organize` ветка `inserted=1`: t1 сразу после extract_note, до sqlite (строки 187-191)
- `/organize` батч: `total_ms` — сумма только вокруг вызовов `extract_note` (строки 201-231)

## Замеры (живой прогон)

- Тёплый `extract_note`: ~5.9 с
- Тёплый `_chat` на digest (11 заметок): ~13.9 с
- Холодный digest после простоя Ollama: 91 с
- Холодный organize батч (11 skipped + 1 inserted): 114 с

## Блок [17] в state.md

Добавлен с учётом уточнений:
- ОЗУ 8 ГБ (платформа P7H55-M LX, CPU i5-760)
- keep_alive 30m–1h вместо -1
- Прогрев только перед активной сессией
