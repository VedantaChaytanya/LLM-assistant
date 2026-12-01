# returnability_proto.py
# Прототип метрики возвращаемости для зеркала привычек (v0.1, п.1 и п.2 ТЗ)
# Всё локально. Темы пока вручную — списком ключевых слов (честная заглушка).
# Запуск: python returnability_proto.py

import sqlite3
import statistics
from datetime import datetime, timedelta

# Живая база ассистента (после разведки inspect_db.py).
# Клон проекта: r"C:\Users\Boss\LLM-assistant-git\chat.db"
DB_PATH = r"C:\Users\Boss\Documents\chat.db"

# --- Честная заглушка: темы руками, пополнишь по ходу ---
TOPICS = {
    "работа":   ["работа", "дедлайн", "проект", "код", "задач"],
    "тревога":  ["тревог", "стресс", "не выспался", "перегружен"],
    "финансы":  ["деньги", "бюджет", "трат", "кредит"],
    "здоровье": ["спорт", "пробежк", "болит", "сон", "врач"],
    "termux":   ["termux"],
    "git":      ["git", "github", "коммит", "commit"],
}

WINDOW_DAYS = 30   # явное окно — из ТЗ 3.1

SESSION_GAP_MINUTES = 60  # сессию собираем по разрыву времени


def table_exists(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def load_messages(db):
    """
    Чаты из таблицы chats: (timestamp ISO, user_text).
    Плюс заметки из notes (title + summary), если таблица есть —
    обе записи идут в общий поток (ТЗ 2: чат + заметки).
    """
    rows = []
    cur = db.execute("SELECT timestamp, user_text FROM chats ORDER BY timestamp ASC")
    for ts, text in cur.fetchall():
        rows.append((datetime.fromisoformat(ts), (text or "").lower()))
    if table_exists(db, "notes"):
        cur = db.execute("SELECT created_at, title, summary FROM notes ORDER BY created_at ASC")
        for ts, title, summary in cur.fetchall():
            text = f"{title or ''} {summary or ''}".lower()
            rows.append((datetime.fromisoformat(ts), text))
    rows.sort(key=lambda r: r[0])
    return rows


def assign_sessions(msgs):
    """Разбивает записи на сессии по разрыву SESSION_GAP_MINUTES."""
    sessions = []
    cur_id = 0
    prev = None
    for ts, _ in msgs:
        if prev is None or (ts - prev) > timedelta(minutes=SESSION_GAP_MINUTES):
            cur_id += 1
        sessions.append(cur_id)
        prev = ts
    return sessions


def topic_hits(msgs, sessions, keywords):
    """Возвращает [(ts, session_id)] записей, где встретилась тема."""
    return [
        (ts, sid)
        for (ts, text), sid in zip(msgs, sessions)
        if any(k in text for k in keywords)
    ]


def returnability(hits, now, window_days=WINDOW_DAYS):
    """
    Метрика из ТЗ 3.1: число РАЗНЫХ сессий с темой, делённое на число дней
    между первым и последним упоминанием внутри окна.
    """
    cutoff = now - timedelta(days=window_days)
    in_window = sorted(h for h in hits if h[0] >= cutoff)
    if not in_window:
        return None
    sids = {sid for _, sid in in_window}
    span_days = max(1, (in_window[-1][0] - in_window[0][0]).days)
    return {
        "sessions": len(sids),
        "days_with": len({ts.date() for ts, _ in in_window}),
        "span_days": span_days,
        "score": len(sids) / span_days,          # возвращаемость
        "last_seen_days_ago": (now - in_window[-1][0]).days,
        "first_seen": in_window[0][0],           # якорь из ТЗ 3.5
        "last_seen": in_window[-1][0],
    }


def intervals_report(hits):
    """Отчёт по интервалам из ТЗ 3.2–3.3: медиана, разброс, фильтры цикла."""
    dts = sorted(ts for ts, _ in hits)
    if len(dts) < 3:
        return None  # фильтр: 2 точки — прямая, не цикл
    gaps = [(b - a).days for a, b in zip(dts, dts[1:])]
    if min(gaps) < 7:
        return {"verdict": "разрозненные всплески", "gaps": gaps}
    med = statistics.median(gaps)
    if max(gaps) - min(gaps) > 3 * med:
        return {"verdict": "два кластера + долгий разрыв", "gaps": gaps, "median": med}
    return {
        "verdict": "цикл-кандидат",
        "gaps": gaps,
        "median": med,
        "note": f"последний интервал {gaps[-1]} дн против медианы {med:.0f}",
    }


if __name__ == "__main__":
    db = sqlite3.connect(DB_PATH)
    msgs = load_messages(db)
    sessions = assign_sessions(msgs)
    now = msgs[-1][0] if msgs else datetime.now()

    print(f"База: {DB_PATH}")
    print(f"Окно: {WINDOW_DAYS} дней, записей всего (чат + заметки): {len(msgs)}\n")

    ranked = []
    for name, keys in TOPICS.items():
        hits = topic_hits(msgs, sessions, keys)
        r = returnability(hits, now)
        if not r:
            continue
        ranked.append((name, r, intervals_report(hits)))

    ranked.sort(key=lambda x: -x[1]["score"])
    for name, r, rep in ranked:
        print(f"«{name}»: {r['sessions']} сессий из {r['days_with']} дней, "
              f"возвращаемость {r['score']:.2f}, последний раз {r['last_seen_days_ago']} дн назад")
        if rep:
            print(f"   интервалы: {rep.get('gaps')} → {rep['verdict']}"
                  + (f" ({rep['note']})" if "note" in rep else ""))
        print(f"   якорь: впервые {r['first_seen'].strftime('%d.%m.%Y')}\n")

    if len(ranked) < 3:
        print("Данных мало, паттерн может быть случайным (паспорт честности, ТЗ 4)")
