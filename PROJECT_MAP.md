# PROJECT_MAP — карта проекта LLM-assistant: код + замысел

_Составлено 2026-12-23 по локальному репозиторию `C:\Users\Boss\LLM-assistant-git` (HEAD `412e275`, ветка `main`; на GitHub — тот же коммит). Карта описывает две вещи и не смешивает их: **что работает сейчас** (проверено по коду) и **куда проект задуман** (по документам-замыслам). Номера строк — на коммит `412e275` (относительно `5cf8d55` изменён только PROJECT_MAP); при правках сверяйте номера._

## 1. Что это и куда идёт

Локальный офлайн-ассистент для Windows: Flutter-клиент (Чат, Заметки, Зеркало) → Python-сервер `http.server` :8123 → Ollama (`qwen-fast`, `bge-m3`) → SQLite `Documents\chat.db` (FTS5 + векторы `note_vectors`).

Три вещи, которые и составляют конечный образ проекта:
1. **RAG-чат**: вопрос → поиск по заметкам → ответ с источниками (сейчас не подключён: шаг `[23]`).
2. **Агентный контур «Рамаяна»** — надёжность и безопасность: Guard → Mentor → Oracle → Stamp → Arbiter/Sentinel → Fence → Trust → Curator → Recon → InvariantCheck (`docs/architecture_agents_ramayana.md`, `..._part2.md`, `docs/plan_steps_v2.md`).
3. **«Зеркало привычек»** — смысловое ядро для пользователя: показывает его повторяющиеся темы из собственной истории, не оценивая (`docs/mirror_of_habits.txt` v5, трек B в `plan_steps_v2.md`).

Документы-замыслы (НЕ описание текущего кода):
- `docs/mirror_of_habits.txt` — ТЗ «Зеркала» v5 (полностью, включая конституцию и антипаттерны).
- `docs/plan_py_llm.md` — план шагов `[1]`–`[25]`; констатирует: «Точка горизонта — „Зеркало привычек“ (ТЗ: docs/mirror_of_habits.txt v5)».
- `docs/plan_steps_v2.md` — главный план (по правилу `roadmap.md`: «при расхождении главный — plan_steps_v2.md»): трек A (Рамаяна) + трек B (Зеркало v5 → v6).
- `docs/architecture_agents_ramayana.md` / `_part2.md`, `docs/ideas_backlog.md`, `docs/roadmap.md`, `docs/specs/*`.

## 2. Схема потоков (как есть в коде)

```text
Flutter (lib/main.dart, notes_screen.dart, mirror_screen.dart)
 │   ├─ POST /api/chat {"text"} ───► server.py:185 ─► assistant.answer() ─► Ollama /api/chat
 │   ├─ GET  /notes, POST /organize, /note_feedback ─► server.py ─► SQLite (notes)
 │   ├─ /search, /plan, /digest, /search/semantic — эндпоинты есть; UI их сейчас не вызывает
 │   └─ DIRECT SQLite: chat.db (история, запись chats; зеркало читает read-only)

py_llm/src/server.py :8123 (HTTPServer, глобальный Assistant() строка 16)
 ├─ assistant.py ─ guards.py (guard_rerun, guard_facts; run_guards в answer)
 ├─ search_hybrid.py:31 ─ vec_search.py:29 ─ embedder.py ─► Ollama /api/embed
 ├─ planner.py:42 ─► SQLite
 └─ db_schema.py (init_schema: server.py:341 при старте + search_hybrid:41, vec_search:39, guards:199, planner:65, reindex:25)

agent.py — отдельный CLI-агент (не импортируется server.py): /notes, /search, /digest + Ollama /api/chat, read-only, max 5 шагов

backend/main.py — FastAPI :8000, не подключён к Flutter; свой RAG (RRF), /chat и /health; заморожен; тесты py_llm от него зависят (test_sanitize.py:12)
```

## 3. Модули кода

