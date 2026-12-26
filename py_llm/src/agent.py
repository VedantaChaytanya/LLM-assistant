"""Агентный цикл с tool calling — read-only обёртки над эндпоинтами сервера."""
import json
import os
import re
import sys
from datetime import date

import requests

SERVER_URL = (os.environ.get("SERVER_URL") or "http://127.0.0.1:8123").rstrip("/")
OLLAMA_URL = (os.environ.get("OLLAMA_URL") or "http://localhost:11434").rstrip("/")
MODEL = os.environ.get("ASSISTANT_MODEL") or "qwen-fast"
TIMEOUT = int(os.environ.get("TIMEOUT") or "120")
MAX_STEPS = int(os.environ.get("MAX_STEPS") or "5")

# ---------- Инструменты ----------

TOOLS = [
    {
        "name": "get_notes",
        "description": "Получить список всех заметок из базы",
        "parameters": {},
    },
    {
        "name": "search_notes",
        "description": "Полнотекстовый поиск по заметкам и чатам",
        "parameters": {
            "type": "object",
            "properties": {
                "q": {
                    "type": "string",
                    "description": "Запрос для поиска (одно или несколько слов)",
                },
            },
            "required": ["q"],
        },
    },
    {
        "name": "get_digest",
        "description": "Сводка дня по заметкам за указанную дату",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Дата в формате YYYY-MM-DD (если не указано — текущая дата)",
                },
            },
            "required": [],
        },
    },
]

SYSTEM_PROMPT = (
    "Ты — локальный ассистент. У тебя есть доступ к read-only инструментам "
    "через HTTP-запросы к серверу на порту 8123.\n\n"
    "Доступные инструменты:\n"
    "1. get_notes — получить список всех заметок. Аргументов нет.\n"
    "2. search_notes — полнотекстовый поиск по заметкам и чатам. Аргумент: q (строка, запрос).\n"
    "3. get_digest — сводка дня по заметкам. Аргумент: date (YYYY-MM-DD, необязательно).\n\n"
    "Примеры.\n"
    "Вызов инструмента:\n"
    '{"tool": "get_digest", "arguments": {}}\n'
    "Финальный ответ:\n"
    '{"answer": "<краткий ответ по данным из результата инструмента>"}\n\n'
    "Правила:\n"
    "- Если нужен инструмент, ответь ТОЛЬКО JSON-объектом:\n"
    '  {"tool": "имя_инструмента", "arguments": {"ключ": "значение"}}\n'
    "- Имя инструмента пиши ВНУТРИ JSON в поле tool. Никогда не называй инструмент вне JSON.\n"
    "- В поле answer пиши свой ответ на основе РЕЗУЛЬТАТА инструмента. Не выдумывай и не копируй примеры.\n"
    "- Если достаточно информации для ответа — ответь ТОЛЬКО JSON-объектом:\n"
    '  {"answer": "текст ответа"}\n'
    "- Не задавай вопросов пользователю, используй только инструменты.\n"
    "- Не описывай свои действия, только вызывай инструменты или давай ответ.\n"
    "- Если инструмент вернул ошибку — попробуй другой или дай ответ по имеющимся данным.\n"
    "- Максимум {max_steps} шагов. Не повторяй один и тот же инструмент без причины.\n"
)

# ---------- Вызов инструментов ----------


def call_tool(name: str, arguments: dict) -> str:
    """Вызвать инструмент по имени с аргументами, вернуть результат как строку."""
    if name == "get_notes":
        resp = requests.get(f"{SERVER_URL}/notes", timeout=TIMEOUT)
        resp.raise_for_status()
        return json.dumps(resp.json(), ensure_ascii=False, indent=2)

    if name == "search_notes":
        q = arguments.get("q", "")
        if not q:
            return json.dumps({"error": "нужен параметр q"}, ensure_ascii=False)
        resp = requests.get(f"{SERVER_URL}/search?q={requests.utils.quote(q)}", timeout=TIMEOUT)
        resp.raise_for_status()
        return json.dumps(resp.json(), ensure_ascii=False, indent=2)

    if name == "get_digest":
        d = arguments.get("date", "")
        url = f"{SERVER_URL}/digest"
        if d:
            url += f"?date={requests.utils.quote(d)}"
        resp = requests.get(url, timeout=TIMEOUT)
        resp.raise_for_status()
        return json.dumps(resp.json(), ensure_ascii=False, indent=2)

    return json.dumps({"error": f"неизвестный инструмент: {name}"})


def validate_arguments(tool_name: str, arguments: dict) -> str | None:
    """Проверить аргументы инструмента по схеме. Вернуть ошибку или None."""
    tool_schema = next((t for t in TOOLS if t["name"] == tool_name), None)
    if not tool_schema:
        return f"неизвестный инструмент: {tool_name}"

    # Защита от date-галлюцинации
    if tool_name == "get_digest":
        d = arguments.get("date", "")
        if d:
            m = re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)
            if not m or not ("2026-11-01" <= d <= date.today().isoformat()):
                return ("дата вне диапазона истории проекта (история начинается "
                        "2026-11-01). Не выдумывай дату: для «сегодня» вызывай "
                        "get_digest без аргумента date")

    required = tool_schema.get("parameters", {}).get("required", [])
    for field in required:
        if field not in arguments:
            return f"отсутствует обязательный аргумент: {field}"

    properties = tool_schema.get("parameters", {}).get("properties", {})
    for key, value in arguments.items():
        if key in properties:
            expected_type = properties[key].get("type")
            type_map = {"string": str, "number": (int, float), "boolean": bool, "array": list, "object": dict}
            if expected_type and not isinstance(value, type_map.get(expected_type, object)):
                return f"аргумент '{key}' должен быть {expected_type}, получено {type(value).__name__}"

    return None


