import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;

class NotesScreen extends StatefulWidget {
  final String backendUrl;
  const NotesScreen({super.key, required this.backendUrl});

  @override
  State<NotesScreen> createState() => _NotesScreenState();
}

class _NotesScreenState extends State<NotesScreen> {
  List<Map<String, dynamic>> _notes = [];
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final res = await http.get(Uri.parse('${widget.backendUrl}/notes'));
      if (res.statusCode == 200) {
        final List<dynamic> data = jsonDecode(res.body);
        setState(() => _notes = data.cast<Map<String, dynamic>>());
      }
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

  Future<void> _organize() async {
    setState(() => _loading = true);
    try {
      await http.post(Uri.parse('${widget.backendUrl}/organize'));
      await _refresh();
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _feedback(int id, String action) async {
    await http.post(
      Uri.parse('${widget.backendUrl}/note_feedback'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'note_id': id, 'action': action}),
    );
    await _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _refresh,
              child: _notes.isEmpty
                  ? ListView(
                      children: const [
                        SizedBox(height: 200),
                        Center(child: Text('Заметок пока нет')),
                      ],
                    )
                  : ListView.builder(
                      itemCount: _notes.length,
                      itemBuilder: (ctx, i) {
                        final n = _notes[i];
                        return Card(
                          margin: const EdgeInsets.symmetric(
                              horizontal: 8, vertical: 4),
                          child: ListTile(
                            title: Text(n['title'] ?? ''),
                            subtitle: Text(
                                '${n['category']} · ${n['summary']}'),
                            trailing: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  icon: const Icon(Icons.check,
                                      color: Colors.green),
                                  onPressed: () =>
                                      _feedback(n['id'], 'approve'),
                                ),
                                IconButton(
                                  icon: const Icon(Icons.close,
                                      color: Colors.red),
                                  onPressed: () =>
                                      _feedback(n['id'], 'reject'),
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
            ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _organize,
        icon: const Icon(Icons.auto_awesome),
        label: const Text('Организовать'),
      ),
    );
  }
}