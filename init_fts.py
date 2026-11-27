import sqlite3

DB_PATH = "chat.db"

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    summary TEXT,
    tags TEXT,
    content TEXT
);
""")

cur.execute("""
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(title, summary, tags, content);
""")

demo = [
    ("Termux выход", "Как выйти из Termux", "termux, cli", "Команда exit или Ctrl+D завершает сессию."),
    ("Git базовое", "Основные команды git", "git, github", "git add, git commit -m, git push."),
]
for t, s, tg, c in demo:
    cur.execute(
        "INSERT INTO notes (title, summary, tags, content) VALUES (?, ?, ?, ?)",
        (t, s, tg, c)
    )
    cur.execute(
        "INSERT INTO notes_fts (title, summary, tags, content) VALUES (?, ?, ?, ?)",
        (t, s, tg, c)
    )

conn.commit()
conn.close()
print("FTS5 готово!")



