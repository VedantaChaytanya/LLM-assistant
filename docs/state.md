> НАЧАЛО СЕССИИ: сначала прочитай docs/roadmap.md (истоки и вехи), потом этот файл.
# Состояние проекта (обновлять после каждого закрытого шага)

Последний закрытый шаг: 6b — живость подтверждена из приложения
(hello из клиента ~7 с, из консоли 1,9 с, source: ollama;
повторный запрос 24,9 → 1,9 с — keep_alive работает).
1.1 Параллельные сообщения — закрыто, тест пройден (02.12).
README обновлён: два бэкенда описаны честно, актуальные замеры.
День недели и дата в системном промпте (WEEKDAYS_RU, build_prompt) — закрыто 19.12, тесты test_prompt_time.py 4 зелёных. Баг «модель врёт про день недели» — устранён: усилен instruction «доверяй только этой строке» (модель qwen2.5:1.5b игнорировала системный промпт, полагаясь на внутренние знания о дате).

Следующий шаг: task22 шаг 4 — guard_fence: склейка verdict(fence) с Guard по плану docs/_plan_task22_step4.md.

Документы: план = docs/plan_py_llm.md, состояние = docs/state.md, вехи = docs/roadmap.md.
diary.md удалён как дубль roadmap.md (02.12).

Соглашения:
- Правки через PowerShell — только ASCII; русский текст в коде —
  через \u-коды в python-скриптах или руками в VS Code (сохранять UTF-8)
- После правок: закрыть приложение, проверить llm_chat.exe
  в диспетчере задач, потом flutter run -d windows
- Память проекта: docs/roadmap.md + docs/state.md; в новой беседе
  присылать state.md первым сообщением
- После каждой смысловой правки — прогон eval, результат в state.md;
  вечерний коммит

Открытые вопросы:
- Выброс ~30 с на длинном вопросе (Python vs Dart) при прогретой
  модели — причина не ясна (рестарт Ollama? bge-m3? лог?)
- Тестовая запись «old github session, month ago» сидит в chat.db
  (удаление: cleanup_test.py), счётчик зеркала 12 → станет 11
- bge-m3 не установлен; векторный поиск main.py молча работает на FTS
- Базы разошлись: клиент пишет Documents\chat.db, main.py ищет
  chat.db в корне проекта — свести на шаге 9
- Статус eval id=10 на 02.12: не проверен
- Заморозка backend/main.py (порт 8000): заморозить, никаких новых фич. Причины — единственная точка входа для агентного контура (guards/fence), единый владелец chat.db, экономия ОЗУ (8 ГБ), расхождение контрактов A/B (message/answer vs text/response) как растущий техдолг. Удаление backend/ — после живого прогона Flutter через 8123. RRF из backend/main.py — кандидат на сравнение с бустом 2.0 по eval-метрикам; не переносился, остался в замороженном A.
- test_prompt_time.py переключён с backend/main.py на assistant.py (коммит 3590182): тесты проверяют build_system_prompt() из src/assistant.py, а не build_prompt() из backend.
- test_ttft_below_threshold: метка xfail снята, тест проходит на прогретой модели (keep_alive 30m, ttft < 3 с). Добавлена проверка доступности Ollama (socket check localhost:11434) — в CI без Ollama тест скипается, а не падает.
- правка кодировки строк в test_smoke.py (мojibake "РџСЂРёРІРµС‚" -> нормальный UTF-8 "Привет"); все тесты переписаны на чистый UTF-8.

Железо и модели (ПК, 4 ГБ ОЗУ):
- ollama установлена; модели: qwen2.5:1.5b (основная), qwen-fast и
  qwen-organize (копии 1.5b с промптами), qwen2.5:3b и 7B — не запускать
- Замеры 02.12: холодный старт ~25 с (консоль), прогретый ~1,9 с;
  из клиента ~4,5–7 с; порог TTFT ≤ 3 с пока не достигнут

## 05.12.2026
- [9] ЗАКРЫТ: живая база — Documents\chat.db; корневые chat.db (1 запись от 25.11) и assistant.db удалены; путь main.py на Documents — в шаге [7].

