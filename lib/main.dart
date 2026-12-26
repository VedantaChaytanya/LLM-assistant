import 'dart:async';
import 'dart:convert';
import 'dart:developer' as developer;
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart';
import 'package:path_provider/path_provider.dart';
import 'notes_screen.dart';
import 'mirror_main.dart';
import 'chat_reply.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

/// URL бэкенда. Переопределяется при сборке:
///   flutter run --dart-define=BACKEND_URL=http://192.168.1.42:8123
/// По умолчанию — локальный сервер ассистента (Windows-десктоп).
const String kBackendUrl = String.fromEnvironment(
  'BACKEND_URL',
  defaultValue: 'http://127.0.0.1:8123',
);

/// Таймаут одного запроса к /api/chat.
const Duration kChatTimeout = Duration(seconds: 120);

Future<void> main() async {
  sqfliteFfiInit();
  databaseFactory = databaseFactoryFfi;
  await initMirrorPaths();
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      home: DefaultTabController(
        length: 3,
        child: Scaffold(
          appBar: AppBar(
            title: const Text('Мой LLM-ассистент'),
            bottom: const TabBar(tabs: [
              Tab(text: 'Чат'),
              Tab(text: 'Заметки'),
              Tab(text: 'Зеркало'),
            ]),
          ),
          body: const TabBarView(children: [
            ChatScreen(backendUrl: kBackendUrl),
            NotesScreen(backendUrl: kBackendUrl),
            const MirrorApp(),
          ]),
        ),
      ),
    );
  }
}

class ChatScreen extends StatefulWidget {
  final String backendUrl;
  const ChatScreen({super.key, required this.backendUrl});

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final TextEditingController _controller = TextEditingController();
  final List<Map<String, dynamic>> _messages = [];
  Database? _db;

  @override
  void initState() {
    super.initState();
    _initDb();
  }

  @override
  void dispose() {
    _controller.dispose();
    _db?.close();
    _db = null;
    super.dispose();
  }

  Future<void> _initDb() async {
    final dir = await getApplicationDocumentsDirectory();
    final path = join(dir.path, 'chat.db');
    final opened = await openDatabase(path, version: 1, onCreate: (db, v) async {
      await db.execute(
        'CREATE TABLE chats (id INTEGER PRIMARY KEY AUTOINCREMENT, '
        'user_text TEXT, assistant_text TEXT, timestamp TEXT, '
        'latency_ms INTEGER, status TEXT, error_msg TEXT)'
      );
    });
    if (!mounted) {
      await opened.close();
      return;
    }
    _db = opened;
    await _loadHistory();
  }

  Future<void> _loadHistory() async {
    final db = _db;
    if (db == null || !db.isOpen) return;

    // Восстановление «зависших» pending-строк после ухода с экрана/краша.
    final staleCutoff = DateTime.now()
        .subtract(kChatTimeout + const Duration(seconds: 5))
        .toIso8601String();
    await db.update(
      'chats',
      {
        'status': 'interrupted',
        'assistant_text': '(прервано)',
      },
      where: 'status = ? AND timestamp < ?',
      whereArgs: ['pending', staleCutoff],
    );

    final rows = await db.query('chats', orderBy: 'id ASC', limit: 50);
    if (!mounted) return;
    setState(() {
      _messages.clear();
      _messages.addAll(rows.map((r) => {
        'user': r['user_text'],
        'assistant': r['assistant_text'],
        'timestamp': r['timestamp'],
        'latency_ms': r['latency_ms'],
        'status': r['status'],
        'error_msg': r['error_msg'],
      }).toList());
    });
  }

