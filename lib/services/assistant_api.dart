import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;

class AssistantApi {
  AssistantApi({String baseUrl = 'http://127.0.0.1:8123'}) : _baseUrl = baseUrl;

  static const Duration kTimeout = Duration(seconds: 120);

  final String _baseUrl;

  Future<Map<String, dynamic>> chat(String text) async {
    final response = await http.post(
      Uri.parse('$_baseUrl/api/chat'),
      headers: {'Content-Type': 'application/json; charset=utf-8'},
      body: jsonEncode({'text': text}),
    ).timeout(kTimeout);
    if (response.statusCode != 200) {
      throw Exception('Ошибка сервера: ${response.statusCode}');
    }
    return jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> extractNote(String text) async {
    final response = await http.post(
      Uri.parse('$_baseUrl/api/extract'),
      headers: {'Content-Type': 'application/json; charset=utf-8'},
      body: jsonEncode({'text': text}),
    ).timeout(kTimeout);
    if (response.statusCode != 200) {
      throw Exception('Ошибка сервера: ${response.statusCode}');
    }
    return jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
  }
}