## 05.12.2026 (diagnostika latentnosti)
- Top-latency in Documents\chat.db: 33,5 s (voros 7 simbv.), 30,0 s (41), 21,0 s (35), 19,5 s (6), 16,9 s (103).
- Vobrosy NS korreliuujt s dlinoi voprosa: 33,5 s i 19,5 s na rovnyx zaprosach. Gipoteza "dolgaya generatsiya" otverguta.
- Pattern: vplesk vputri sessii (02.12: 7 s v 20:03, 30 s v 20:05, 6 s v 20:06) - pohoje na perezaruzku modeli (keep_alive), a ne na generatsiyu.
- 8 iz 19 zapisey bez latency_ms (KFALT) - ranhnee zapisi ne logirovali metriku.
- Rezoluciea: keep_alive v server.py (uvelitchit/-go libo postaviti specificieskij), proverka starta. V assigment Gigacodu NS vhodit - server.py v spiske zapretov.

## 05.12.2026 latency diag
- Top: 33.5s (7 chars), 30.0s (41), 21.0s (35), 19.5s (6), 16.9s (103).
- Spikes on short prompts -> not generation. Mid-session burst (02.12: 7s -> 30s -> 6s) -> model reload (keep_alive), not long output.
- 8/19 rows have latency_ms NULL (early builds did not log it).
- Fix: set keep_alive in server.py. Server.py is OUTSIDE GigaCode task (v0.3 separate step).
## 05.12.2026 giga acceptance
- Accepted: portable paths via path_provider (mirror_main), async init (main.dart), 120s timeouts (assistant_api).
- pubspec untouched; pub get ok; analyze: 4 issues all baseline (flutter_lints absent from pubspec - preexisting, fix in v0.3).
- Open: mirror entry point removed - ask how MirrorApp launches now.
## 05.12.2026 roadmap v0.3
- [10] keep_alive in server.py, fix 30s reloads; check: prompt,10min pause,prompt - second not 30s. Not GigaCode task.
- [11] flutter_lints into pubspec; may flag old code, do gradually.
- [12] ask GigaCode: how MirrorApp launches now; close or restore.
- [13] TTFT recheck after [10]; client 4.5-7s vs 3s target.
- Order: 12,10,11,13.

## 2026-12-05 — [12] закрыт
Точка входа одна: lib/main.dart (sqfliteFfiInit, databaseFactoryFfi — строка 25, initMirrorPaths, runApp). MirrorApp — третья вкладка TabBar. Строка FFI-фабрики уже была в истории (коммит 0c8c491). analyze: базовые 4 issues.

## 2026-12-05 — разведка по разбору суперагента
Подтверждено: заметки декоративны (404 на /notes, /organize, /note_feedback; таблицы notes нет; assistant_api.dart не импортируется), _isSending никогда не существовала, roadmap.md заменён дневником (2544c12), requirements.txt нет.
Не подтвердилось: origin доступен (GitHub жив); база одна — Documents\chat.db (chats, 18 записей), root-баз нет; хардкод пути в lib/ не найден.
Не проверено: дифф 918e5b2 (EPERM), существование backend/main.py.bak.
Новые задачи: [14] заметки-эндпоинты на мосте, [15] FTS-триггеры, [16] честный fallback, [17] ttft→latency. Порядок: 9, 14, 15, 16, 17.

## 2026-12-05 — [9] и [14] закрыты
[9] Единая база: Documents\chat.db, портативные пути через ASSISTANT_DB_PATH (server.py, backend/main.py, mirror_screen.dart, mirror_main.dart), инициализация схемы при старте (CREATE TABLE IF NOT EXISTS chats, DROP/CREATE notes). analyze: 4 issues.
[14] Эндпоинты на мосте (py_llm/src/server.py): GET /notes, POST /organize, POST /note_feedback. Контракт с notes_screen.dart: поля id, title, category, summary, created_at; /organize без тела сканирует последние 20 записей chats; DROP TABLE IF EXISTS notes в обеих схемах. Прогон эндпоинтов и проверка контракта — первый шаг завтра.
# Состояние проекта — 2026-12-06

Цель: локальный LLM-ассистент с гибридным RAG (FastAPI + Ollama, qwen-семейство).

Закрыто:
- Единая схема init_schema без DROP, chats сохраняет историю (49f5d2a).
- Контракт /organize с extract_note исправлен, JSON-режим для extract-вызовов.
- Живой прогон: POST /organize → inserted: 10 из 18 реплик, notes наполнены,
  история chats = 18 цела.

Известные ограничения:
- Дубли заметок: organize сканирует весь chats без учёта «уже извлечено».
  Лечение — поле source_chat_id в notes на этапе FTS.
- Прямой POST /api/extract не проверен из-за медленной машины (таймаут Ollama).
  Проверить при свободных ресурсах.

Дальше:
- [15] FTS-полнотекстовый поиск по notes и chats, триггеры в обеих схемах.
- [16], [17] — телеметрия и миграция таймингов.
Висяки: дифф 918e5b2 (EPERM), backend/main.py.bak.

