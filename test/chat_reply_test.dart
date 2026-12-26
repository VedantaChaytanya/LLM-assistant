import 'package:flutter_test/flutter_test.dart';
import 'package:llm_chat/chat_reply.dart';

void main() {
  group('parseChatReply', () {
    test('обычный ответ → status ok', () {
      const data = {'response': 'Привет, чем помочь?'};
      final reply = parseChatReply(data);
      expect(reply.status, 'ok');
      expect(reply.text, 'Привет, чем помочь?');
      expect(reply.isFallback, false);
      expect(reply.error, null);
      expect(reply.guardReason, null);
    });

    test('guard_failed=true → status guard_failed', () {
      const data = {
        'response': 'Я не могу ответить',
        'guard_failed': true,
        'guards': {
          'all_passed': false,
          'reason': 'нет перепроверки',
          'rerun': {'passed': false, 'reason': 'нет перепроверки'},
          'facts': {'passed': true, 'reason': 'ok'},
        },
      };
      final reply = parseChatReply(data);
      expect(reply.status, 'guard_failed');
      expect(reply.text, 'Я не могу ответить');
      expect(reply.guardReason, 'нет перепроверки');
      expect(reply.error, 'нет перепроверки');
      expect(reply.isFallback, false);
    });

    test('source=fallback → status fallback (приоритет выше guard_failed)', () {
      const data = {
        'response': 'Привет! Ты спросил: тест',
        'source': 'fallback',
        'guard_failed': true,
        'guards': {
          'all_passed': false,
          'rerun': {'passed': false, 'reason': 'no_answer_after_retry'},
        },
      };
      final reply = parseChatReply(data);
      expect(reply.status, 'fallback');
      expect(reply.text, 'Привет! Ты спросил: тест');
      expect(reply.isFallback, true);
    });

    test('source=ollama + guard_failed=false → ok', () {
      const data = {
        'response': 'Нормальный ответ',
        'source': 'ollama',
        'guard_failed': false,
      };
      final reply = parseChatReply(data);
      expect(reply.status, 'ok');
    });

    test('response.startsWith("Ошибка") → error', () {
      const data = {'response': 'Ошибка модели'};
      final reply = parseChatReply(data);
      expect(reply.status, 'error');
      expect(reply.text, 'Ошибка модели');
    });

    test('пустой ответ → ok', () {
      const data = {'response': ''};
      final reply = parseChatReply(data);
      expect(reply.status, 'ok');
    });

    test('нет поля response → ok, пустой текст', () {
      const data = <String, dynamic>{};
      final reply = parseChatReply(data);
      expect(reply.status, 'ok');
      expect(reply.text, '');
    });
  });

  group('parseChatError', () {
    test('JSON с полем error → текст из error', () {
      final reply = parseChatError(500, '{"error": "boom"}');
      expect(reply.status, 'error');
      expect(reply.text, 'boom');
      expect(reply.error, 'boom');
    });

    test('JSON без error → "Ошибка сервера: N"', () {
      final reply = parseChatError(500, '{"other": "data"}');
      expect(reply.status, 'error');
      expect(reply.text, 'Ошибка сервера: 500');
      expect(reply.error, null);
    });

    test('не-JSON тело → "Ошибка сервера: N"', () {
      final reply = parseChatError(502, 'Bad Gateway');
      expect(reply.status, 'error');
      expect(reply.text, 'Ошибка сервера: 502');
    });

    test('пустое тело → "Ошибка сервера: N"', () {
      final reply = parseChatError(503, '');
      expect(reply.status, 'error');
      expect(reply.text, 'Ошибка сервера: 503');
    });
  });
}