# ---------- Парсинг ответа модели ----------


def parse_response(raw: str) -> dict:
    """Извлечь JSON из ответа модели (возможно, в markdown-блоках)."""
    # Сначала пробуем как есть
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Пробуем найти JSON в markdown-блоках ```json ... ```
    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Пробуем найти первый JSON-объект в тексте
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    return {"unknown": raw.strip()}


# ---------- Agent-цикл ----------


def run_agent(user_query: str, max_steps: int = MAX_STEPS) -> dict:
    """Запустить агентный цикл. Вернуть {"answer": ..., "steps": N, "tool_calls": [...]}.
    
    Args:
        user_query: вопрос пользователя.
        max_steps: максимальное число шагов (вызовов модели).
    
    Returns:
        dict с полями answer, steps, tool_calls.
    """
    system_text = SYSTEM_PROMPT.replace("{max_steps}", str(max_steps))
    system_text += (
        f"\n\nСегодняшняя дата: {date.today().isoformat()}. "
        "Если пользователь спрашивает про «сегодня», вызывай get_digest БЕЗ аргумента date — "
        "сервер сам подставит текущую дату. Дату указывай, только если пользователь назвал её явно."
    )
    messages = [
        {"role": "system", "content": system_text},
        {"role": "user", "content": user_query + f" (Сегодня {date.today().isoformat()})"},
    ]

    steps = 0
    tool_calls = []
    final_answer = None

    while steps < max_steps:
        steps += 1
        print(f"[agent] шаг {steps}/{max_steps}")

        # Вызов модели
        payload = {
            "model": MODEL,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": 0.1},
        }
        try:
            resp = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=TIMEOUT)
            resp.raise_for_status()
            raw = resp.json().get("message", {}).get("content", "").strip()
            print(f"[agent] шаг {steps}: ответ модели: {raw[:300]}")
        except requests.RequestException as e:
            error_msg = f"Ошибка вызова модели: {e}"
            print(f"[agent] {error_msg}")
            messages.append({"role": "assistant", "content": f"Ошибка: {error_msg}"})
            continue
        except (json.JSONDecodeError, ValueError) as e:
            error_msg = f"Ошибка парсинга ответа модели: {e}"
            print(f"[agent] {error_msg}")
            messages.append({"role": "assistant", "content": f"Ошибка: {error_msg}"})
            continue

        parsed = parse_response(raw)

        # Проверяем: инструмент или ответ
        if "tool" in parsed and "arguments" in parsed:
            tool_name = parsed["tool"]
            arguments = parsed["arguments"]

            # Валидация аргументов
            err = validate_arguments(tool_name, arguments)
            if err:
                msg = f"[agent] шаг {steps}: инструмент {tool_name} — ошибка аргументов: {err}"
                print(msg)
                messages.append({"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)})
                messages.append({"role": "user", "content": f"Ошибка валидации: {err}. Исправь и попробуй снова."})
                continue

            # Логирование вызова
            args_str = json.dumps(arguments, ensure_ascii=False)
            print(f"[agent] шаг {steps}: {tool_name}({args_str})")

            # Вызов инструмента
            result = call_tool(tool_name, arguments)
            tool_calls.append({"tool": tool_name, "arguments": arguments, "result": result})

            messages.append({"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)})
            messages.append({"role": "user", "content": f"Результат {tool_name}: {result}"})

        elif "answer" in parsed:
            final_answer = parsed["answer"]
            print(f"[agent] шаг {steps}: финальный ответ")
            break
        else:
            # Не распознали — пробуем снова
            msg = f"[agent] шаг {steps}: не распознан ответ модели, повторяю"
            print(msg)
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": "Ответь строго JSON: либо {\"tool\": \"...\", \"arguments\": {...}}, либо {\"answer\": \"...\"}."})

    if final_answer is None:
        final_answer = f"Не удалось дать ответ за {max_steps} шагов. Вот что было собрано:\n"
        for tc in tool_calls:
            final_answer += f"\n  {tc['tool']}({json.dumps(tc['arguments'], ensure_ascii=False)}): {tc['result'][:200]}..."

    return {
        "answer": final_answer,
        "steps": steps,
        "tool_calls": tool_calls,
    }


# ---------- CLI ----------


def main():
    if len(sys.argv) < 2:
        print("Использование: python agent.py <вопрос>")
        sys.exit(1)

    query = " ".join(sys.argv[1:])
    print(f"[agent] вопрос: {query}")
    print(f"[agent] сервер: {SERVER_URL}, модель: {MODEL}, max_steps: {MAX_STEPS}")
    print()

    result = run_agent(query)

    print()
    print(f"[agent] итого шагов: {result['steps']}")
    if result["tool_calls"]:
        print("[agent] вызовы инструментов:")
        for tc in result["tool_calls"]:
            print(f"  - {tc['tool']}({json.dumps(tc['arguments'], ensure_ascii=False)})")
    print()
    print("[agent] ответ:")
    print(result["answer"])


if __name__ == "__main__":
    main()
