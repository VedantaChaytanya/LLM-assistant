# LLM-assistant

Локальный LLM-ассистент: бэкенд (FastAPI) + локальная модель через Ollama + гибридный RAG по базе заметок. Разработка ведётся с мобильного устройства (Termux), бэкенд работает и на телефоне, и на ПК с одним и тем же кодом.

## Стек
- **Бэкенд:** Python, FastAPI, SQLite (FTS5).
- **LLM:** локальный инференс через Ollama — `qwen2.5:1.5b` для генерации, `bge-m3` для эмбеддингов.
- **Качество кода:** ruff для линтинга, pytest для тестов.
- **CI/CD:** GitHub Actions, Ubuntu, Python 3.11.

## Возможности
- Асинхронная интеграция с Ollama с таймаутом запроса.
- Fallback: если Ollama недоступна, ассистент не падает, а возвращает осмысленную заглушку (<1 мс).
- Метрика TTFT (Time To First Token) на каждый ответ, порог ≤ 3 с.
- Контрактный ответ: словарь с полями answer, time, source (ollama | fallback).
- **Гибридный RAG (v0.2):** лексический поиск (SQLite FTS5) + векторный (bge-m3), слияние по RRF (Reciprocal Rank Fusion), подмешивание найденных заметок в промпт.
- Флаг `concise`: краткие ответы по запросу.
- В каждом ответе: `answer`, `sources` (какие заметки попали в контекст), `latency_ms`.

## Эндпоинты
- `POST /chat` — диалог с ассистентом (параметры: `message`, `concise`).
- `POST /organize` — структурирование заметок.
- `GET /notes` — список заметок.
- `GET /stats` — метрики (TTFT и др.).

## Конфигурация

Адрес Ollama читается из переменной окружения:

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | адрес сервера Ollama |

Один и тот же код работает в двух конфигурациях:
- **ПК:** Ollama локально, переменную задавать не нужно.
- **Телефон (Termux):** бэкенд на телефоне, Ollama на ПК по локальной сети — адрес ПК задаётся переменной.

## Как запустить на ПК (Windows)

1. Убедиться, что Ollama запущена: `Get-Process ollama*` (или запустить `ollama serve`).
2. Проверить, что модели скачаны: `ollama list` — там должны быть `qwen2.5:1.5b` и `bge-m3`.
3. Сервер:
   ```
   cd backend
   python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```
4. Тест (второе окно PowerShell):
   ```
   chcp 65001
   $body = '{"message": "как выйти из termux", "concise": true}'
   $raw = Invoke-WebRequest -Uri http://localhost:8000/chat -Method Post -ContentType "application/json; charset=utf-8" -Body $body
   [System.Text.Encoding]::UTF8.GetString($raw.RawContentStream.ToArray()) | ConvertFrom-Json
   ```

## Как запустить на телефоне (Termux)

1. Клонировать репозиторий, поставить зависимости: `pip install fastapi uvicorn requests`.
2. Запуск с адресом ПК с Ollama (подставить реальный IP ПК):
   ```
   cd ~/LLM-assistant/backend
   OLLAMA_URL="http://192.168.1.50:11434" python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   Вместо `192.168.1.50` — реальный IP ПК (узнать: `ipconfig | findstr IPv4`).
3. Тест (вторая сессия Termux):
   ```
   curl -s -X POST http://localhost:8000/chat -H "Content-Type: application/json; charset=utf-8" -d '{"message": "как выйти из termux", "concise": true}'
   ```

## Замеры (ориентиры)

Первый запрос после простоя медленный: Ollama держит модель в памяти ~5 минут.

| Конфигурация | latency_ms |
|---|---|
| Телефон, холодная модель на ПК | ~30 000 |
| Телефон, модель прогрета | ~6 000 |
| ПК, тот же вопрос | ~5 000 |

Вывод: узкое место — генерация на ПК, а не сеть или поиск. Прогрев модели важнее мощности клиента.

## Типичные проблемы

- `Connection refused (11434)` — Ollama не запущена или `OLLAMA_URL` указывает не туда. Проверить: `curl http://<адрес>:11434/api/tags`.
- `address already in use` — висит старый процесс: `pkill -f uvicorn` (Termux) и запустить заново.
- Кириллица в ответе битая (PS 5.1) — использовать приём с `Invoke-WebRequest` и UTF8.GetString из раздела «Как запустить на ПК».
- Телефон не видит ПК — оба устройства в одной Wi-Fi-сети, IP ПК актуален, Windows не блокирует порт 11434 брандмауэром.

## Структура проекта
- `backend/` — FastAPI-приложение, гибридный поиск, Modelfile.
- `py_llm/` — клиент LLM и тесты.
- `lib/` — Flutter-приложение (в планах).

## Дорожная карта
- [x] RAG на SQLite FTS: поиск по заметкам, подмешивание фактов в промпт (скрипт миграции `init_fts.py`).
- [x] Гибридный поиск: FTS5 + векторный (bge-m3), слияние RRF.
- [ ] Профили моделей через Modelfile: быстрый чат / качественный organize.
- [ ] Артефакты со статусами: approve / reject / edit в клиенте.
- [ ] Экспорт заметок.
- [ ] Flutter-клиент.
