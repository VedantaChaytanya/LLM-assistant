// mirror_screen.dart — экран зеркала привычек (ТЗ v0.1, п.3)
// Конституция раздела 4: факты, не оценки; окно задано явно;
// тап по инсайту открывает исходные записи; раздела «рекомендации» нет.
//
// Подключение в main.dart:
//   databaseFactory = databaseFactoryFfi;  // для Windows-десктопа
//   runApp(const MaterialApp(home: MirrorScreen()));
//
// Зависимости (pubspec.yaml):
//   sqflite_common_ffi: ^2.3.0   (десктоп/Windows)
//   sqflite: ^2.3.0              (если соберёшь под Android — вместо ffi)

import 'package:flutter/material.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

// --- Конфиг (правь под себя) ---
const String dbPath = r'C:\Users\Boss\Documents\chat.db';
const int windowDays = 30;          // явное окно — ТЗ 3.1
const int sessionGapMinutes = 60;   // сессия по разрыву времени

// Честная заглушка тем — та же, что в питон-прототипе.
const Map<String, List<String>> topics = {
  'работа':   ['работа', 'дедлайн', 'проект', 'код', 'задач'],
  'тревога':  ['тревог', 'стресс', 'не выспался', 'перегружен'],
  'финансы':  ['деньги', 'бюджет', 'трат', 'кредит'],
  'здоровье': ['спорт', 'пробежк', 'болит', 'сон', 'врач'],
  'termux':   ['termux'],
  'git':      ['git', 'github', 'коммит', 'commit'],
};

// --- Модели данных ---

class Rec {
  final DateTime ts;
  final String text;
  final bool isNote; // из таблицы notes или из chats
  Rec(this.ts, this.text, {this.isNote = false});
}

class Insight {
  final String topic;
  final int sessions;
  final int daysWith;
  final int spanDays;
  final double score;
  final DateTime firstSeen;
  final DateTime lastSeen;
  final String verdict; // 'цикл-кандидат' | 'разрозненные всплески' | ...
  final String? note;
  final List<Rec> sources; // до 3 исходных записей для тапа
  Insight({
    required this.topic,
    required this.sessions,
    required this.daysWith,
    required this.spanDays,
    required this.score,
    required this.firstSeen,
    required this.lastSeen,
    required this.verdict,
    this.note,
    required this.sources,
  });
}

// --- Загрузка из базы (та же схема, что у прототипа) ---

Future<List<Rec>> loadRecords() async {
  final db = await openDatabase(dbPath, readOnly: true);
  final out = <Rec>[];
  final chats = await db.query('chats',
      columns: ['timestamp', 'user_text'], orderBy: 'timestamp ASC');
  for (final row in chats) {
    final ts = DateTime.tryParse(row['timestamp'] as String? ?? '');
    if (ts != null) out.add(Rec(ts, (row['user_text'] ?? '') as String));
  }
  // notes есть не во всех базах — проверяем через sqlite_master
  final hasNotes = await db.rawQuery(
      "SELECT 1 FROM sqlite_master WHERE type='table' AND name='notes'");
  if (hasNotes.isNotEmpty) {
    final notes = await db.query('notes',
        columns: ['created_at', 'title', 'summary'],
        orderBy: 'created_at ASC');
    for (final row in notes) {
      final ts = DateTime.tryParse(row['created_at'] as String? ?? '');
      if (ts == null) continue;
      final text =
          '${row['title'] ?? ''} ${row['summary'] ?? ''}'.toLowerCase();
      out.add(Rec(ts, text, isNote: true));
    }
  }
  await db.close();
  out.sort((a, b) => a.ts.compareTo(b.ts));
  return out;
}

// --- Логика зеркала (порт питон-прототипа) ---

List<int> assignSessions(List<Rec> recs) {
  final sessions = <int>[];
  var curId = 0;
  DateTime? prev;
  for (final r in recs) {
    if (prev == null ||
        r.ts.difference(prev).inMinutes > sessionGapMinutes) curId++;
    sessions.add(curId);
    prev = r.ts;
  }
  return sessions;
}

List<Rec> topicHits(List<Rec> recs, List<int> sessions, List<String> keys) {
  final hits = <Rec>[];
  for (var i = 0; i < recs.length; i++) {
    final text = recs[i].text.toLowerCase();
    for (final k in keys) {
      if (text.contains(k)) {
        hits.add(recs[i]);
        break;
      }
    }
  }
  return hits;
}

Insight? returnability(String topic, List<Rec> hits, DateTime now) {
  final cutoff = now.subtract(const Duration(days: windowDays));
  final inWindow =
      hits.where((h) => h.ts.isAfter(cutoff) || h.ts.isAtSameMomentAs(cutoff)).toList()
        ..sort((a, b) => a.ts.compareTo(b.ts));
  if (inWindow.isEmpty) return null;
  final span = inWindow.last.ts.difference(inWindow.first.ts).inDays;
  final spanDays = span < 1 ? 1 : span;
  final sessionsCount = inWindow.map((r) => r).length; // ниже уточняется по сессиям
  return Insight(
    topic: topic,
    sessions: sessionsCount, // заменяется в buildInsights
    daysWith: inWindow.map((r) => DateTime(r.ts.year, r.ts.month, r.ts.day)).toSet().length,
    spanDays: spanDays,
    score: 0, // заменяется в buildInsights
    firstSeen: inWindow.first.ts,
    lastSeen: inWindow.last.ts,
    verdict: '',
    sources: inWindow.take(3).toList(),
  );
}

