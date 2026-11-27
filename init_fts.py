import sqlite3
from datetime import datetime

DB_PATH = "chat.db"

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# Схема notes — точно как в backend/main.py (init_db)
cur.execute("""
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    tags TEXT,
    summary TEXT NOT NULL,
    source_ids TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT NOT NULL,
    feedback TEXT
)
""")

cur.execute("""
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(title, tags, summary);
""")

now = datetime.now().isoformat()
demo = [
    ("Termux выход", "заметка", "termux, cli", "Команда exit или Ctrl+D завершает сессию Termux."),
    ("Git базовое", "заметка", "git, github", "git add, git commit -m, git push."),
]
for t, cat, tg, s in demo:
    cur.execute(
        "INSERT INTO notes (title, category, tags, summary, status, created_at) "
        "VALUES (?, ?, ?, ?, 'approved', ?)",
        (t, cat, tg, s, now)
    )
    cur.execute(
        "INSERT INTO notes_fts (title, tags, summary) VALUES (?, ?, ?)",
        (t, tg, s)
    )

conn.commit()
conn.close()
print("FTS5 готово!")