  Future<void> _send() async {
    final text = _controller.text.trim();
    if (text.isEmpty) return;

    final startTime = DateTime.now();
    final myIndex = _messages.length;
    setState(() {
      _messages.add({
        'user': text,
        'assistant': null,
        'timestamp': startTime.toIso8601String(),
        'latency_ms': null,
        'status': 'pending',
      });
    });
    _controller.clear();

    int? rowId;
    final dbBefore = _db;
    if (dbBefore != null && dbBefore.isOpen) {
      rowId = await dbBefore.insert('chats', {
        'user_text': text,
        'assistant_text': null,
        'timestamp': startTime.toIso8601String(),
        'latency_ms': null,
        'status': 'pending',
        'error_msg': null,
      });
    }
    developer.log('Sending message: $text', name: 'ChatScreen');

    String? assistantText;
    String status = 'error';
    int? latencyMs;
    String? errorMsg;

    try {
      final t0 = DateTime.now().millisecondsSinceEpoch;
      final res = await http
          .post(
            Uri.parse('${widget.backendUrl}/api/chat'),
            headers: {'Content-Type': 'application/json; charset=utf-8'},
            body: utf8.encode(jsonEncode({'text': text})),
          )
          .timeout(kChatTimeout);
      latencyMs = DateTime.now().millisecondsSinceEpoch - t0;

      if (res.statusCode == 200) {
        final data = jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
        final reply = parseChatReply(data);
        assistantText = reply.text;
        status = reply.status;
        errorMsg = reply.error;
        developer.log('Backend OK, latency=${latencyMs}ms', name: 'ChatScreen');
      } else {
        final errReply = parseChatError(res.statusCode, utf8.decode(res.bodyBytes));
        assistantText = errReply.text;
        status = errReply.status;
        errorMsg = errReply.error;
        developer.log('Backend error: ${res.statusCode}',
            name: 'ChatScreen', level: 900);
      }
    } on TimeoutException {
      assistantText =
          'Сервер не ответил за ${kChatTimeout.inSeconds} с. Попробуйте ещё раз.';
      status = 'error';
      developer.log('Request timed out after ${kChatTimeout.inSeconds}s',
          name: 'ChatScreen', level: 1000);
    } catch (e) {
      assistantText = 'Нет связи: $e';
      status = 'error';
      developer.log('Network error: $e', name: 'ChatScreen', level: 1000);
    }

    // UI — только если виджет ещё жив; без этого не дойдём до записи в БД ниже.
    if (mounted) {
      setState(() {
        _messages[myIndex]['assistant'] = assistantText;
        _messages[myIndex]['status'] = status;
        _messages[myIndex]['latency_ms'] = latencyMs;
      });
    }

    // БД — пишем всегда, если строка была вставлена и база ещё открыта.
    final dbAfter = _db;
    if (rowId != null && dbAfter != null && dbAfter.isOpen) {
      await dbAfter.update(
        'chats',
        {
          'assistant_text': assistantText,
          'latency_ms': latencyMs,
          'status': status,
          'error_msg': errorMsg,
        },
        where: 'id = ?',
        whereArgs: [rowId],
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Expanded(
          child: ListView.builder(
            reverse: true,
            itemCount: _messages.length,
            itemBuilder: (ctx, i) {
              final m = _messages[_messages.length - 1 - i];
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (m['user'] != null)
                    Container(
                      alignment: Alignment.centerRight,
                      margin: const EdgeInsets.symmetric(
                          horizontal: 8, vertical: 4),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Colors.blue[100],
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Text(m['user']),
                    ),
                  if (m['status'] == 'pending' && m['assistant'] == null)
                    const _TypingBubble()
                  else if (m['assistant'] != null)
                    Container(
                      alignment: Alignment.centerLeft,
                      margin: const EdgeInsets.symmetric(
                          horizontal: 8, vertical: 4),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Colors.grey[200],
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (m['status'] == 'fallback')
                            Padding(
                              padding: const EdgeInsets.only(bottom: 4),
                              child: Row(
                                children: [
                                  const Icon(Icons.warning_amber_rounded,
                                      size: 14, color: Colors.orange),
                                  const SizedBox(width: 4),
                                  const Text('⚠ fallback — модель не ответила',
                                      style: TextStyle(
                                          fontSize: 11, color: Colors.orange)),
                                ],
                              ),
                            ),
                          if (m['status'] == 'guard_failed')
                            Padding(
                              padding: const EdgeInsets.only(bottom: 4),
                              child: Row(
                                children: [
                                  const Icon(Icons.gpp_maybe,
                                      size: 14, color: Colors.red),
                                  const SizedBox(width: 4),
                                  Expanded(
                                    child: Text('⚠ guard failed',
                                        style: const TextStyle(
                                            fontSize: 11,
                                            color: Colors.red)),
                                  ),
                                ],
                              ),
                            ),
                          Text(m['assistant']),
                          if (m['latency_ms'] != null)
                            Padding(
                              padding: const EdgeInsets.only(top: 4),
                              child: Text(
                                '${m['latency_ms']} ms · ${m['status']}',
                                style: const TextStyle(
                                    fontSize: 11, color: Colors.grey),
                              ),
                            ),
                        ],
                      ),
                    ),
                ],
              );
            },
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(8),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _controller,
                  decoration: const InputDecoration(
                    hintText: 'Сообщение...',
                    border: OutlineInputBorder(),
                  ),
                  onSubmitted: (_) => _send(),
                ),
              ),
              const SizedBox(width: 8),
              IconButton(
                icon: const Icon(Icons.send),
                onPressed: _send,
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _TypingBubble extends StatefulWidget {
  const _TypingBubble();

  @override
  State<_TypingBubble> createState() => _TypingBubbleState();
}

class _TypingBubbleState extends State<_TypingBubble>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
  )..repeat();

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Widget _dot(int index) {
    final t = (_ctrl.value - index * 0.2).clamp(0.0, 1.0);
    final opacity = 0.3 + 0.7 * (1.0 - (2 * t - 1).abs());
    return Opacity(
      opacity: opacity,
      child: Container(
        width: 8,
        height: 8,
        margin: const EdgeInsets.symmetric(horizontal: 2),
        decoration: const BoxDecoration(
          color: Colors.grey,
          shape: BoxShape.circle,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      alignment: Alignment.centerLeft,
      margin: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.grey[200],
        borderRadius: BorderRadius.circular(12),
      ),
      child: AnimatedBuilder(
        animation: _ctrl,
        builder: (context, _) => Row(
          mainAxisSize: MainAxisSize.min,
          children: [_dot(0), _dot(1), _dot(2)],
        ),
      ),
    );
  }
}
