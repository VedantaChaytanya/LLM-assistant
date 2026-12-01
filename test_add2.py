import sqlite3
from datetime import datetime, timedelta
db = sqlite3.connect(r"C:\Users\Boss\Documents\chat.db")
now = datetime.now()
rows = [
    ((now - timedelta(days=35)).isoformat(), "old github session, month ago"),
]
db.executemany("INSERT INTO chats (timestamp, user_text) VALUES (?, ?)", rows)
db.commit()
db.close()
print("inserted ok")
