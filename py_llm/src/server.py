"""Локальный HTTP-сервер: мост между Flutter-клиентом и ядром ассистента."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from assistant import Assistant

assistant = Assistant()


class Handler(BaseHTTPRequestHandler):
    def _send(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return None

    def do_POST(self):
        if self.path == "/api/chat":
            data = self._read_json()
            if not data or not data.get("text"):
                return self._send({"error": "нужен текст в поле 'text'"}, 400)
            return self._send(assistant.answer(data["text"]))

        if self.path == "/api/extract":
            data = self._read_json()
            if not data or not data.get("text"):
                return self._send({"error": "нужен текст в поле 'text'"}, 400)
            return self._send(assistant.extract_note(data["text"]))

        return self._send({"error": "неизвестный путь"}, 404)

    def log_message(self, fmt, *args):
        print(f"[server] {self.command} {self.path}")


if __name__ == "__main__":
    host, port = "127.0.0.1", 8123
    print(f"Сервер ассистента: http://{host}:{port}")
    print("Эндпоинты: POST /api/chat, POST /api/extract. Ctrl+C — остановка.")
    HTTPServer((host, port), Handler).serve_forever()
