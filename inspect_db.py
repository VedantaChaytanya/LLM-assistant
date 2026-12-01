# inspect_db.py — разведка SQLite-базы для зеркала привычек
# Показывает: найденные базы, таблицы, колонки и примеры строк.
#
# Запуск:
#   python inspect_db.py                     — поиск баз в типичных местах
#   python inspect_db.py C:\путь\база.db     — разбор конкретного файла

import sqlite3
import os
import sys

# Где искать, если путь не передан
SEARCH_DIRS = [
    os.getcwd(),
    os.path.join(os.path.expanduser("~"), "Downloads"),
    os.path.join(os.path.expanduser("~"), "Documents"),
    os.path.join(os.path.expanduser("~"), "Desktop"),
]
EXTS = (".db", ".sqlite", ".sqlite3", ".db3")

def find_databases():
    found = []
    for d in SEARCH_DIRS:
        if not os.path.isdir(d):
            continue
        for root, dirs, files in os.walk(d):
            # не проваливаемся в большие системные джунгли
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in
                       ("node_modules", "build", ".git", "venv", "__pycache__")]
            for f in files:
                if f.lower().endswith(EXTS):
                    found.append(os.path.join(root, f))
            if len(found) > 40:  # достаточно для разведки
                return found
    return found

def is_sqlite(path):
    try:
        with open(path, "rb") as fh:
            return fh.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False

def inspect(path):
    print(f"\n=== БАЗА: {path} ===")
    try:
        db = sqlite3.connect(path)
        tables = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )]
        if not tables:
            print("  (таблиц нет — база пустая)")
            return
        for t in tables:
            cols = [r[1] for r in db.execute(f"PRAGMA table_info({t})")]
            n = db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"\n-- Таблица: {t}  (строк: {n})")
            print(f"   колонки: {', '.join(cols)}")
            for row in db.execute(f"SELECT * FROM {t} LIMIT 2"):
                text = str(row)
                print(f"   пример: {text[:200]}{'…' if len(text) > 200 else ''}")
        db.close()
    except sqlite3.DatabaseError as e:
        print(f"  не SQLite / ошибка: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        inspect(sys.argv[1])
    else:
        candidates = [p for p in find_databases() if is_sqlite(p)]
        if not candidates:
            print("SQLite-баз в типичных местах не найдено.")
            print("Подскажи путь к базе ассистента (файл .db/.sqlite) — запусти:")
            print("  python inspect_db.py ПУТЬ_К_ФАЙЛУ")
        for p in candidates:
            inspect(p)
