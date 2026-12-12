"""Единая схема базы данных для server.py и backend/main.py."""
import sqlite3


def init_schema(db_path: str) -> None:
    """Создать таблицы, FTS5-индексы и триггеры. Вызывать один раз при старте процесса."""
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
                created_at TEXT,
                source_chat_id INTEGER,
                FOREIGN KEY (source_chat_id) REFERENCES chats(id)
            )
        """)
        con.commit()

        # Миграция: добавить source_chat_id, если колонки ещё нет
        columns = [row[1] for row in con.execute("PRAGMA table_info(notes)").fetchall()]
        if "source_chat_id" not in columns:
            con.execute("ALTER TABLE notes ADD COLUMN source_chat_id INTEGER")
            con.commit()

        # ---- FTS5: notes (title + summary) ----
        # Без content= — ручная синхронизация через триггеры ниже
        con.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts
            USING fts5(title, summary)
        """)

        # ---- FTS5: chats (user_text) ----
        con.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS chats_fts
            USING fts5(user_text)
        """)
        con.commit()

        # ---- Триггеры для notes_fts ----
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes
            BEGIN
                INSERT INTO notes_fts(rowid, title, summary)
                VALUES(new.id, new.title, new.summary);
            END
        """)
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE ON notes
            BEGIN
                UPDATE notes_fts
                SET title = new.title, summary = new.summary
                WHERE rowid = old.id;
            END
        """)
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes
            BEGIN
                DELETE FROM notes_fts WHERE rowid = old.id;
            END
        """)

        # ---- Триггеры для chats_fts ----
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS chats_ai AFTER INSERT ON chats
            BEGIN
                INSERT INTO chats_fts(rowid, user_text)
                VALUES(new.id, new.user_text);
            END
        """)
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS chats_au AFTER UPDATE ON chats
            BEGIN
                UPDATE chats_fts SET user_text = new.user_text WHERE rowid = old.id;
            END
        """)
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS chats_ad AFTER DELETE ON chats
            BEGIN
                DELETE FROM chats_fts WHERE rowid = old.id;
            END
        """)
        con.commit()

        # Разовый бэкфилл: заполнить FTS существующими строками
        con.execute("""
            INSERT OR IGNORE INTO notes_fts(rowid, title, summary)
            SELECT id, title, summary FROM notes
        """)
        con.execute("""
            INSERT OR IGNORE INTO chats_fts(rowid, user_text)
            SELECT id, user_text FROM chats
        """)
        con.commit()

        # ---- note_vectors: векторы эмбеддингов заметок ----
        con.execute("""
            CREATE TABLE IF NOT EXISTS note_vectors (
                note_id INTEGER PRIMARY KEY,
                vec BLOB NOT NULL,
                dim INTEGER NOT NULL,
                updated_at TEXT,
                FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
            )
        """)
        con.commit()

        # Триггер: при удалении заметки — удалить её вектор
        con.execute("""
            CREATE TRIGGER IF NOT EXISTS notes_vd AFTER DELETE ON notes
            BEGIN
                DELETE FROM note_vectors WHERE note_id = old.id;
            END
        """)
        con.commit()
    finally:
        con.close()