## 2026-12-10 — [15] закрыто
[15] FTS-поиск и дедуп — закрыто 2026-12-10. В db_schema.py: notes.source_chat_id с миграцией через PRAGMA table_info (без DROP), FTS5-таблицы notes_fts/chats_fts, шесть триггеров (ai/au/ad), разовый бэкфилл INSERT OR IGNORE. В server.py: /organize дедуплицирует по source_chat_id до вызова модели; /search?q= ищет по обеим FTS-таблицам (unquote, экранирование кавычек, bm25), до 10 результатов с полем source. Проверено на живой базе: первый organize inserted=11/skipped=0, второй inserted=0/skipped=11; поиск «дедлайн» вернул заметки (id 20, 25) и реплику из чатов (id 30). Известные ограничения: /organize без текста сканирует только последние 20 реплик из chats (LIMIT 20); реплики без извлечённой заметки проходят через модель при каждом прогоне. После чистки: старые автозаметки 9–18 удалены и извлечены заново с заполненным source_chat_id (теперь notes: 19); пустой chat.db в корне профиля удалён.

## 2026-12-10 — [16] закрыто
[16] Сводка дня — закрыто 2026-12-10. В server.py: GET /digest?date=YYYY-MM-DD (дефолт — текущая дата), валидация регуляркой ^\d{4}-\d{2}-\d{2}$ → 400, выборка заметок LIKE date+'%' ORDER BY id, для автозаметок подтягивается реплика-источник из chats по source_chat_id (обрезка 300 символов), промпт через assistant._chat(temperature=0.3), ответ {"date", "notes_count", "digest"}. Фолбэк без вызова модели: 0 заметок → {"notes_count": 0, "digest": "Заметок за эту дату нет"}. Проверено: 2026-12-10 → notes_count=11, 2026-11-28 → notes_count=1 («Подписки»), кривая дата → 400 без падения сервера, дефолт совпадает с явным запросом. Найден и исправлен баг: отсутствовавший import re — NameError на ?date= поймали вживую. Известное ограничение: LIKE-префикс пропускает несуществующие даты без ошибки (2026-13-45 вернёт пустой результат).

## 2026-12-11 — [17] закрыто
[17] Телеметрия таймингов модельных вызовов — закрыто 2026-12-11. В server.py замеры perf_counter вокруг фактических вызовов модели: в /digest — вокруг assistant._chat; в /organize — вокруг assistant.extract_note в трёх ветках (should_extract=false — фактическое время, inserted=1 — время до работы с sqlite, батч — total_ms как сумма только вызовов extract_note, дедуп и INSERT не считаются). Fallback /digest при 0 заметок — elapsed_ms: 0. Строка [timings] в консоль на каждом замере. Поле elapsed_ms в JSON-ответах.
- Замеры (живой прогон): тёплый вызов extract_note ~5.9 с, тёплый _chat на digest (11 заметок) ~13.9 с; холодные вызовы после простоя Ollama: 91 с (digest) и 114 с (organize батч, 11 skipped + 1 inserted).
- Решения: тайминги НЕ храним в БД — консольного лога достаточно, разброс 6–114 с делает одно число неинформативным. Холодный старт Ollama (keep_alive 5m) — отдельная задача перед [18]: прогрев модели при старте сервера. На ПК с ОЗУ 8 ГБ (платформа P7H55-M LX, CPU i5-760) keep_alive=-1 нецелесообразен — потолок ОЗУ 8 ГБ, keep_alive 30m–1h, прогрев только перед активной сессией.
- Наблюдения в бэклог: (а) семантические дубли заметок — id 19–29 дублируют id 1–8 по смыслу, дедуп по source_chat_id их не ловит; кандидат на решение — эмбеддинги на этапе RAG-гибрида. (б) [18] агентный цикл: agent.py с tool calling, инструменты — read-only обёртки над HTTP-эндпоинтами, max_steps=5, валидация аргументов, логирование шагов; фасад для state.md (GET /state), threading для блокирующих вызовов, прогрев модели при старте.
## 2026-12-11 — [18] закрыто
[18] keep_alive и ручной прогрев модели — закрыто 2026-12-11. ВНИМАНИЕ, перенумерация: задача «агентный цикл» из бэклога [17] смещается с [18] на [19], её место занял warmup (это была внеплановая задача из решений [17]). В assistant.py: DEFAULT_KEEP_ALIVE = os.environ.get("ASSISTANT_KEEP_ALIVE", "30m"), параметр keep_alive передаётся в _chat, которым пользуются answer и extract_note. В server.py: эндпоинт POST /warmup (строки ~167–176) — один вызов assistant._chat("warmup"), замер perf_counter, строка [timings] в консоль, ответ {"ok": true, "elapsed_ms": N}. Автоматический прогрев при старте сервера НЕ реализован (решение: ручной прогрев перед активной сессией).
- Замеры (живой прогон): тёплый вызов /warmup 874 мс против холодных 91–114 с из [17] — ускорение ~100x. ollama ps после прогрева: qwen-fast:latest, 1.3 GB, 100% CPU, CONTEXT 4096, UNTIL «29 minutes from now» — keep_alive 30m доехал до Ollama, модель выгружится сама через полчаса простоя.
- Уточнение инфраструктуры: сервер построен на голом http.server (BaseHTTPRequestHandler + HTTPServer), НЕ FastAPI/uvicorn; запуск — python server.py из py_llm/src; порт 8123 (не 8000). Эндпоинты: POST /api/chat, POST /api/extract, POST /organize, POST /note_feedback, POST /warmup, GET /notes, GET /search?q=..., GET /digest?date=...
- Наблюдения: GigaCode не может исполнять shell-команды (EPERM uv_spawn powershell.exe) — чтение файлов и правки работают, коммиты выполняет пользователь. Селектор модели в UI показывает CodeAgent; заявление модели «работаю под GigaCode» не совпало с селектором — сверять по UI.
- Дальше: [19] агентный цикл — agent.py с tool calling, инструменты read-only над эндпоинтами (/notes, /search, /digest), max_steps=5, валидация аргументов, логирование шагов; развилки: фасад GET /state, threading, прогрев (готов [18]), лёгкая модель 3B для выбора инструмента против 7B для ответов. План — в plan_py_llm.md.

