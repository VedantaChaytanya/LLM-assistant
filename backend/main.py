import os
import json
import re
import time
import logging
import sqlite3
from datetime import datetime
from typing import List, Optional

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

# --- Логирование: файл + консоль ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s | %(message)s",
    handlers=[
        logging.FileHandler("app.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("llm-backend")

app = FastAPI()

DB_PATH = "chat.db"

# ================== БАЗА ДАННЫХ ==================

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_text TEXT NOT NULL,
            assistant_text TEXT,
            timestamp TEXT NOT NULL,
            latency_ms INTEGER,
            status TEXT,
            error_msg TEXT,
            organized INTEGER DEFAULT 0
        )
    """)
    c.execute("""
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
    c.execute("""
        CREATE INDEX IF NOT EXISTS idx_chats_organized
        ON chats(organized, status)
    """)
    conn.commit()
    conn.close()

init_db()

# ================== СХЕМЫ ==================

class ChatRequest(BaseModel):
    message: str

class NoteItem(BaseModel):
    title: str = Field(description="Короткий заголовок заметки")
    category: str = Field(
        description="Одна из категорий: план, ресурс, решение_задачи, заметка, вопрос"
    )
    tags: List[str]
    summary: str = Field(description="Краткое содержание в 1-2 предложениях")
    source_ids: List[int] = Field(description="ID строк из chats, на которых основана заметка")

class OrganizedNotes(BaseModel):
    notes: List[NoteItem]

class FeedbackRequest(BaseModel):
    note_id: int
    action: str  # approve / reject / edit
    new_title: Optional[str] = None
    new_summary: Optional[str] = None
    feedback: Optional[str] = None

# ================== ПРОМПТ ОРГАНИЗАЦИИ ==================

ORGANIZE_SYSTEM = "Ты строго следуешь формату: возвращаешь только валидный JSON без markdown и пояснений."

ORGANIZE_PROMPT = """Ты — ассистент, который наводит порядок в заметках.
Тебе дана история диалога пользователя с ассистентом (id, текст пользователя, ответ ассистента).
Разбей её на логические заметки:
- объединяй сообщения про одну тему в одну заметку;
- каждая заметка: заголовок, категория (план, ресурс, решение_задачи, заметка, вопрос), теги, краткое содержание;
- указывай source_ids — id строк, на которых основана заметка;
- отвечай ТОЛЬКО валидным JSON вида {{"notes": [...]}} без пояснений и без markdown.

История диалога:
{dialog}"""

# ================== ВСПОМОГАТЕЛЬНОЕ ==================

def _clean_json_text(text: str) -> str:
    """Вырезает первый JSON-объект из текста с любым мусором вокруг."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        return m.group(0)
    return text.strip()


def _call_llm(messages: list, temperature: float = 0.3, timeout: int = 300,
              json_mode: bool = False):
    """Вызов локальной модели через Ollama."""
    ollama_messages = [
        {"role": m["role"], "content": m["text"]} for m in messages
    ]
    payload = {
        "model": "qwen2.5:1.5b",
        "messages": ollama_messages,
        "options": {
            "num_ctx": 2048,
            "temperature": temperature,
        },
        "keep_alive": "1h",
        "stream": False,
    }
    if json_mode:
        payload["format"] = "json"
    t0 = time.perf_counter()
    resp = requests.post(
        "http://localhost:11434/api/chat",
        json=payload,
        timeout=timeout,
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    resp.raise_for_status()
    text = resp.json()["message"]["content"]
    return text, latency_ms

# ================== ЧАТ ==================

@app.post("/chat")
def chat(req: ChatRequest):
    row_id = None
    status = "ok"
    error_msg = None

    # 1. Сохраняем запрос пользователя
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        ts_iso = datetime.now().isoformat()
        c.execute(
            "INSERT INTO chats (user_text, assistant_text, timestamp, latency_ms, status, error_msg) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (req.message, None, ts_iso, None, "pending", None),
        )
        row_id = c.lastrowid
        conn.commit()
        conn.close()
        logger.info(f"New chat request saved, row_id={row_id}")
    except Exception as e:
        logger.error(f"Failed to save user request to DB: {e}", exc_info=True)
        return {"answer": "Ошибка сохранения запроса"}

    # 2. Вызов модели
    try:
        rag = get_rag_context(req.message)
        user_text = f"{req.message}\n\n{rag}" if rag else req.message
        answer, latency_ms = _call_llm(
            [{"role": "user", "text": user_text}], temperature=0.3, timeout=300
        )
        logger.info(f"LLM success, latency={latency_ms}ms, row_id={row_id}")
    except Exception as e:
        latency_ms = None
        status = "error"
        error_msg = str(e)
        logger.error(f"LLM call failed: {e}", exc_info=True)
        answer = f"Ошибка связи с моделью: {e}"

    # 3. Сохраняем ответ и метрики
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "UPDATE chats SET assistant_text = ?, latency_ms = ?, status = ?, error_msg = ? WHERE id = ?",
            (answer, latency_ms, status, error_msg, row_id),
        )
        conn.commit()
        conn.close()
        logger.info(f"Chat response saved, row_id={row_id}, status={status}")
    except Exception as e:
        logger.error(f"Failed to update chat response in DB: {e}", exc_info=True)

    return {"answer": answer}

@app.get("/history")
def history(limit: int = 50):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT id, user_text, assistant_text, timestamp, latency_ms, status "
        "FROM chats ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0], "user": r[1], "assistant": r[2], "timestamp": r[3],
            "latency_ms": r[4], "status": r[5],
        }
        for r in rows
    ]

# ================== ОРГАНИЗАЦИЯ ЗАМЕТОК ==================

@app.post("/organize")
def organize():
    """Берём необработанные сообщения и превращаем их в структурированные заметки."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT id, user_text, assistant_text, timestamp FROM chats "
        "WHERE status = 'ok' AND organized = 0 ORDER BY id ASC LIMIT 15"
    )
    rows = c.fetchall()
    conn.close()

    if not rows:
        logger.info("No new messages to organize")
        return {"created": 0, "notes": []}

    dialog_lines = "\n".join(
        f"id={r[0]} | пользователь: {r[1]} | ассистент: {r[2] or '(без ответа)'}"
        for r in rows
    )
    prompt = ORGANIZE_PROMPT.format(dialog=dialog_lines)
    messages = [
        {"role": "system", "text": ORGANIZE_SYSTEM},
        {"role": "user", "text": prompt},
    ]

    # --- Валидация JSON с ремоунд-циклом (до 3 попыток) ---
    parsed = None
    raw_text = None
    for attempt in range(1, 4):
        try:
            raw_text, latency_ms = _call_llm(messages, temperature=0.1, json_mode=True)
            logger.info(f"Organize call ok, latency={latency_ms}ms, attempt={attempt}")
            data = json.loads(_clean_json_text(raw_text))
            parsed = OrganizedNotes(**data)
            logger.info(f"Organize JSON valid, attempt={attempt}")
            break
        except Exception as e:
            preview = (raw_text or "")[:200].replace("\n", " ")
            logger.warning(f"Organize attempt {attempt} failed: {e} | raw={preview!r}")
            if raw_text is not None:
                messages = messages + [
                    {"role": "assistant", "text": raw_text},
                    {"role": "user", "text": (
                        f"Предыдущий ответ не является валидным JSON по схеме. "
                        f"Ошибка: {e}. Исправь и верни только валидный JSON."
                    )},
                ]

    if parsed is None:
        logger.error("Organize: failed to get valid JSON after 3 attempts")
        return {"created": 0, "error": "Модель вернула невалидный JSON"}

    # --- Сохраняем заметки и помечаем сообщения обработанными (в одной транзакции) ---
    now = datetime.now().isoformat()
    processed_ids = [r[0] for r in rows]
    saved = []
    conn = sqlite3.connect(DB_PATH)
    try:
        c = conn.cursor()
        processed_set = set(processed_ids)
        for note in parsed.notes:
            valid_ids = [i for i in note.source_ids if i in processed_set]
            if not valid_ids:
                valid_ids = processed_ids
            c.execute(
                "INSERT INTO notes (title, category, tags, summary, source_ids, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    note.title, note.category,
                    json.dumps(note.tags, ensure_ascii=False),
                    note.summary, json.dumps(valid_ids),
                    "pending", now,
                ),
            )
            saved.append({"id": c.lastrowid, "title": note.title, "category": note.category})
        c.executemany(
            "UPDATE chats SET organized = 1 WHERE id = ?",
            [(i,) for i in processed_ids],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception("Organize: DB transaction failed, rolled back")
        raise
    finally:
        conn.close()

    logger.info(f"Organized {len(saved)} notes from {len(rows)} messages")
    return {"created": len(saved), "notes": saved}

# ================== ОБРАТНАЯ СВЯЗЬ ==================

@app.post("/note_feedback")
def note_feedback(req: FeedbackRequest):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    if req.action == "approve":
        c.execute("UPDATE notes SET status = 'approved' WHERE id = ?", (req.note_id,))
    elif req.action == "reject":
        c.execute(
            "UPDATE notes SET status = 'rejected', feedback = ? WHERE id = ?",
            (req.feedback or "", req.note_id),
        )
    elif req.action == "edit":
        sets, args = ["status = 'edited'"], []
        if req.new_title:
            sets.append("title = ?")
            args.append(req.new_title)
        if req.new_summary:
            sets.append("summary = ?")
            args.append(req.new_summary)
        if req.feedback:
            sets.append("feedback = ?")
            args.append(req.feedback)
        args.append(req.note_id)
        c.execute(f"UPDATE notes SET {', '.join(sets)} WHERE id = ?", tuple(args))
    else:
        conn.close()
        raise HTTPException(status_code=400, detail="action must be approve/reject/edit")
    conn.commit()
    conn.close()
    logger.info(f"Note feedback: id={req.note_id}, action={req.action}")
    return {"ok": True}

@app.get("/notes")
def notes_list(status: str = None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    if status:
        c.execute(
            "SELECT id, title, category, tags, summary, status, source_ids "
            "FROM notes WHERE status = ? ORDER BY id DESC", (status,)
        )
    else:
        c.execute(
            "SELECT id, title, category, tags, summary, status, source_ids "
            "FROM notes WHERE status != 'rejected' ORDER BY id DESC"
        )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0], "title": r[1], "category": r[2],
            "tags": json.loads(r[3]) if r[3] else [],
            "summary": r[4], "status": r[5],
            "source_ids": json.loads(r[6]) if r[6] else [],
        }
        for r in rows
    ]