String? intervalsVerdict(List<Rec> hits) {
  if (hits.length < 3) return null; // 2 точки — прямая, не цикл
  final ts = hits.map((h) => h.ts).toList()..sort();
  final gaps = <int>[];
  for (var i = 1; i < ts.length; i++) {
    gaps.add(ts[i].difference(ts[i - 1]).inDays);
  }
  if (gaps.any((g) => g < 7)) return 'разрозненные всплески';
  final sorted = gaps.toList()..sort();
  final med = (sorted.length.isOdd)
      ? sorted[sorted.length ~/ 2].toDouble()
      : (sorted[sorted.length ~/ 2 - 1] + sorted[sorted.length ~/ 2]) / 2;
  if (sorted.last - sorted.first > 3 * med) {
    return 'два кластера + долгий разрыв';
  }
  return 'цикл-кандидат';
}

List<Insight> buildInsights(List<Rec> recs, List<int> sessions) {
  final now = recs.isEmpty ? DateTime.now() : recs.last.ts;
  final out = <Insight>[];
  topics.forEach((name, keys) {
    final hits = <Rec>[];
    for (var i = 0; i < recs.length; i++) {
      final text = recs[i].text.toLowerCase();
      if (keys.any((k) => text.contains(k))) hits.add(recs[i]);
    }
    final cutoff = now.subtract(const Duration(days: windowDays));
    final inWindow = hits
        .where((h) => h.ts.isAfter(cutoff) || h.ts.isAtSameMomentAs(cutoff))
        .toList()
      ..sort((a, b) => a.ts.compareTo(b.ts));
    if (inWindow.isEmpty) return;
    final distinctSessions = <int>{};
    for (var i = 0; i < recs.length; i++) {
      if (inWindow.contains(recs[i])) distinctSessions.add(sessions[i]);
    }
    final span = inWindow.last.ts.difference(inWindow.first.ts).inDays;
    final spanDays = span < 1 ? 1 : span;
    out.add(Insight(
      topic: name,
      sessions: distinctSessions.length,
      daysWith: inWindow
          .map((r) => DateTime(r.ts.year, r.ts.month, r.ts.day))
          .toSet()
          .length,
      spanDays: spanDays,
      score: distinctSessions.length / spanDays,
      firstSeen: inWindow.first.ts,
      lastSeen: inWindow.last.ts,
      verdict: intervalsVerdict(hits) ?? 'мало точек',
      sources: inWindow.take(3).toList(),
    ));
  });
  out.sort((a, b) => b.score.compareTo(a.score));
  return out;
}

// --- Экран ---

class MirrorScreen extends StatefulWidget {
  const MirrorScreen({super.key});
  @override
  State<MirrorScreen> createState() => _MirrorScreenState();
}

class _MirrorScreenState extends State<MirrorScreen> {
  late Future<List<Insight>> _future;
  int _total = 0;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<List<Insight>> _load() async {
    final recs = await loadRecords();
    final sessions = assignSessions(recs);
    setState(() => _total = recs.length);
    return buildInsights(recs, sessions);
  }

  void _openSources(Insight ins) {
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        title: Text('«${ins.topic}» — исходные записи'),
        content: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final r in ins.sources)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(
                    '${r.ts.day.toString().padLeft(2, '0')}.'
                    '${r.ts.month.toString().padLeft(2, '0')}.${r.ts.year}  '
                    '${r.isNote ? '[заметка] ' : ''}${r.text}',
                    style: const TextStyle(fontSize: 13),
                  ),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Закрыть'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Зеркало — окно $windowDays дней')),
      body: FutureBuilder<List<Insight>>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(child: Text('Ошибка базы: ${snap.error}'));
          }
          final insights = snap.data ?? const <Insight>[];
          if (insights.isEmpty) {
            // Паспорт честности: пустое окно — это честная пустота
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Text(
                  'В этом окне возвращающихся тем нет.\n'
                  'Это факт, а не оценка — узор появится вместе с записями.',
                  textAlign: TextAlign.center,
                ),
              ),
            );
          }
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(
                  'Записей: $_total. '
                  'Факты о повторах — без оценок и без рекомендаций.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              if (insights.length < 3)
                const Padding(
                  padding: EdgeInsets.only(bottom: 8),
                  child: Text(
                    'Данных мало, паттерн может быть случайным '
                    '(паспорт честности, ТЗ 4)',
                    style: TextStyle(fontStyle: FontStyle.italic),
                  ),
                ),
              for (final ins in insights)
                Card(
                  child: ListTile(
                    title: Text('«${ins.topic}»'),
                    subtitle: Text(
                      '${ins.sessions} сессий из ${ins.daysWith} дней · '
                      'возвращаемость ${ins.score.toStringAsFixed(2)} · '
                      'последний раз ${(DateTime.now().difference(ins.lastSeen).inDays)} дн назад\n'
                      '${ins.verdict}',
                    ),
                    isThreeLine: true,
                    onTap: () => _openSources(ins), // тап → исходные записи
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}
