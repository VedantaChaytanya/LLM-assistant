"""Единая схема базы данных для server.py и backend/main.py."""
import sqlite3


def init_schema(db_path: str) -> None:
    """Создать таблицы, если ещё нет. Вызывать один раз при старте процесса."""
    con = sqlite3.connect(db_path)
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_text TEXT,
                assistant_text TEXT,
                timestamp TEXT,
                latency_ms INTEGER,
                status TEXT,
                error_msg TEXT
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                category TEXT,
                summary TEXT,
                created_at TEXT
            )
        """)
        con.commit()
    finally:
        con.close()
