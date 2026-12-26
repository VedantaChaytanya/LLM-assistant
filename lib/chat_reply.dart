import 'dart:convert';

/// Результат разбора ответа сервера /api/chat.

class ChatReply {
  /// Текст ответа (response, fallback-эхо или текст ошибки из JSON).
  final String text;

  /// Статус, который пишется в chats.status.
  final String status; // 'ok' | 'error' | 'guard_failed' | 'fallback'

  /// Текст ошибки из JSON (для не-200 или guard_failed).
  final String? error;

  /// Причина провала guard из guards.reason.
  final String? guardReason;

  /// true, если ответ — fallback-заглушка.
  final bool isFallback;

  const ChatReply({
    required this.text,
    required this.status,
    this.error,
    this.guardReason,
    this.isFallback = false,
  });
}

/// Разобрать тело успешного ответа (HTTP 200) из /api/chat.
///
/// Поля ответа server (assistant.py:136–138):
///   {"response": str, "ttft": float, "source": "ollama"|"fallback",
///    "guards": {...}, "guard_failed": bool}
ChatReply parseChatReply(Map<String, dynamic> data) {
  final text = (data['response'] as String?) ?? '';

  // Старая эвристика: если текст начинается с «Ошибка» — это error.
  if (text.startsWith('Ошибка')) {
    return ChatReply(text: text, status: 'error');
  }

  final source = data['source'] as String?;
  final isFallback = source == 'fallback';
  final guardFailed = data['guard_failed'] == true;

  // Fallback приоритетнее guard_failed.
  if (isFallback) {
    return ChatReply(
      text: text,
      status: 'fallback',
      isFallback: true,
    );
  }

  if (guardFailed) {
    final guards = data['guards'] as Map<String, dynamic>?;
    final reason = guards?['reason'] as String?;
    return ChatReply(
      text: text,
      status: 'guard_failed',
      guardReason: reason,
      error: reason,
    );
  }

  return ChatReply(text: text, status: 'ok');
}

/// Разобрать ответ при HTTP != 200.
///
/// Пытается извлечь поле [error] из JSON; если не получается —
/// возвращает текст вида «Ошибка сервера: N».
ChatReply parseChatError(int statusCode, String body) {
  try {
    final data = jsonDecode(body) as Map<String, dynamic>?;
    if (data != null) {
      final err = data['error']?.toString();
      if (err != null && err.isNotEmpty) {
        return ChatReply(text: err, status: 'error', error: err);
      }
    }
  } catch (_) {
    // Не JSON — ниже.
  }
  return ChatReply(
    text: 'Ошибка сервера: $statusCode',
    status: 'error',
  );
}