| Файл | Роль | Статус |
|---|---|---|
| `py_llm/src/server.py` | HTTP-мост :8123: `/notes`, `/search`, `/plan`, `/digest`, `/api/chat`, `/api/extract`, `/warmup`, `/organize`, `/note_feedback`, `/search/semantic` | работает |
| `py_llm/src/assistant.py` | `Assistant._chat`, `.answer` (98), `.extract_note` (140); system-промпт, fallback, sanitize | работает |
| `py_llm/src/guards.py` | `guard_rerun` (288), `guard_facts` (315), `run_guards` (344); `_check_facts_against_notes` (225) — мёртвый код | работает; это постфильтр ответа, не перехват действий |
| `py_llm/src/search_hybrid.py` | `hybrid_search` (31): FTS5 + векторы, буст 2.0 | работает |
| `py_llm/src/vec_search.py` | `search_by_vector` (29): косинус по `note_vectors` | работает |
| `py_llm/src/embedder.py` | `embed_texts`: Ollama `/api/embed`, `bge-m3` | работает |
| `py_llm/src/planner.py` | `generate_plan` (42), `DB_PATH` (18) | работает |
| `py_llm/src/db_schema.py` | `init_schema` (5): chats, notes, notes_fts, chats_fts, note_vectors, триггеры | работает |
| `py_llm/src/reindex_vectors.py` | бэкфилл `note_vectors`; **баг**: `zip(batch, embeddings)` после фильтра `texts` (48–62) | чинить шагом 1 |
| `py_llm/src/agent.py` | CLI-цикл read-only с tool calling; к серверу/клиенту не подключён | есть, не в UI |
| `py_llm/src/fence.py`, `trust_levels.py` | скелеты (сценарии 6–7 части 2): периметр+цепочка подтверждений; уровни OWN/NOTE/UNVERIFIED и `build_context` | не импортируются, **задел на вехи 7–8** |
| `backend/main.py` | FastAPI :8000, свой RAG (RRF), `/chat`, `/health` | заморожен |
| `lib/main.dart` | `MyApp`, вкладки, `ChatScreen` (kBackendUrl 15–18; `chat.db` 88–89; `/api/chat` 173–185) | работает; `guard_failed` не читается (184–185) |
| `lib/notes_screen.dart` | `/notes`, `/organize`, `/note_feedback` | работает |
| `lib/mirror_screen.dart`, `mirror_main.dart` | «Зеркало»: расчёт целиком в Dart на клиенте, `chat.db` read-only; темы — заглушка `topics` | демо-прототип v0.1 на заглушках (подробно — раздел 5) |
| `lib/services/assistant_api.dart` | класс `AssistantApi`, никем не импортируется | мёртвый |
| `py_llm/src/agents/`, `tools/`, `rules/`, `pipeline.py`, `stamp.py`, `oracle.py`, `policy.yaml`, `learned_rules.json`, `docs/reports_agents/`, `py_llm/tests/redteam/` | всё из архитектуры «Рамаяны» | **в коде отсутствует** (только документы) |
| серверной части «Зеркала» (Python) | — | **нет**: поиск по `py_llm/` не находит ни `mirror`, ни `зеркал`; всё в `lib/mirror_*.dart` |

## 4. Замысел: агентный контур «Рамаяна» — паттерн → где в коде

| Идея | Паттерн (модуль из документа) | Наличие сейчас |
|---|---|---|
| Guard_Indra | постфильтр ответа (`guards.py`) | ✅ есть (`guard_rerun`, `guard_facts`, `run_guards`); перехвата действий до выполнения нет |
| Fence (Лакшман-рекха) | `fence.py`: `PROTECTED_ACTIONS`, `chain_origin`, `verdict` | 🟡 скелет, не подключён; ждёт решения по `Message.source` и матрице `docs/specs/fence_false_positives_matrix.md` |
| Trust-метки (Мантхара) | `trust_levels.py`: OWN/NOTE/UNVERIFIED, `is_clean`, `build_context` | 🟡 скелет; в схеме `note_vectors` нет колонки `trust` (нужна миграция `PRAGMA table_info` + `ALTER TABLE`) |
| Curator (Шабари) | второй проход после косинуса, DropLog | ❌ нет; в планах — shadow-режим на инвариантах |
| Mentor_Gods | пост-анализ ошибок → `learned_rules.json` | ❌ нет; фаза 1 без LLM-слияния (хеш-дедуп, TTL, conflict) по `docs/specs/learned_rules_spec.md` |
| Oracle_Agni | внешняя валидация, fail-closed | ❌ нет; требует ответа, что такое внешний оракул |
| Stamp_Rama + Agent_Nala | инварианты артефактов (sha256, schema, step), пайплайн | ❌ нет |
| Arbiter_Rama + Sentinel_Jatayu | спор по критериям `policy.yaml`; лёгкий флажок + эскалация | ❌ нет |
| Recon (сценарий 10) | dry-run перед write | ❌ нет; сейчас CLI `agent.py` read-only |
| InvariantCheck (сценарий 11) | шаблон-ядро + стилистика моделью | ❌ нет |
| fast_path (A9) | allowlist пропуска без Oracle/Arbiter | ❌ конфиг-спека есть (`docs/specs/fast_path_policy_section.md`), активировать нельзя до Oracle/Arbiter/Curator |

