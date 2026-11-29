import sqlite3

con = sqlite3.connect("chat.db")

print("=== Схема таблиц ===")
for name in ("chats", "notes"):
    print(f"\n-- {name} --")
    for col in con.execute(f"pragma table_info({name})"):
        print(f"  {col[1]} {col[2]} {'PK' if col[5] else ''}")

print("\n=== Примеры строк ===")
for name in ("chats", "notes"):
    print(f"\n-- {name} --")
    for row in con.execute(f"select * from {name} limit 5"):
        # длинные значения обрезаем до 120 символов
        print(" ", tuple(str(v)[:120] if v is not None else None for v in row))

con.close()