## 2026-12-11 — [20] закрыто
[20] живой прогон агента — цикл работает: get_digest({}) без даты, финальный ответ по результату инструмента (пробежка найдена). Починено по ходу: парротинг примера из промпта (fix4), формат JSON через few-shot примеры, unknown-фолбэк переспрашивает и сам исправляется за 1 шаг. Датная валидация в validate_arguments на месте как страховка. Компонент [19] не затронут.

## 2026-12-12 — [21.1] шаг 1 закрыт
[21.1] шаг 1 — векторный слой над заметками (bge-m3, 1024 дим): сделано.
- reindex_vectors.py: пачки по 8, прогресс 3/3, 20/20 векторов за 41.8 с;
- vec_search.py: cosine top-5, семантический поиск подтверждён («бегал утром по парку» → id 30 без общих слов);
- FTS5 [15] + векторный [21] — веха 1 частично закрыта.
- 3 багфикса: (1) парсинг ответа Ollama — json.loads(resp.read().decode()) вместо json.dumps на ответе; (2) упаковка array("f") + зеркальная распаковка; (3) init_schema из db_schema в reindex_vectors.py и vec_search.py.
- Дальше: шаг 2 — API-эндпоинт /search/semantic.

## 2026-12-12 — [21.1] шаг 2 закрыт
[21.1] шаг 2 — эндпоинт POST /search/semantic в server.py: сделано.
- 4 живые проверки зелёные: (1) «дедлайн» → 200, id 20 и 25 наверху (совпадает с FTS);
  (2) «бегал утром по парку» → 200, id 30 наверху (семантический прыжок без общих слов);
  (3) пустой вход → 400 «нужно поле 'query'»;
  (4) остановленная Ollama → 503 «Семантический поиск недоступен: ...», сервер жив.
- Контракт: POST /search/semantic, query обязателен, top 1–20,
  ответ {"results": [{"id", "text", "similarity"}]};
- Слои не смешаны: server.py парсит запрос → вызывает search_by_vector() → один SELECT текстов по id.
- Дальше: шаг 3 — гибридный поиск (FTS + векторы) в справке ассистента.

## 2026-12-12 — [21.1] шаг 3 закрыт
[21.1] шаг 3 — гибридный поиск (FTS + векторы) в GET /search: сделано.
- search_hybrid.py: FTS-канал + вектор-канал, сведение по id, буст 2.0 для "both";
- server.py GET /search: заметки → hybrid_search, чаты → FTS-only;
- деградация: Ollama недоступна → FTS-only, лог [search_hybrid], сервер жив;
- веха 1 полностью закрыта: FTS [15] + вектор [21] + API [21.1] шаг 2 + гибридное сведение шаг 3.
- багфикс №1: векторный канал (`except Exception` вместо `RuntimeError`), FTS-санитизация спецсимволов, поле `similarity` в ответе.
- багфикс №2: vector-only заметки теперь с text (единый SELECT по всем id); _sanitize_fts() на FTS-чатах; расширенный regex спецсимволов.
- багфикс №3: FTS-нормировка `abs(bm25)/(1+abs(bm25))` → шкала [0,1), порядок корректен.

