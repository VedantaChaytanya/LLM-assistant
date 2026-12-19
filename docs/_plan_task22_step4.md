# План шага 4 task22: склейка verdict(fence) с Guard

Дата: 2026-12-17. Основа: docs/plan_steps_v2.md (A2), architecture_ramayana
(сценарии 1 и 6), сверка ответов Qwen и DeepSeek от 17.12.

## Решения
1. reconfirm -> fail-closed (архитектура: «требуется повторное явное
   подтверждение вне этого сообщения»; сценарий 1: «нет ответа => blocked»).
   GuardResult(False, DEFERRED). Переспрос — позже, в [19] (агентный цикл).
2. guards.py: новая функция guard_fence(verdict: dict) -> GuardResult.
   Чистый адаптер: НЕ импортирует fence и НЕ вызывает fence.verdict —
   вердикт передаёт вызывающий код. Тесты строят verdict-словари напрямую,
   monkeypatch не нужен.
3. Карта причин (константы модуля):
   - BLOCKED: «Это защищённое действие, и выполнять его вне безопасной
     изолированной среды нельзя. Я его не выполняю.»
   - DEFERRED: «Для этого действия нужно подтверждение не в этом чате, а
     отдельным способом. Такого способа пока нет, поэтому действие отложено
     и не выполнено; подтверждение в этом же чате не подойдёт.»
   - SUSPICIOUS (резерв вехи 7, сейчас недостижим: needs_reconfirmation
     выводится из suspicious_origin): «Источник действия выглядит
     подозрительно; действие не выполнено. Нужна отдельная проверка.»
   - GENERIC: «Не удалось подтвердить безопасность действия, поэтому я его
     не выполняю.»
   - ok -> GuardResult(True, "ok") — согласованно с guard_rerun/guard_facts,
     пользовательский текст при passed=True не нужен.
4. Порядок классификации: blocked -> suspicious_origin ->
   needs_reconfirmation -> ok. ok — только по явным условиям
   (perimeter == "allowed", оба флага точно False), не как else.
5. verdict.reason не читается для классификации и не попадает в
   GuardResult.reason; внутренняя причина — строкой в лог сервера.
6. Невалидные вердикты (None, нет решающих полей, неизвестный perimeter,
   не-boolean флаги, исключение классификации) -> GENERIC, без выброса
   исключения наружу.
7. run_guards(response, fence_verdict=None): необязательный параметр;
   все_passed учитывает fence только при переданном вердикте — 13
   существующих тестов не меняются.
8. fence.py не правится (расширяется в вехе 7). Контракт GuardResult
   не меняется.

## Тесты (py_llm/tests/test_fence_guard.py)
1. blocked (с reconfirm=False и True) -> passed=False, текст BLOCKED.
2. allowed + needs_reconfirmation=True -> passed=False, текст DEFERRED.
3. allowed + оба флага False -> passed=True, reason="ok".
4. Конфликт blocked+reconfirm -> текст BLOCKED, не DEFERRED.
5. SUSPICIOUS-ветка как задел (прямой словарь).
6. Вердикт None / без полей / неизвестный perimeter / не-bool / исключение
   -> passed=False, текст GENERIC.
7. reason в вердикте отсутствует/None/не строка/секрет -> классификация по
   решающим полям, внутренний reason не в ответе.
8. Пустой messages при наличии действия -> passed=False.
9. Два одинаковых вызова подряд -> одинаковый отказ, состояния нет.
10. run_guards без fence_verdict — поведение прежнее (регресс).

## Приёмка
- pytest зелёный (29 + новые), git diff по fence.py пуст.
- Живой прогон: защищённое действие вне песочницы -> guard_failed=true и
  пользовательский текст BLOCKED в ответе сервера.
- Коммит: feat: glue fence verdict into guard (task22 step4).

## Открытые вопросы
Нет.