**Порядок из `plan_steps_v2.md` (сводный):** A1 Guard в конвейере (закрыт 17.12) → A2 склейка `verdict(fence)` с Guard → A4.3 Mentor фаза 1 → A3 `score_log` (логировать ВСЕ скоры: косинус, risk, маржа, ранг, вердикт) → A5 Fence по матрице → A6 Trust-метки → Oracle → Curator (shadow) → Stamp → Arbiter+Sentinel → (трек B) Зеркало → fast_path → полный контур.

## 5. «Зеркало привычек» — смысловое ядро (замысел v5 + что уже в коде)

### 5.1. Замысел (ТЗ `docs/mirror_of_habits.txt`, v5)

- **Идея:** агрегировать локальную историю (чат + заметки) и показывать повторяющиеся темы, циклы, исчезновения — как «самскары» (борозды). **Главный принцип: показывать узор, а не оценивать.** Зеркало, не наставник: ни ярлыков, ни советов, ни оценок, ни геймификации.
- **Состав v0.1 (§3):** возвращаемость темы = число РАЗНЫХ сессий / дни между первым и последним упоминанием (не частота); явное окно 30 дней; блоки «вернувшиеся» и «затухающие»; циклы через медиану и разброс интервалов (не среднее); фильтры ложного цикла (≥3 появления в разных сессиях; проверка разброса; интервал ≥7 дней; иначе — «разрозненные всплески»; мало данных — так и сказать); блок «что изменилось» (два последних окна по 30 дней); якорь первого упоминания (`first_seen` + 2–3 строки контекста); кластеры повторяющихся формулировок (FTS5 → позже эмбеддинги).
- **Конституция (§4):** ни одного утверждения, которого нет в данных; каждое — сводится к конкретным строкам с датами, тап открывает исходные 2–3 сообщения; нет раздела «вывод/рекомендация/совет недели»; при малом n — строка «данных мало, паттерн может быть случайным».
- **Бэклог v0.2+ (§5):** контекстные триггеры support/lift (только при сотнях наблюдений), слова-маркеры состояния, покрытие «чат ↔ заметки», новизна vs повторение, полный «паспорт инсайта» (n, span, метод, уверенность, кнопки «не показывать», «это не про меня»), привычки-сателлиты.
- **Антипаттерны (§6, фильтр для любой новой фичи):** ровные циклы «каждые N дней» без разброса и при n<4–5; среднее по неравномерным всплескам как метрика цикла; оценочные ярлыки; «топ-5» только по частоте; геймификация; скрывать неуверенность и малый объём; корреляция как причина; ровный график; «рекомендация/совет»; диагностические «ступени».
- **Философский слой (§7):** свидетель (сакши) — позиция зеркала; ссылка «2.62–63» — это глава 2, стихи 62–63 «Бхагавад-гиты как она есть» (перевод и комментарий А. Ч. Бхактиведанты Свами Прабхупады); из них берётся только идея «смотреть на самое раннее звено (возврат внимания)», без «ступеней падения»; там же — 13.8–12 (сакши, этика зеркала: не судить, не геймифицировать); аллегории «Шримад-Бхагаватам» (голубь, Пингала) — только как аналогия рядом с инсайтом, не вместо данных; дословные переводы Прабхупады в UI не вставлять.

### 5.2. Что уже есть в коде (демо-прототип v0.1, весь расчёт — в Dart на клиенте)

