# невник разработки

## 2026-11-29 (воскресенье)

### ертикальный срез закрыт
олный круг работает: Flutter-чат на Windows → HTTP /api/chat → Ollama (qwen2.5:0.5b) → ответ с латентностью в пузыре → SQLite-история, переживающая перезапуск.

### то сделано
- становлен Visual Studio Community 2026 с workload «Desktop development with C++»
  (Flutter требовал MSVC, CMake для Windows и Windows 10 SDK 10.0.26100.0).
- flutter doctor: No issues found. ервая сборка windows 174 с, после кэширования 49 с.
- аза: sqflite на Windows требует sqflite_common_ffi + sqlite3_flutter_libs.
  нициализация в main(): sqfliteFfiInit(); databaseFactory = databaseFactoryFfi;
  ишний импорт sqflite удалён (подсказка analyzer unnecessary_import).
- стория чата персистентна: chat.db, переживает q → flutter run.
- ивой ответ модели подтверждён: «напомни мне завтра проверить письмо» → ответ за 20 981 ms · ok.

### лассификатор заметок (из прошлых сессий)
- равило границы в EXTRACT_SYSTEM, честный ре-тест: 13–14 из 15
  (id=10 плавает, id=15 — документированный кейс).
-  промпт добавлена правка про благодарности — ТЬЫ EVAL Щ  .

### невник-хвосты (незакрытое)
1. рогнать eval после правки про благодарности (python py_llm\tests\run_eval.py).
2. ндикатор ожидания в чате: латентность 5–25 с без спиннера пользователь не простит.
3. еркало привычек — следующий этап плана.

### апуск (шпаргалка)
- Терминал 1: ollama serve (проверка: Invoke-RestMethod http://127.0.0.1:11434/api/tags)
- Терминал 2: python py_llm\src\server.py  (пульс: [server] POST /api/chat)
- Терминал 3: flutter run -d windows (r — hot reload, R — рестарт, q — выход)
