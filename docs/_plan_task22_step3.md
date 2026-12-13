# План: задача [22] шаг 3 — интеграция Guard_Indra в конвейер ответа

## 1. Точки интеграции в конвейере

Конвейер ответа LLM:
```
server.py POST /api/chat
  → assistant.answer(question)
    → assistant._chat(messages)  ← вызов Ollama
    → возвращает {"response": str, "ttft": float, "source": str}
```

**Единственная точка интеграции:** `assistant.answer()` в `assistant.py`.
Все ответы LLM проходят через неё — `/api/chat`, `/digest`, `/organize`.
Дублировать в server.py не нужно.

**Порядок вызова guards:**
1. `guard_rerun(response)` — сначала, если ответ пуст/безответный → retry
2. `guard_facts(response)` — после, если ответ не пустой → проверка фактов

## 2. Обработка fail-результатов

### guard_rerun → retry (1 раз)
- Если `passed == False` → повторный вызов `assistant._chat()` с тем же вопросом
- Не больше 1 повторного запроса (ограничение из guard_rerun)
- Если после retry guard_rerun всё ещё fails → вернуть ответ с флагом `"guard_failed": true`

### guard_facts → pass-through с флагом
- Если `passed == False` → ответ НЕ блокируется, но в JSON добавляется `"guard_failed": true` и `"guard_reason": "needs_review: факты не найдены..."`
- Это сигнал для пользователя/клиента, что ответ требует проверки

## 3. JSON-ответ сервера

**Было:**
```json
{"response": "текст ответа", "ttft": 0.874, "source": "ollama"}
```

**Станет:**
```json
{
    "response": "текст ответа",
    "ttft": 0.874,
    "source": "ollama",
    "guards": {
        "rerun": {"passed": true, "reason": "ok"},
        "facts": {"passed": true, "reason": "ok"}
    }
}
```

При fail:
```json
{
    "response": "текст ответа",
    "ttft": 0.874,
    "source": "ollama",
    "guards": {
        "rerun": {"passed": true, "reason": "ok"},
        "facts": {"passed": false, "reason": "needs_review: факты не найдены в заметках: date:01.06.2027"}
    },
    "guard_failed": true
}
```

## 4. План правок по файлам

### Файл 1: py_llm/src/assistant.py

**Функции:** `answer()` — расширение, без переписывания.

**Изменения:**
1. Импорт `from guards import guard_rerun, guard_facts`
2. В `answer()`: после получения `text` из `_chat()`, вызвать `guard_rerun(text)`
3. Если guard_rerun fails → повторный `_chat()` (1 раз), затем повторная проверка
4. После успешного rerun-чека → вызвать `guard_facts(text)`
5. В результирующий dict добавить поле `"guards"` с результатами обоих guards
6. Если какой-либо guard failed → добавить `"guard_failed": true`

**Объём:** ~20 строк изменений в `answer()`, +1 импорт.

### Файл 2: py_llm/src/guards.py

**Функции:** без изменений логики, только экспорт.

**Изменения:**
1. Добавить функцию `run_guards(response: str) -> dict` — обёртка, вызывающая оба guards и возвращающая единый dict:
   ```python
   def run_guards(response: str) -> dict:
       rerun_result = guard_rerun(response)
       facts_result = guard_facts(response)
       any_failed = not rerun_result.passed or not facts_result.passed
       return {
           "rerun": {"passed": rerun_result.passed, "reason": rerun_result.reason},
           "facts": {"passed": facts_result.passed, "reason": facts_result.reason},
           "all_passed": not any_failed,
       }
   ```
2. Экспортировать `run_guards` для импорта из assistant.py

**Объём:** ~15 строк новой функции.

### Файл 3: py_llm/src/server.py

**Изменения:** нет. Guards интегрируются на уровне assistant.py, server.py не трогать.

### Файл 4: py_llm/src/fence.py

**Изменения:** нет. fence.py расширяется (не переписывается), склейка verdict с Guard — это следующий шаг после интеграции. fence.py остаётся как есть.

## 5. Тесты для py_llm/tests/

### Тест 1: run_guards — оба passed
- Ввод: валидный ответ без фактов → оба guard проходят
- Проверка: `result["all_passed"] == True`

### Тест 2: run_guards — rerun fails
- Ввод: пустой ответ → guard_rerun fails
- Проверка: `result["rerun"]["passed"] == False`, `result["all_passed"] == False`

### Тест 3: run_guards — facts fails
- Ввод: ответ с фактами, которых нет в заметках
- Проверка: `result["facts"]["passed"] == False`, `result["all_passed"] == False`

### Тест 4: assistant.answer — интеграция
- Мокаем `_chat()` → возвращаем валидный ответ
- Проверяем, что в результате есть поле `"guards"`
- Проверяем, что при fail добавляется `"guard_failed": true`

### Тест 5: assistant.answer — retry на пустой ответ
- Мокаем `_chat()` → первый вызов возвращает пустой ответ, второй — валидный
- Проверяем, что `_chat()` вызван 2 раза
- Проверяем, что финальный ответ валиден

## 6. Ограничения (по согласованию)

- fence.py расширяется, не переписывается — интеграция verdict(fence.py) с Guard откладывается до следующего шага
- Контракт GuardResult не меняется — только добавление `run_guards()` обёртки
- Существующие эндпоинты server.py не меняются — guards работают на уровне assistant.py
- /api/extract не проверяется guards — это извлечение заметок, не ответ пользователю

## Уточнения

### 1. guard_rerun: retry тоже не прошёл

**Стратегия: отдача с `guard_failed=true`.**

Если повторный `_chat()` тоже не проходит rerun-check (пустой ответ или ответ без ответной части) — ответ НЕ блокируется, а отдаётся клиенту с флагом `"guard_failed": true` и `"guards.rerun.passed": false`.

**Обоснование:**
- Блокировка ответа = плохой UX (клиент видит пустой экран)
- Игнорирование fail = потеря контроля качества
- Отдача с флагом = прозрачность: клиент видит, что guard не прошёл, и может показать предупреждение пользователю
- Это согласуется с поведением `guard_facts` (тоже pass-through с флагом)

### 2. server.py: прокси или явное построение?

**server.py прозрачно проксирует dict из `answer()`.**

Строка 191: `return self._send(assistant.answer(data["text"]))` — весь dict передаётся целиком в `_send()`, который делает `json.dumps(payload)`. Никаких явных полей не строится.

Следовательно: добавление `"guards"` и `"guard_failed"` в dict `answer()` автоматически появится в HTTP-ответе. **server.py не трогать — верно.**

### 3. fence.py: перенос в шаг 4

Интеграция `verdict(fence.py)` с Guard переносится из шага 3 в шаг 4. Шаг 3 — только базовая интеграция guard_rerun и guard_facts в конвейер `assistant.answer()`. fence.py остаётся без изменений.
