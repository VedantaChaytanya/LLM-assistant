# LLM-assistant

Локальный LLM-ассистент: мобильный клиент (Flutter) + бэкенд (FastAPI) + локальная модель через Ollama. Полный цикл разработки выполняется с мобильного устройства (Termux).

## Стек
- **Клиент:** Flutter / Dart.
- **Бэкенд:** Python, FastAPI, SQLite.
- **LLM:** локальный инференс через Ollama, кастомный Modelfile.
- **Качество кода:** ruff для линтинга, pytest для тестов.
- **CI/CD:** GitHub Actions, Ubuntu, Python 3.11.

## Возможности (v0.1 — ядро ассистента)
- Асинхронная интеграция с Ollama с таймаутом запроса.
- Fallback: если Ollama недоступен, ассистент не падает, а возвращает осмысленную заглушку (<1 мс).
- Метрика TTFT (Time To First Token) на каждый ответ, порог ≤ 3 с.
- Контрактный ответ: словарь с полями answer, time, source (ollama | fallback).

## Эндпоинты
- `POST /chat` — диалог с ассистентом.
- `POST /organize` — структурирование заметок.
- `GET /notes` — список заметок.
- `GET /stats` — метрики (TTFT и др.).

## Структура проекта
- `backend/` — FastAPI-приложение и Modelfile.
- `py_llm/` — клиент LLM и тесты.
- `lib/` — Flutter-приложение.
- `test/` — тесты и артефакты проверок.

## Как запустить локально
pip install pytest requests pytest py_llm/tests/ -v 
## Дорожная карта
- [ ] RAG на SQLite FTS: поиск по заметкам, подмешивание фактов в промпт (скрипт миграции `init_fts.py`).
- [ ] Профили моделей через Modelfile: быстрый чат / качественный organize.
- [ ] Артефакты со статусами: approve / reject / edit в клиенте.
- [ ] Экспорт заметок.
