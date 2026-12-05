"""Локальный HTTP-сервер: мост между Flutter-клиентом и ядром ассистента."""
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer

from assistant import Assistant
from db_schema import init_schema

assistant = Assistant()

DB_PATH = os.environ.get(
    "ASSISTANT_DB_PATH",
    os.path.join(os.path.expanduser("~"), "Documents", "chat.db"),
)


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

    def do_GET(self):
        if self.path == "/notes":
            try:
                con = sqlite3.connect(DB_PATH)
                rows = con.execute(
                    "SELECT id, title, category, summary, created_at FROM notes "
                    "ORDER BY created_at DESC"
                ).fetchall()
                con.close()
                notes = [
                    {"id": r[0], "title": r[1], "category": r[2],
                     "summary": r[3], "created_at": r[4]}
                    for r in rows
                ]
                return self._send(notes)
            except Exception as e:
                return self._send({"error": str(e)}, 500)

        return self._send({"error": "неизвестный путь"}, 404)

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

        if self.path == "/organize":
            data = self._read_json()
            text = None
            if data and data.get("text"):
                text = data["text"]

            if text:
                # Обрабатываем только переданный текст
                result = assistant.extract_note(text)
                if not result.get("ok", True):
                    return self._send({"ok": False, "reason": result.get("reason", "заметка не выделена")})
                try:
                    con = sqlite3.connect(DB_PATH)
                    cur = con.execute(
                        "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
                        (result["text"], result.get("kind", "extracted"), result["text"], result["created_at"]),
                    )
                    con.commit()
                    con.close()
                    return self._send({"inserted": 1})
                except Exception as e:
                    return self._send({"error": str(e)}, 500)
            else:
                # Нет текста — сканируем последние 20 записей из chats
                try:
                    con = sqlite3.connect(DB_PATH)
                    rows = con.execute(
                        "SELECT user_text FROM chats ORDER BY id DESC LIMIT 20"
                    ).fetchall()
                    con.close()

                    inserted = 0
                    for (user_text,) in rows:
                        result = assistant.extract_note(user_text)
                        if result.get("ok", True):
                            try:
                                con = sqlite3.connect(DB_PATH)
                                con.execute(
                                    "INSERT INTO notes (title, category, summary, created_at) VALUES (?, ?, ?, ?)",
                                    (result["text"], result.get("kind", "extracted"), user_text, result["created_at"]),
                                )
                                con.commit()
                                con.close()
                                inserted += 1
                            except Exception:
                                pass
                    return self._send({"inserted": inserted})
                except Exception as e:
                    return self._send({"error": str(e)}, 500)

        if self.path == "/note_feedback":
            data = self._read_json()
            note_id = data.get("note_id")
            action = data.get("action")
            if note_id is None:
                return self._send({"error": "нужно поле note_id"}, 400)
            try:
                con = sqlite3.connect(DB_PATH)
                if action == "reject":
                    con.execute("DELETE FROM notes WHERE id = ?", (note_id,))
                con.commit()
                con.close()
                return self._send({"ok": True})
            except Exception as e:
                return self._send({"error": str(e)}, 500)

        return self._send({"error": "неизвестный путь"}, 404)

    def log_message(self, fmt, *args):
        print(f"[server] {self.command} {self.path}")


if __name__ == "__main__":
    init_schema(DB_PATH)
    host, port = "127.0.0.1", 8123
    print(f"Сервер ассистента: http://{host}:{port}")
    print("Эндпоинты: POST /api/chat, POST /api/extract, POST /organize, POST /note_feedback, GET /notes. Ctrl+C — остановка.")
    HTTPServer((host, port), Handler).serve_forever()
