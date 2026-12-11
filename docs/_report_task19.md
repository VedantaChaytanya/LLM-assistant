# Отчёт по задаче [19] — агентный цикл с tool calling

## Файл
`py_llm/src/agent.py`

## Решения по развилкам

### 1. Фасад GET /state — не создавать
**Решение:** агент сам делает HTTP-запросы к существующим эндпоинтам сервера.

**Почему:**
- GET /notes, GET /search, GET /digest уже покрывают все нужные данные.
- GET /state добавляет слой абстракции без новой функциональности.
- Упрощает архитектуру: один уровень HTTP, нет лишнего эндпоинта.
- Если понадобится state — добавить позже без ломания agent.py.

### 2. Threading — не использовать
**Решение:** agent.py — синхронный CLI-модуль, блокирующие вызовы `requests` в основном потоке.

**Почему:**
- Agent-цикл inherently последовательный: вызов модели → парсинг → вызов инструмента → снова модель.
- Нет параллельных вызовов инструментов — каждый шаг ждёт предыдущий.
- CLI-интерфейс: пользователь запускает `python agent.py "вопрос"`, ждёт и видит результат.
- Threading усложнил бы код без выигрыша в производительности.

### 3. Прогрев модели — готов из [18]
**Решение:** agent.py не занимается прогревом. Пользователь запускает `POST /warmup` через сервер перед запуском агента.

**Почему:**
- Прогрев — отдельная задача [18], решена эндпоинтом `POST /warmup`.
- Agent.py — логика tool calling, не инфраструктура.
- Разделение ответственности: сервер управляет состоянием Ollama, агент — логикой.

### 4. Выбор модели для цикла — qwen-fast (1.5B)
**Решение:** использовать `qwen-fast` (alias `qwen2.5:1.5b`), температура 0.1.

**Почему:**
- Модель лёгкая (1.5B), уже прогрета через `POST /warmup` из [18].
- Тёплый вызов ~6 с (из [17]), холодный ~91 с — приемлемо для CLI.
- Temperature 0.1 — детерминированный output, критичен для JSON-парсинга.
- 7B не запускать (ограничение из state.md: "qwen2.5:3b и 7B — не запускать").
- 1.5B достаточно для tool selection (3 простых инструмента, чёткий промпт).

## Архитектура agent.py

### Инструменты (TOOLS)
Три read-only обёртки над HTTP-эндпоинтами:

| Инструмент | Эндпоинт | Аргументы |
|---|---|---|
| `get_notes` | GET /notes | нет |
| `search_notes` | GET /search?q=... | q (string, required) |
| `get_digest` | GET /digest?date=... | date (string, optional) |

### Валидация аргументов (`validate_arguments`)
- Проверяет наличие `required` полей из схемы инструмента.
- Проверяет типы: string → str, number → int/float, boolean → bool, array → list, object → dict.
- Возвращает строку ошибки или None.
- Ошибка валидации → сообщение пользователю в контекст, агент пробует снова.

### Парсинг ответа модели (`parse_response`)
Три уровня fallback:
1. Прямой `json.loads(raw)` — если модель вернула чистый JSON.
2. Regex ````(?:json)?\s*\n?(.*?)\n?``` ` — если JSON в markdown-блоке.
3. Regex `\{.*\}` — первый JSON-объект в тексте.
4. Fallback: `{"answer": raw.strip()}` — если ничего не сработало.

### Agent-цикл (`run_agent`)
```
messages = [system_prompt, user_query]
for step in 1..max_steps:
    response = model(messages)
    parsed = parse_response(response)
    if "tool" in parsed:
        validate(parsed.arguments)
        result = call_tool(parsed.tool, parsed.arguments)
        messages.append(assistant_content)
        messages.append(f"Результат {tool}: {result}")
    elif "answer" in parsed:
        return {"answer": parsed.answer, "steps": step, "tool_calls": [...] }
    else:
        messages.append(raw)
        messages.append("Ответь строго JSON...")
```

### Логирование
Формат: `[agent] шаг N: инструмент X(args)` или `[agent] шаг N: финальный ответ`.
В консоль на каждом шаге.

### Возврат
```json
{
  "answer": "текст ответа",
  "steps": 3,
  "tool_calls": [
    {"tool": "get_notes", "arguments": {}, "result": "[...]"}
  ]
}
```

## Использование
```bash
cd py_llm/src
python agent.py "Какие заметки за 2026-12-10?"
python agent.py "Найди всё про дедлайн"
python agent.py "Что нового сегодня?"
```

Перед запуском:
1. `ollama serve` (модель qwen-fast должна быть загружена)
2. `python server.py` (сервер на порту 8123)
3. `curl -X POST http://127.0.0.1:8123/warmup` (прогрев, если модель холодная)
4. `python agent.py "вопрос"`