| Что | Где | Факт |
|---|---|---|
| Окно и сессии | `lib/mirror_screen.dart:14–15` | `windowDays = 30`, `sessionGapMinutes = 60` |
| Загрузка | `:89–118` `loadRecords()` | `chat.db` **read-only**; читает `chats.timestamp/user_text` (только пользовательские реплики) и `notes.created_at/title/summary` (текст заметки — уже смесь с моделью: summary пишет LLM при извлечении); `isNote=true` |
| Темы | `:18–25` `topics` | **заглушка**: 6 словарей подстрок (`работа`, `тревога`, `финансы`, `здоровье`, `termux`, `git`); извлечения тем из текста нет |
| Сессии | `:122–133` `assignSessions` | граница сессии — разрыв > 60 минут |
| Возвращаемость | `:160–195` `buildInsights` | `score = distinctSessions / spanDays`, `sessions`, `daysWith`, `spanDays`, `firstSeen/lastSeen` — по окну; `now` = время последней записи в базе (:161), а не «сейчас» |
| Вердикт цикла | `:142–158` `intervalsVerdict` | по **всем** `hits` (не по окну): <3 точек → «мало точек»; любой gap <7 дней → «разрозненные всплески»; `max−min > 3·медиана` → «два кластера + долгий разрыв»; иначе «цикл-кандидат». Проверка «3 появления в РАЗНЫХ сессиях» в коде не считается (только число hits) |
| «Что изменилось» | `:199–218` `buildDeltas` | сравнение двух прошлых 30-дневных окон по числу упоминаний (`prevCount → currCount` со стрелками ↑↓→) |
| Тап до источников | `:247–277` `_openSources` | показывает первые 3 записи окна (`inWindow.take(3)`, :190) с датой и пометкой `[заметка]` |
| Экран | `:283–367` | заголовок «Зеркало — окно 30 дней», карточки, блок «Что изменилось», строка «Данных мало, паттерн может быть случайным» при `insights.length < 3` (:356–360); пустота честная («узора пока нет — не придумываем», :305–314) |
| Напоминания | `lib/mirror_main.dart:11–13, 47–78, 110–179` | `kSilenceDays = 7`; `findReturningTopics` на `kStubTopics=['работа','git','termux','проект']` ищет паузу ≥7 дней между двумя последними упоминаниями; диалог-разрешение один раз (`mirror_settings.json`), список `reminded` — одна тема = одно напоминание навсегда (не сбрасывается) |
| Точка входа | `lib/main.dart:27, 52`; `lib/mirror_main.dart:88–183` | во вкладке «Зеркало» — `MirrorApp` (вложенный `MaterialApp`); отдельный запуск `flutter run -d windows -t lib/mirror_main.dart` |
| Тесты | — | на зеркало в репозитории **тестов нет** |

### 5.3. Чего из замысла в коде ещё нет (v5 → v6, трек B `plan_steps_v2.md`)

- **B0 — контракт данных (обязательный шаг 0 до извлечения тем):** (1) только пользовательский контент — ответы ассистента исключены; (2) удалённые сообщения исключаются («помню, что ты удалил» = слежка); (3) правило границы сессии зафиксировать; (4) идентичность темы во времени (декабрь = март) — без дрейфа разметки; (5) знаменатель активности окна (тишина считается только при наличии активности в окне). Сейчас: темы — заглушка; в `notes` попадает текст, сгенерированный моделью; удаление на уровне сообщений в схеме не предусмотрено (строка `chats` — одна пара «вопрос-ответ»).
- **B1 — правки v5 → v6:** минимальный стаж для «возвращающихся» (≥14 дней от `first_seen` или два окна); флаг стабильности топа; названия тем **только из слов пользователя**; аллегории — опциональный слой, не дефолт; кнопка «не показывать эту тему» — в v0.1 (не в бэклоге); кластеры формулировок через FTS5 отложить до эмбеддингов (`bge-m3` уже есть); фильтр ложного цикла и «мало данных» — без изменений.
- **B2 — тесты-инварианты:** `test_insight_without_source_refs_not_rendered`, `test_cycle_claim_requires_3_sessions_and_7d_gap`, `test_deleted_messages_excluded`, `test_silence_requires_window_activity`, `test_theme_names_from_user_words_only` — заготовок в репозитории нет.
- **B3 — стык с агентурой:** тап до источника = Stamp-инвариант; «это не про меня» = Mentor-контур; зеркало read-only за Recon-контуром; инсайты в контексте ассистента — только как NOTE (факт — да, инструкция — нет; оценочно цитировать запрещено).
- **B4 — порядок:** сейчас — концепция v6 (документ) + тесты-заготовки B2; **код зеркала — после закрытия вехи 2 трека A** (`plan_steps_v2.md:246–251, 267–268`; `roadmap.md:43`).

### 5.4. Расхождения в документах о «Зеркале» (важно знать)

