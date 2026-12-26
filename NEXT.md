# NEXT — одна задача сейчас

**Задача (GigaCode): Flutter-клиент — показывать `guard_failed` и `fallback` явно, а не как обычный ответ.** Закрыты `reindex_vectors` (`8c2766c`), `init_schema` (`f35ed10`), env-настройки (`cb05dfc`), `try/except` в `/api/chat` (`4bbfc9c`), фикс импорта теста (`1a47f6f`). Это следующая задача шага 1.

## Как работать
1. Сначала **Ask / read-only**: покажи план (`файл:строка`, что меняется) и тесты — на согласование человеку.
2. После явного «ок» — **Agent**: правки только в перечисленных файлах. Один коммит.
3. Формат такой же, как в прошлых задачах: `файл:строка` + цитата до/после, чем проверено.

## Что даёт сервер сейчас (проверено по коду на `1a47f6f`)
`assistant.py:136–138` возвращает:
```python
return {"response": text, "ttft": ttft, "source": source,
        "guards": guards_result,
        "guard_failed": not guards_result["all_passed"]}
```
- `source` — `"ollama"` или `"fallback"` (`assistant.py:120`); fallback-текст — `f"Привет! Ты спросил: {question}"` (`assistant.py:119`).
- `guards` — из `run_guards()` (`guards.py:317–344`): `{"rerun": {"passed": bool, "reason": str}, "facts": {"passed": bool, "reason": str}, "all_passed": bool, "reason": str}`.
- `guard_failed` — `true`, если `guards["all_passed"] == False`; для fallback принудительно `rerun.passed=False, reason="no_answer_after_retry"` (`assistant.py:132–134`).

## Что делает клиент сейчас (проверено)
`lib/main.dart:182–186`:
```dart
if (res.statusCode == 200) {
  final data = jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  assistantText = data['response'] as String;
  status = assistantText.startsWith('Ошибка') ? 'error' : 'ok';
  developer.log('Backend OK, latency=${latencyMs}ms', name: 'ChatScreen');
}
```
- Читается только `data['response']`; `guard_failed`, `guards`, `source` **не читаются вообще** (проверено поиском по `lib/*.dart` — этих слов нет).
- Соответственно fallback-эхо «Привет! Ты спросил: …» показывается как обычный ответ; ответ с `guard_failed=true` — тоже.
- Сохранение в БД: `lib/main.dart:214–227` пишет `assistant_text`, `latency_ms`, `status` в таблицу `chats`; `status` — `'ok'` / `'error'` / `'pending'`; `_loadHistory` (`:104–134`) показывает последние 50 строк (поля `user`, `assistant`, `timestamp`, `latency_ms`, `status`). Колонка `error_msg` в схеме есть (`main.dart:90–94`), но не используется.
- Отображение: пузырь `:258–282`, снизу строка `'${m['latency_ms']} ms · ${m['status']}'`.
- `server.py` уже отдаёт ошибку `{"error": ...}, 500` при сбое (задача закрыта), но клиент на не-200 сейчас показывает только «Ошибка сервера: ${res.statusCode}` (`:188`) — текст `error` из JSON не берёт. Это тоже стоит поправить в рамках задачи.

## Что нужно сделать
1. **Читать поля ответа** в `lib/main.dart`: `source`, `guard_failed`, `guards` (наличие проверять безопасно: `data['guard_failed'] == true`, `data['source'] == 'fallback'`).
2. **Ввести понятное отображение** для двух случаев (выбери один формат и обоснуй):
   - `source == 'fallback'` → в пузыре явно видно, что это **заглушка / ответ-эхо**, а не ответ модели (например, отдельная метка/подпись «⚠ fallback — модель не ответила»; можно отдельным цветом/иконкой);
   - `guard_failed == true` (и это не fallback) → видимая предупреждающая метка, что guard не прошёл; по возможности — `guards.reason` (короткая причина) из ответа.
   - Успешный обычный ответ (`guard_failed == false`, `source == 'ollama'`) — **выглядит как раньше**, ничего лишнего.
3. **Статус для БД/истории.** Сейчас `status` ∈ `'ok'/'error'/'pending'`. Предложи, как хранить признак (например, новые значения `'guard_failed'` / `'fallback'` в `status`, или писать в `error_msg`), так чтобы:
   - после перезапуска приложения `_loadHistory` показывал те же метки (сейчас в `_messages` переносятся только `status`, `assistant`, `latency_ms` — `source`/`guard_failed` из БД не восстанавливаются);
   - старые записи (`'ok'`, `'error'`, `'interrupted'`, `'pending'`) читались как раньше;
   - миграция схемы не нужна (новые колонки не добавляем; используем существующие `status` и/или `error_msg`).
4. **Текст ошибки из JSON на не-200.** Если в ответе есть `error`, показать его (кратко) вместо голого «Ошибка сервера: 500». Формат ответа сервера: `{"error": "..."}, 500`.
5. **Логика — отдельно от виджета.** Чтобы её можно было тестировать без Flutter-виджетов, вынеси разбор ответа в чистую функцию/класс (например, в новом файле `lib/chat_reply.dart`: функция принимает `Map<String, dynamic>` и возвращает структуру с полями `text`, `status`, `warning` и т.п.). Это рекомендация, не обязателен новый файл — но тест должен быть выполним без HTTP.
6. **Тесты** (Flutter, `flutter test`):
   - `flutter analyze` — без новых ошибок (сравни до/после; сторонние warning'и не твои).
   - Новый `test/chat_reply_test.dart` (или по твоему выбору): разбор ответа — обычный ответ → без предупреждения; `guard_failed=true` → предупреждение; `source='fallback'` → метка fallback; `error` на не-200 → текст ошибки. Плюс, если делаешь виджет-тест — отрисовка метки в пузыре.
   - Существующий `test/widget_test.dart` («Приложение запускается без падений») не ломать.

## Границы
- Менять только `lib/main.dart` (+ при необходимости новый `lib/chat_reply.dart`), добавлять новые тесты в `test/`. Другие экраны (`lib/notes_screen.dart`, `lib/mirror_*.dart`) не трогать.
- **Не менять сервер и Python-код** (`py_llm/**`) — контракт ответа уже есть; `backend/**` не трогать.
- **Не менять схему БД** (`chats`): новые колонки не добавлять, `version` не поднимать (только использовать существующие `status`/`error_msg`).
- Не трогать `docs/specs/`, «Рамаяну», «Зеркало», eval-набор.
- Не менять зависимость `material_ui` и прочие пакеты; новых зависимостей не добавлять.
- Один коммит: `feat(client): surface guard_failed and fallback in chat`.

## Проверка (важно — запускай из нужной папки)
- Из корня репозитория: `flutter analyze` (или `flutter analyze lib test`); `flutter test`.
- Если Flutter в PATH не находится — используй полный путь `C:\Users\Boss\Flutter\flutter\bin\flutter.bat` или сообщи, что запустить не смог.
- `python -m pytest py_llm/tests -q` — должен остаться зелёным (68 passed; ты Python-код не трогаешь).
- В отчёте: `файл:строка` до/после, какие значения `status` выбрал и почему, вывод `flutter analyze`/`flutter test` (до и после, если возможно), SHA коммита.

## После этой задачи
Шаг 1 (стабилизация) закрыт. Дальше главная цель — **`[23]` RAG в `/api/chat`** (поиск по заметкам → промпт с заметками → `sources` в ответе, порог релевантности) и **память диалога** (последние N сообщений в контекст). Это будет отдельная задача; переписать `NEXT.md` под неё.