# ================== СТАТИСТИКА ==================

@app.get("/stats")
def stats():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT COUNT(*), "
        "SUM(CASE WHEN status = 'ok' THEN 1 ELSE 0 END), "
        "AVG(latency_ms) FROM chats WHERE status IN ('ok', 'error')"
    )
    total, ok, avg_latency = c.fetchone()
    c.execute(
        "SELECT COUNT(*), SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END), "
        "SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) FROM notes"
    )
    notes_total, notes_approved, notes_rejected = c.fetchone()
    conn.close()
    return {
        "chats_total": total or 0,
        "chats_ok": ok or 0,
        "avg_latency_ms": round(avg_latency) if avg_latency else None,
        "notes_total": notes_total or 0,
        "notes_approved": notes_approved or 0,
        "notes_rejected": notes_rejected or 0,
        "reject_rate": round((notes_rejected or 0) / notes_total, 2) if notes_total else None,
    }

def get_rag_context(question: str, top_k: int = 3) -> str:
    """Ищет релевантные заметки через FTS и возвращает блок для промпта."""
    words = re.findall(r"\w{3,}", question.lower())
    if not words:
        return ""
    fts_query = " OR ".join(f'"{w}"' for w in words)
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "SELECT title, summary, tags FROM notes_fts "
            "WHERE notes_fts MATCH ? LIMIT ?",
            (fts_query, top_k),
        )
        rows = cur.fetchall()
        conn.close()
    except sqlite3.OperationalError:
        return ""
    if not rows:
        return ""
    lines = ["Релевантные заметки из базы знаний:"]
    for title, summary, tags in rows:
        lines.append(f"- {title} [{tags or ''}]: {summary}")
    return "\n".join(lines)