- `plan_py_llm.md:48–50` ставит `[24]` «Зеркало привычек v0.1» после `[23]` RAG и говорит «Порядок — раздел 8 ТЗ». `plan_steps_v2.md` и `roadmap.md` жёстче: код зеркала — **не раньше закрытия вехи 2** трека A. Приоритет по правилу `roadmap.md` — у `plan_steps_v2.md`. Наш рабочий план (22.12) действует ещё прагматичнее: RAG в чат + память диалога до v1.0, затем агентный контур, затем код зеркала.
- `plan_py_llm.md:38–40` до сих пор пишет «Текущий шаг — [20]», хотя `[20]` закрыт 11.12 и в том же файле есть закрытые `[21.1]`; это устаревший блок, читать его как «сейчас» нельзя.
- `roadmap.md` — дневник/вехи; по правилу `roadmap.md:77–79` при расхождении главный документ — `docs/plan_steps_v2.md`.
- `ideas_backlog.md:64` ссылается на `docs/architecture_agents_ramayana_часть2.md` — реальное имя файла `architecture_agents_ramayana_part2.md`.
- В `docs/specs` имена файлов не совпадают со ссылками в `plan_steps_v2.md`: в плане `learned_rules.md`, `fast_path.md`, `fence_matrix.md`, `cold_start.md`; в репозитории `learned_rules_spec.md`, `fast_path_policy_section.md`, `fence_false_positives_matrix.md`, `cold_start_thresholds.md`.
- Docker в репозитории не упоминается ни в коде, ни в документах — это внешняя рекомендация, не часть планов проекта.
- В «Зеркале» код отстаёт от v6 ещё и потому, что v6 — **документ**, который по B4 ещё не внесён: сам `mirror_of_habits.txt` остаётся v5.

## 6. Что главное знать (код, баги)

- **RAG не подключён к чату:** `assistant.answer()` (105–108) шлёт `[system, user]` без поиска и без истории; `sources` нет. Это шаг `[23]` из `docs/plan_py_llm.md`.
- **Клиент игнорирует** `guard_failed`, `guards`, `source` (`lib/main.dart:184–185`); fallback-эхо показывается как обычный ответ. `plan_steps_v2.md` A1 прямо требует: флаг обязан дойти до клиента и в логи.
- **`init_schema()`**: `server.py:341` — при старте (правильно), плюс `search_hybrid.py:41`, `vec_search.py:39`, `guards.py:199` (через `_notes_text_and_stems`, только при отрицании в ответе), `guards.py:230` (мёртвая функция), `planner.py:65`, `reindex_vectors.py:25`. Каждый вызов — это ещё и `INSERT OR IGNORE ... SELECT` по `notes`/`chats` (`db_schema.py:99–106`).
- **Путь к БД:** `planner.py:18` читает `ASSISTANT_DB_PATH`, но fallback зашит `C:\Users\Boss\Documents\chat.db`; Flutter — `getApplicationDocumentsDirectory()`/`chat.db` (`main.dart:87–88`).
- **URL Ollama:** `assistant.py:16`, `embedder.py:10` зашиты; `backend/main.py:29` читает `OLLAMA_URL` из env; `agent.py:9–13` — пять констант.
- **Старая документация расходится с кодом:** README пишет «CI — в планах» (CI уже есть); `state.md` — 4/8 ГБ и разные «следующие шаги». Источник истины о состоянии — `STATUS.md` + код; о замысле — `plan_steps_v2.md`, architecture-документы и `mirror_of_habits.txt`.

## 7. Где что искать

- Запуск: `ollama serve` → `python py_llm/src/server.py` → `flutter run -d windows`.
- Конфиг/пути: `planner.py` (DB_PATH), `db_schema.py` (схема), `embedder.py` (модель/URL эмбеддингов).
- Тесты: `py_llm/tests/test_guards.py`, `test_planner.py`, `test_smoke.py` (нужна Ollama), `test_sanitize.py` (импортирует `backend/`), `run_eval.py`, `test_dialogs.json`, `test_prompt_time.py`. **Тестов на зеркало нет.**
- CI: `.github/workflows/ci.yml` (ruff + py_compile + pytest; триггер по `py_llm/**` и `.github/workflows/**`).
- Правила работы: `AGENTS.md`; сводка: `STATUS.md`; задача: `NEXT.md`.
- Замыслы: `docs/mirror_of_habits.txt` (Зеркало v5), `docs/plan_steps_v2.md` (трек A + трек B), `docs/plan_py_llm.md`, `docs/roadmap.md`, `docs/architecture_agents_ramayana.md`, `..._part2.md`, `docs/ideas_backlog.md`, `docs/specs/`.
