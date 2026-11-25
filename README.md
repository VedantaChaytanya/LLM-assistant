# LLM-assistant

🧠 Локальный LLM-ассистент: TTFT ≤ 3 с, контрактный ответ, CI-контроль. Работает на слабом железе (4 ГБ RAM), с fallback и метрикой источника.

## Python LLM Core (py_llm) — v0.1

Модуль на Python внутри мультистекового репозитория (Flutter + Python).

- **Изоляция CI:** пайплайн запускается только при изменениях в папке py_llm/ (через paths: [ "py_llm/**" ]).
- **Автотесты:** pytest (smoke-тест, включая контракт ответа с полем source).
- **Качество кода:** ruff для линтинга.
- **CI/CD:** GitHub Actions, рантайм Ubuntu, Python 3.11.
- **Практичность:** весь цикл (правка → коммит → статус) выполняется с мобильного устройства (Termux).

## Дорожная карта

- **v0.1** — ядро ассистента (готово ✅).
- **v0.2** — API-сервер на базе ядра py_llm, подключение Flutter-приложения (backend + mobile).
- **v0.3** — заметки-артефакты: ответы как структурированные заметки с тегами и summary.
## Backend (FastAPI)

Полноценный сервер с историей, заметками, статистикой и метриками TTFT.

- Эндпоинты: `/chat`, `/history`, `/organize`, `/notes`, `/stats`
- Хранение: SQLite (`chat.db`)
- Модель: локальная через Ollama (конфиг в `backend/Modelfile`)
- Статус: ✅ полностью воспроизводим из клона, протестирован

### Быстрый старт

```bash
# Установить зависимости
pip install fastapi uvicorn requests pydantic

# Запустить сервер
python -m uvicorn backend.main:app --reload --port 8000

# Проверить работоспособность
curl http://localhost:8000/stats
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" -d '{"message":"Hello, test from new clone!"}'
### Метрики

- TTFT ≤ 3 с (холодный старт может быть дольше из-за загрузки модели)
- Чат ≤ 15 с
- Organize ≤ 35 с
