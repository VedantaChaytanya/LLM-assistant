from mcp.server.fastmcp import FastMCP
import json, urllib.request, sqlite3, os

mcp = FastMCP("llm-assistant")

# Путь к базе уточни по backend/main.py: найди sqlite3.connect(
DB_PATH = os.environ.get("ASSISTANT_DB", r"C:\Users\Boss\LLM-assistant-git\backend\notes.db")

@mcp.tool()
def ask_assistant(message: str) -> str:
    """Задать вопрос локальному LLM-ассистенту. Сервер должен быть запущен на localhost:8000."""
    req = urllib.request.Request(
        "http://localhost:8000/chat",
        data=json.dumps({"message": message}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=150) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data.get("answer", "")

@mcp.tool()
def notes_search(query: str, limit: int = 5) -> str:
    """Поиск по заметкам ассистента (LIKE-поиск по title и body)."""
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute(
            "SELECT title, body FROM notes WHERE title LIKE ? OR body LIKE ? LIMIT ?",
            (f"%{query}%", f"%{query}%", limit),
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return "Ничего не найдено."
    return "\n\n".join(f"[{t}]\n{b}" for t, b in rows)

if __name__ == "__main__":
    mcp.run()
