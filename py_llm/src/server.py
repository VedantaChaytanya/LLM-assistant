"""Локальный HTTP-сервер: мост между Flutter-клиентом и ядром ассистента."""
import json
import re
import sqlite3
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from time import perf_counter
from urllib.parse import unquote

from assistant import Assistant
from db_schema import init_schema
from vec_search import search_by_vector
from search_hybrid import hybrid_search, _sanitize_fts
from planner import generate_plan, DB_PATH

HISTORY_TURNS = 3


def load_recent_history(limit: int = HISTORY_TURNS) -> list[dict]:
    """Вернуть последние limit пар (user, assistant) из chats, status='ok'."""
    con = None
    try:
        con = sqlite3.connect(DB_PATH)
        rows = con.execute(
            "SELECT user_text, assistant_text FROM chats "
            "WHERE status = 'ok' AND assistant_text IS NOT NULL "
            "  AND assistant_text != '' "
            "ORDER BY id DESC LIMIT ?",
            (limit,),  # 1 строка = 1 пара; limit=3 → 3 строки
        ).fetchall()
    except sqlite3.Error as e:
        print(f"[history] error loading: {e}")
        return []
    finally:
        if con is not None:
            con.close()

    # rows — от newest к oldest (DESC). reversed() → oldest к newest.
    # Для каждой пары: user, assistant.
    result = []
    for user_text, assistant_text in reversed(rows):
        result.append({"role": "user", "content": user_text})
        result.append({"role": "assistant", "content": assistant_text})
    return result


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

        if self.path.startswith("/search"):
            idx = self.path.find("?q=")
            if idx == -1:
                return self._send({"error": "нужен параметр q"}, 400)
            q = unquote(self.path[idx + 3:])
            if not q:
                return self._send({"error": "нужен параметр q"}, 400)
            try:
                # Гибридный поиск по заметкам (FTS + векторы)
                note_results = hybrid_search(q, top_k=10)
                results = []
                for nr in note_results:
                    results.append({
                        "id": nr["id"],
                        "title": nr["title"],
                        "summary": nr["summary"],
                        "score": nr["score"],
                        "similarity": nr.get("similarity"),
                        "channels": nr["channels"],
                        "source": "note",
                    })
                # FTS-поиск по чатам (векторного индекса для чатов нет)
                # Санитизация: убираем спецсимволы FTS5, которые ломают MATCH
                q_chat = _sanitize_fts(q)
                con = sqlite3.connect(DB_PATH)
                chat_rows = []
                if q_chat:
                    chat_rows = con.execute(
                        "SELECT c.id, c.user_text FROM chats_fts f "
                        "JOIN chats c ON c.id = f.rowid "
                        "WHERE chats_fts MATCH ? "
                        "ORDER BY bm25(chats_fts) LIMIT 10",
                        (q_chat,),
                    ).fetchall()
                con.close()
                for r in chat_rows:
                    results.append({"id": r[0], "title": None, "summary": r[1], "source": "chat"})
                return self._send(results)
            except sqlite3.OperationalError as e:
                err_msg = str(e)
                if "fts5" in err_msg.lower():
                    return self._send(
                        {"error": f"ошибка FTS-запроса: {err_msg}"}, 400
                    )
                return self._send({"error": str(e)}, 500)
            except Exception as e:
                return self._send({"error": str(e)}, 500)

        if self.path.startswith("/plan"):
            idx = self.path.find("?date=")
            if idx == -1:
                date_param = None
            else:
                date_param = unquote(self.path[idx + 6:])
                if date_param and not re.match(r"^\d{4}-\d{2}-\d{2}$", date_param):
                    return self._send({"error": "неверный формат даты, нужен YYYY-MM-DD"}, 400)

            try:
                t0 = perf_counter()
                plan = generate_plan(date_param)
                t1 = perf_counter()
                elapsed_ms = round((t1 - t0) * 1000)
                print(f"[timings] /plan: {elapsed_ms} ms")
                return self._send({**plan, "elapsed_ms": elapsed_ms})
            except ValueError as e:
                return self._send({"error": str(e)}, 400)
            except Exception as e:
                return self._send({"error": str(e)}, 500)

        if self.path.startswith("/digest"):
            idx = self.path.find("?date=")
            if idx == -1:
                date = datetime.now().strftime("%Y-%m-%d")
            else:
                date = unquote(self.path[idx + 6:])
                if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
                    return self._send({"error": "неверный формат даты, нужен YYYY-MM-DD"}, 400)

            try:
                con = sqlite3.connect(DB_PATH)
                rows = con.execute(
                    "SELECT id, title, summary, source_chat_id FROM notes "
                    "WHERE created_at LIKE ? ORDER BY id",
                    (date + "%",),
                ).fetchall()
                con.close()

                if not rows:
                    return self._send({"date": date, "notes_count": 0, "digest": "Заметок за эту дату нет", "elapsed_ms": 0})

                blocks = []
                for note_id, title, summary, source_chat_id in rows:
                    line = f"{title} — {summary}"
                    if source_chat_id is not None:
                        con = sqlite3.connect(DB_PATH)
                        chat_row = con.execute(
                            "SELECT user_text FROM chats WHERE id = ?",
                            (source_chat_id,),
                        ).fetchone()
                        con.close()
                        if chat_row:
                            line += f"\n  источник: {chat_row[0][:300]}"
                    blocks.append(line)

                prompt_text = "\n\n".join(blocks)
                digest_prompt = (
                    "Ты — ассистент, составляющий краткую сводку дня по заметкам.\n"
                    "На основе следующих заметок составь краткую сводку дня из 3–5 пунктов списком.\n\n"
                    f"Заметки:\n{prompt_text}\n\n"
                    "Ответь списком из 3–5 кратких пунктов на русском языке."
                )
                t0 = perf_counter()
                digest_result = assistant._chat(
                    [{"role": "user", "content": digest_prompt}],
                    temperature=0.3,
                )
                t1 = perf_counter()
                elapsed_ms = round((t1 - t0) * 1000)
                print(f"[timings] /digest: {elapsed_ms} ms")

                return self._send({
                    "date": date,
                    "notes_count": len(rows),
                    "digest": digest_result,
                    "elapsed_ms": elapsed_ms,
                })
            except Exception as e:
                return self._send({"error": str(e)}, 500)

        return self._send({"error": "неизвестный путь"}, 404)

    def do_POST(self):
        if self.path == "/api/chat":
            data = self._read_json()
            if not data or not data.get("text"):
                return self._send({"error": "нужен текст в поле 'text'"}, 400)
            concise = data.get("concise", False)
            try:
                history = load_recent_history()
                answer = assistant.answer(data["text"], concise=concise, history=history)
            except Exception as e:
                traceback.print_exc()
                return self._send({"error": str(e)}, 500)
            return self._send(answer)

        if self.path == "/api/extract":
            data = self._read_json()
            if not data or not data.get("text"):
                return self._send({"error": "нужен текст в поле 'text'"}, 400)
            return self._send(assistant.extract_note(data["text"]))

        if self.path == "/warmup":
            try:
                t0 = perf_counter()
                assistant._chat([{"role": "user", "content": "warmup"}])
                t1 = perf_counter()
                elapsed_ms = round((t1 - t0) * 1000)
                print(f"[timings] /warmup: {elapsed_ms} ms")
                return self._send({"ok": True, "elapsed_ms": elapsed_ms})
            except Exception as e:
                return self._send({"error": str(e)}, 500)

        if self.path == "/organize":
            data = self._read_json()
            text = None
            if data and data.get("text"):
                text = data["text"]

            if text:
                # Обрабатываем только переданный текст (без source_chat_id)
                t0 = perf_counter()
                result = assistant.extract_note(text)
                t1 = perf_counter()
                elapsed_ms = round((t1 - t0) * 1000)
                if not result.get("should_extract"):
                    print(f"[timings] /organize: {elapsed_ms} ms")
                    return self._send({"inserted": 0, "elapsed_ms": elapsed_ms})
                try:
                    con = sqlite3.connect(DB_PATH)
                    con.execute(
                        "INSERT INTO notes (title, category, summary, created_at, source_chat_id) VALUES (?, ?, ?, ?, ?)",
                        (result.get("title", ""), "заметка", result.get("summary", ""), datetime.now().isoformat(), None),
                    )
                    con.commit()
                    con.close()
                    print(f"[timings] /organize: {elapsed_ms} ms")
                    return self._send({"inserted": 1, "elapsed_ms": elapsed_ms})
                except Exception as e:
                    return self._send({"error": str(e)}, 500)
            else:
                # Нет текста — сканируем последние 20 записей из chats
                try:
                    con = sqlite3.connect(DB_PATH)
                    rows = con.execute(
                        "SELECT id, user_text FROM chats ORDER BY id DESC LIMIT 20"
                    ).fetchall()

                    inserted = 0
                    skipped = 0
                    total_ms = 0
                    for chat_id, user_text in rows:
                        # Дедуп: если заметка с этим source_chat_id уже есть — пропускаем
                        existing = con.execute(
                            "SELECT 1 FROM notes WHERE source_chat_id = ?",
                            (chat_id,),
                        ).fetchone()
                        if existing:
                            skipped += 1
                            continue

                        t0 = perf_counter()
                        result = assistant.extract_note(user_text)
                        t1 = perf_counter()
                        total_ms += round((t1 - t0) * 1000)
                        if result.get("should_extract"):
                            try:
                                con.execute(
                                    "INSERT INTO notes (title, category, summary, created_at, source_chat_id) VALUES (?, ?, ?, ?, ?)",
                                    (result.get("title", ""), "заметка", result.get("summary", ""), datetime.now().isoformat(), chat_id),
                                )
                                con.commit()
                                inserted += 1
                            except Exception:
                                con.rollback()
                    print(f"[timings] /organize: {total_ms} ms")
                    con.close()
                    return self._send({"inserted": inserted, "skipped": skipped, "elapsed_ms": total_ms})
                except Exception as e:
                    return self._send({"error": str(e)}, 500)

        if self.path == "/note_feedback":
            data = self._read_json()
            if not isinstance(data, dict):
                return self._send({"error": "нужен корректный JSON-объект"}, 400)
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

        if self.path == "/search/semantic":
            data = self._read_json()
            if not data or "query" not in data:
                return self._send({"error": "нужно поле 'query'"}, 400)
            query = data["query"]
            if not query or not query.strip():
                return self._send({"error": "поле 'query' не может быть пустым"}, 400)
            top_k = data.get("top", 5)
            try:
                top_k = int(top_k)
            except (TypeError, ValueError):
                return self._send({"error": "поле 'top' должно быть числом"}, 400)
            if top_k < 1 or top_k > 20:
                return self._send({"error": "поле 'top' должно быть от 1 до 20"}, 400)
            try:
                results = search_by_vector(query.strip(), top_k=top_k)
            except RuntimeError as e:
                return self._send(
                    {"error": f"Семантический поиск недоступен: {e}"}, 503
                )
            note_ids = [r[0] for r in results]
            con = sqlite3.connect(DB_PATH)
            rows = con.execute(
                "SELECT id, title, summary FROM notes WHERE id IN ({})".format(
                    ",".join("?" for _ in note_ids)
                ),
                note_ids,
            ).fetchall()
            con.close()
            text_map = {r[0]: (r[1] or "") + " " + (r[2] or "") for r in rows}
            MAX_TEXT_LEN = 200
            output = []
            for note_id, sim in results:
                text = text_map.get(note_id, "")
                output.append({
                    "id": note_id,
                    "text": text[:MAX_TEXT_LEN] if text else "",
                    "similarity": round(sim, 4),
                })
            return self._send({"results": output})

        return self._send({"error": "неизвестный путь"}, 404)

    def log_message(self, fmt, *args):
        print(f"[server] {self.command} {self.path}")


if __name__ == "__main__":
    init_schema(DB_PATH)
    host, port = "127.0.0.1", 8123
    print(f"Сервер ассистента: http://{host}:{port}")
    print("Эндпоинты: POST /api/chat, POST /api/extract, POST /organize, POST /note_feedback, POST /warmup, POST /search/semantic, GET /notes, GET /search?q=...")
    HTTPServer((host, port), Handler).serve_forever()