## 2026-12-12 — [22] подготовительная
Интегрирована архитектура агентного контура (docs/architecture_ramayana_agents (1).md) в план: веха 2 — Guard_Indra → Mentor_Gods → Oracle_Agni → Stamp_Rama → Arbiter_Rama + Sentinel_Jatayu → полный контур. Детали — в plan_py_llm.md «Веха 2: агентный контур».

## 2026-12-12 — Веха 1 «Поиск по заметкам» ЗАКРЫТА
[21] шаг 3 завершена и проверена живьём:
1. Полный гибрид: both-каналы наверху с бустом (id 20 score 1.1578,
   id 25 score 1.1228), vector-only — с заполненными title/summary.
2. Деградация (Ollama остановлена): FTS-путь даёт score = abs(bm25)/(1+abs(bm25)),
   id 20 наверху (0.517 против 0.495), порядок монотонный, чат-лог доступен.
3. По ходу устранён сервер-процесс-призрак: старый процесс удерживал порт 8123,
   из-за чего правки кода не попадали в прогоны. Проверка: netstat -ano | findstr :8123.
Отчёты: docs/_report_task21_step3*.md.
Следующая — веха 2 (Guard_Indra).

## 2026-12-12 — [22] шаг 1: Guard_Indra
Guard_Indra — проверка ответов LLM перед отправкой (по fence.py примитивам):
- guard_rerun: пустой ответ / ответ без ответной части → сигнал retry (1 раз);
- guard_facts: извлекает факты (даты, имена, суммы) → сверяет с заметками;
  не найдены → «needs_review: ...»; фактов нет → pass.
- единый контракт: GuardResult(passed: bool, reason: str); поддерживает unpack;
- тесты: 9 кейсов (2 позитивных/4 негативных для rerun, 2 позитивных/3 негативных для facts).
- не тронуто: fence.py (расширяет, не переписывает), assistant.py/server.py (интеграция в след. шаге),
  Mentor_Gods/Oracle_Agni/Stamp_Rama/Arbiter_Rama/Sentinel_Jatayu (веха 2 дальше).
Отчёт: docs/_report_task22_step1.md.

## 2026-12-13 — [22] шаг 3: интеграция Guard в конвейер ответа (запланировано)
Интеграция Guard_Indra в конвейер ответа LLM (guard_rerun + guard_facts в assistant.answer()).
Склейка verdict(fence.py) с Guard — шаг 4.
Ограничения: fence.py расширяется, не переписывается; контракт GuardResult не менять.
Сначала план на согласование, потом правки.
## 2026-12-17 — [22] шаг 3 закрыто
[22] шаг 3 — интеграция Guard в конвейер ответа — закрыто 2026-12-17.
- assistant.py: rerun_first: GuardResult | None; retry по guard_rerun(text).passed;
  перепроверка после retry; except requests.RequestException (без ValueError);
  fallback "Привет! Ты спросил: {question}"; run_guards с веткой db_degraded
  (sqlite3.OperationalError); синтетический rerun при fallback
  (no_answer_after_retry); return {response, ttft, source, guards, guard_failed}.
- guards.py: в run_guards добавлена facts_result = guard_facts(response).
- conftest.py: изолированная БД для тестов.
- Инцидент: assistant.py усечён до 3 байт; восстановлен по контракту
  test_guards.py + диффам. Урок: коммит после каждого шага, правки — в VS Code.
- Тесты: 29 passed + 1 xpassed (test_ttft_below_threshold, прогретая модель).
- Приёмка A1 (флаг доходит до клиента и в логи) — не проверена живьём;
  первый шаг следующей сессии.
Коммит: 50d4e6d.
## 2026-12-17 — приёмка A1 (шаг 3) закрыта живьём
- Живой прогон POST /api/chat: guards (rerun, facts) и guard_failed дошли до клиента;
  fallback-ветка проверена: source=fallback, rerun=no_answer_after_retry,
  guard_failed=true. Happy-ветка (guard_failed=false) — при следующем прогоне.
- Наблюдение: ttft 2.25 с при двух попытках — похоже на ConnectionError
  (Ollama не запущена), проверить /api/tags.
