import 'dart:convert';
import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:sqlite3/sqlite3.dart';

import 'mirror_screen.dart';

// ---------- шаг 5: напоминания ----------
const int kSilenceDays = 7; // порог тишины в днях
const List<String> kStubTopics = ['работа', 'git', 'termux', 'проект'];

String? _appDocsPath; // заполняется в main()
File get _settingsFile {
  if (_appDocsPath == null) throw StateError('not initialized');
  return File(path.join(_appDocsPath!, 'mirror_settings.json'));
}
String get _dbPath {
  if (_appDocsPath == null) throw StateError('not initialized');
  return path.join(_appDocsPath!, 'chat.db');
}

class ReturningTopic {
  ReturningTopic(this.topic, this.gapDate, this.sampleText);
  final String topic;
  final DateTime gapDate; // последняя запись до молчания
  final String sampleText;
}

Map<String, dynamic> _readSettings() {
  if (!_settingsFile.existsSync()) return {};
  try {
    return jsonDecode(_settingsFile.readAsStringSync()) as Map<String, dynamic>;
  } catch (_) {
    return {};
  }
}

void _writeSettings(Map<String, dynamic> map) {
  _settingsFile.writeAsStringSync(jsonEncode(map));
}

/// Темы, которые молчали >= silenceDays и вернулись новой записью.
/// Возвращает дату и текст записи «до молчания» — она и есть зацепка.
List<ReturningTopic> findReturningTopics(int silenceDays) {
  final db = sqlite3.open(_dbPath);
  final rows =
      db.select('SELECT timestamp, user_text FROM chats ORDER BY timestamp');
  db.dispose();

  final byTopic = <String, List<Map<String, Object?>>>{};
  for (final row in rows) {
    final text = (row['user_text'] as String? ?? '').toLowerCase();
    for (final topic in kStubTopics) {
      if (text.contains(topic)) {
        (byTopic[topic] ??= []).add(row);
      }
    }
  }

  final result = <ReturningTopic>[];
  byTopic.forEach((topic, mentions) {
    if (mentions.length < 2) return;
    final last = mentions.last;
    final prev = mentions[mentions.length - 2];
    final gap = DateTime.parse(last['timestamp'] as String)
        .difference(DateTime.parse(prev['timestamp'] as String))
        .inDays;
    if (gap >= silenceDays) {
      result.add(ReturningTopic(topic,
          DateTime.parse(prev['timestamp'] as String),
          prev['user_text'] as String? ?? ''));
    }
  });
  return result;
}

/// Вызвать из main.dart перед runApp() — единственная точка инициализации.
Future<void> initMirrorPaths() async {
  _appDocsPath = (await getApplicationDocumentsDirectory()).path;
}

// ---------- запуск ----------
// Инициализация sqflite и путей — в main.dart (единственная точка).

class MirrorApp extends StatelessWidget {
  const MirrorApp({super.key});
  @override
  Widget build(BuildContext context) => const MaterialApp(home: MirrorGate());
}

class MirrorGate extends StatefulWidget {
  const MirrorGate({super.key});
  @override
  State<MirrorGate> createState() => _MirrorGateState();
}

class _MirrorGateState extends State<MirrorGate> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _onStart());
  }

  String _fmt(DateTime d) =>
      '${d.day.toString().padLeft(2, '0')}.${d.month.toString().padLeft(2, '0')}.${d.year}';

  Future<void> _onStart() async {
    final settings = _readSettings();

    // 1. Разрешение спрашиваем один раз, ответ храним навсегда
    if (!settings.containsKey('reminders')) {
      if (!mounted) return;
      final answer = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Разрешить напоминания?'),
          content: Text(
              'Зеркало может показать окно-напоминание, когда тема, молчавшая '
              '$kSilenceDays дней и больше, вернётся в разговоре.\n\n'
              'Без спама: одна тема — одно напоминание, окно появляется, '
              'только пока зеркало открыто.'),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('Нет')),
            FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: const Text('Да')),
          ],
        ),
      );
      settings['reminders'] = answer == true;
      _writeSettings(settings);
    }

    // 2. Без разрешения — тишина
    if (settings['reminders'] != true) return;

    // 3. Вернувшиеся темы, о которых ещё не напоминали
    final reminded = (settings['reminded'] as List?)?.cast<String>() ?? [];
    final fresh = findReturningTopics(kSilenceDays)
        .where((t) => !reminded.contains(t.topic))
        .toList();
    if (fresh.isEmpty) return;

    if (!mounted) return;
    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(fresh.length == 1
            ? 'Вернулась тема «${fresh.first.topic}»'
            : 'Вернувшиеся темы'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final t in fresh) ...[
              Text('«${t.topic}»: до этого ${_fmt(t.gapDate)}:'),
              const SizedBox(height: 4),
              Text(t.sampleText, style: const TextStyle(fontStyle: FontStyle.italic)),
              const SizedBox(height: 8),
            ],
          ],
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Закрыть')),
        ],
      ),
    );

    // 4. Помечаем: по каждой теме — не больше одного напоминания
    reminded.addAll(fresh.map((t) => t.topic));
    settings['reminded'] = reminded;
    _writeSettings(settings);
  }

  @override
  Widget build(BuildContext context) => const MirrorScreen();
}
