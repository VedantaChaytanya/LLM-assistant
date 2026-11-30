# Дневник разработки

## 2026-11-29 (воскресенье)

### Вертикальный срез закрыт
Полный круг работает: Flutter-чат на Windows → HTTP /api/chat → Ollama (qwen2.5:0.5b) → ответ с латентностью в пузыре → SQLite-история, переживающая перезапуск.

### Что сделано
- Установлен Visual Studio Community 2026 с workload «Desktop development with C++»
  (Flutter требовал MSVC, CMake для Windows и Windows 10 SDK 10.0.26100.0).
- flutter doctor: No issues found. Первая сборка windows 174 с, после кэширования 49 с.
- База: sqflite на Windows требует sqflite_common_ffi + sqlite3_flutter_libs.
  Инициализация в main(): sqfliteFfiInit(); databaseFactory = databaseFactoryFfi;
  Лишний импорт sqflite удалён (подсказка analyzer unnecessary_import).
- История чата персистентна: chat.db, переживает q → flutter run.
- Живой ответ модели подтверждён: «напомни мне завтра проверить письмо» → ответ за 20 981 ms · ok.

### Классификатор заметок (из прошлых сессий)
- Правило границы в EXTRACT_SYSTEM, честный ре-тест: 13–14 из 15
  (id=10 плавает, id=15 — документированный кейс).
- В промпт добавлена правка про благодарности — КОНТРОЛЬНЫЙ EVAL ЕЩЁ НЕ ПРОГОНЕН.

### Дневник-хвосты (незакрытое)
1. ~~рогнать eval после правки про благодарности~~ — 13/15, те же id=10 и id=15, правка безопасна.
2. Индикатор ожидания в чате: латентность 5–25 с без спиннера пользователь не простит.
3. Зеркало привычек — следующий этап плана.

### Запуск (шпаргалка)
- Терминал №1: ollama serve (проверка: Invoke-RestMethod http://127.0.0.1:11434/api/tags)
- Терминал №2: python py_llm\src\server.py  (пульс: [server] POST /api/chat)
- Терминал №3: flutter run -d windows (r — hot reload, R — рестарт, q — выход)
