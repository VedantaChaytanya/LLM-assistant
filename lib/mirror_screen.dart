// mirror_screen.dart — экран зеркала привычек (ТЗ v0.1, п.3 + п.4)
// Конституция раздела 4: факты, не оценки; окно задано явно;
// тап по инсайту открывает исходные записи; раздела «рекомендации» нет.
//
// Запуск: flutter run -d windows -t lib\mirror_main.dart
// Зависимость: sqflite_common_ffi (уже добавлена через flutter pub add)

import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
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
  final String verdict; // 'цикл-кандидат' | 'разрозненные всплески' | 'мало точек'
  final List<Rec> sources; // исходные записи для тапа
  Insight({
    required this.topic,
    required this.sessions,
    required this.daysWith,
    required this.spanDays,
    required this.score,
    required this.firstSeen,
    required this.lastSeen,
    required this.verdict,
    required this.sources,
  });
}

// Строка блока «Что изменилось» (п.4): сравнение текущего окна с предыдущим.
class Delta {
  final String topic;
  final int prevCount; // упоминаний в предыдущем окне
  final int currCount; // упоминаний в текущем окне
  Delta(this.topic, this.prevCount, this.currCount);

  String get text {
    if (prevCount == 0 && currCount > 0) {
      return '«$topic»: появилась в этом окне ↑';
    }
    if (prevCount > 0 && currCount == 0) {
      return '«$topic»: исчезла из окна ↓';
    }
    final diff = currCount - prevCount;
    final arrow = diff > 0 ? '↑' : (diff < 0 ? '↓' : '→');
    return '«$topic»: было $prevCount → стало $currCount $arrow';
  }
}

// Всё, что нужно экрану одним пакетом.
class ScreenData {
  final int total;
  final List<Insight> insights;
  final List<Delta> deltas;
  ScreenData({required this.total, required this.insights, required this.deltas});
}

// --- Загрузка из базы (схема после разведки inspect_db.py) ---

Future<List<Rec>> loadRecords() async {
  final dir = await getApplicationDocumentsDirectory();
  final db = await openDatabase(
      path.join(dir.path, 'chat.db'), readOnly: true);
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

List<Rec> topicHits(List<Rec> recs, List<String> keys) {
  return recs.where((r) {
    final text = r.text.toLowerCase();
    return keys.any((k) => text.contains(k));
  }).toList();
}

String intervalsVerdict(List<Rec> hits) {
  if (hits.length < 3) return 'мало точек'; // 2 точки — прямая, не цикл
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
    final hits = topicHits(recs, keys);
    final cutoff = now.subtract(const Duration(days: windowDays));
    final inWindow = hits
        .where((h) => h.ts.isAfter(cutoff) || h.ts.isAtSameMomentAs(cutoff))
        .toList()
      ..sort((a, b) => a.ts.compareTo(b.ts));
    if (inWindow.isEmpty) return;
    // уникальные сессии среди записей окна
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
      verdict: intervalsVerdict(hits),
      sources: inWindow.take(3).toList(),
    ));
  });
  out.sort((a, b) => b.score.compareTo(a.score));
  return out;
}

// --- П.4: «Что изменилось» — текущее окно против предыдущего ---

List<Delta> buildDeltas(List<Rec> recs) {
  final now = recs.isEmpty ? DateTime.now() : recs.last.ts;
  final currStart = now.subtract(const Duration(days: windowDays));
  final prevStart = now.subtract(const Duration(days: windowDays * 2));
  final out = <Delta>[];
  topics.forEach((name, keys) {
    final hits = topicHits(recs, keys);
    bool inPrev(Rec h) =>
        (h.ts.isBefore(currStart) || h.ts.isAtSameMomentAs(currStart)) &&
        (h.ts.isAfter(prevStart) || h.ts.isAtSameMomentAs(prevStart));
    bool inCurr(Rec h) =>
        h.ts.isAfter(currStart) || h.ts.isAtSameMomentAs(currStart);
    final prevCount = hits.where(inPrev).length;
    final currCount = hits.where(inCurr).length;
    // показываем только темы, живущие хотя бы в одном из окон
    if (prevCount == 0 && currCount == 0) return;
    out.add(Delta(name, prevCount, currCount));
  });
  return out;
}

// --- Экран ---

class MirrorScreen extends StatefulWidget {
  const MirrorScreen({super.key});
  @override
  State<MirrorScreen> createState() => _MirrorScreenState();
}

class _MirrorScreenState extends State<MirrorScreen> {
  late Future<ScreenData> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<ScreenData> _load() async {
    final recs = await loadRecords();
    final sessions = assignSessions(recs);
    return ScreenData(
      total: recs.length,
      insights: buildInsights(recs, sessions),
      deltas: buildDeltas(recs),
    );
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

  String _fmtDate(DateTime d) =>
      '${d.day.toString().padLeft(2, '0')}.${d.month.toString().padLeft(2, '0')}.${d.year}';

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Зеркало — окно $windowDays дней')),
      body: FutureBuilder<ScreenData>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(child: Text('Ошибка базы: ${snap.error}'));
          }
          final data = snap.data!;

          // Всё рисуем всегда: инсайты (или честная пустота),
          // блок «Что изменилось» и строка честности — экран живой целиком.
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text('Записей в базе за всё время: ${data.total}',
                  style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 16),
              if (data.insights.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 24),
                  child: Text(
                    'В окне $windowDays дней тем из заглушки не найдено.\n'
                    'Это честная пустота: узора пока нет — не придумываем.\n'
                    'Попользуйся ассистентом — здесь появятся факты.',
                    style: TextStyle(fontSize: 14, height: 1.4),
                  ),
                )
              else
                for (final ins in data.insights)
                  Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: InkWell(
                      onTap: () => _openSources(ins),
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('«${ins.topic}»',
                                style: Theme.of(context).textTheme.titleMedium),
                            const SizedBox(height: 4),
                            Text(
                              '${ins.sessions} сессий из ${ins.daysWith} дней, '
                              'возвращаемость ${ins.score.toStringAsFixed(2)}',
                            ),
                            Text(
                              'Последний раз: ${_fmtDate(ins.lastSeen)} · '
                              'вероятностный вердикт: ${ins.verdict}',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
              const SizedBox(height: 8),
              Text('Что изменилось',
                  style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 4),
              if (data.deltas.isEmpty)
                const Text('Пока нечего сравнивать: тема должна встретиться хотя бы в одном из двух окон.')
              else
                for (final d in data.deltas)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text(d.text),
                  ),
              const SizedBox(height: 24),
              if (data.insights.length < 3)
                const Text(
                  'Данных мало, паттерн может быть случайным (паспорт честности, ТЗ 4)',
                  style: TextStyle(fontSize: 12, color: Colors.grey),
                ),
            ],
          );
        },
      ),
    );
  }
}
