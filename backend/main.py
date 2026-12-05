# -*- coding: utf-8 -*-
"""
LLM-ассистент: FastAPI-бэкенд с гибридным RAG.
Поиск: FTS5 (лексический) + векторный (bge-m3 через Ollama), слияние по RRF.
Генерация: qwen2.5:1.5b через Ollama (localhost:11434), профили fast/organize.
"""

import sqlite3
import time
import os
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB_PATH = os.environ.get(
    "ASSISTANT_DB_PATH",
    os.path.join(os.path.expanduser("~"), "Documents", "chat.db"),
)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
GEN_MODEL = "qwen2.5:1.5b"
EMB_MODEL = "bge-m3"

PROFILES = {
    "default": "qwen2.5:1.5b",
    "fast": "qwen-fast",
    "organize": "qwen-organize",
}

TOP_K_FTS = 5       # сколько результатов берём из FTS
TOP_K_VEC = 5       # сколько из векторного поиска
RRF_K = 60          # константа слияния RRF
CONTEXT_LIMIT = 3   # сколько заметок максимум уходит в промпт

app = FastAPI(title="LLM Assistant API")


def _init_schema():
    """Создать таблицы, если ещё нет."""
    con = sqlite3.connect(DB_PATH)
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
            DROP TABLE IF EXISTS notes
        """)
        con.execute("""
            CREATE TABLE notes (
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


@app.on_event("startup")
def _startup():
    _init_schema()


class ChatRequest(BaseModel):
    message: str
    concise: bool = False
    profile: str = "fast"


class ChatResponse(BaseModel):
    answer: str
    sources: list[str] = []
    latency_ms: int = 0


# ---------- Поиск ----------

def fts_search(query: str, limit: int) -> list[tuple[int, float]]:
    """Лексический поиск по notes_fts. Возвращает [(note_id, score)]."""
    con = sqlite3.connect(DB_PATH)
    try:
        # санитизация: берём слова запроса, склеиваем через OR
        terms = [t for t in query.replace('"', " ").split() if t][:8]
        if not terms:
            return []
        match_expr = " OR ".join(f'"{t}"' for t in terms)
        rows = con.execute(
            """
            SELECT n.id, bm25(notes_fts) AS score
            FROM notes_fts f
            JOIN notes n ON n.id = f.rowid
            WHERE notes_fts MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (match_expr, limit),
        ).fetchall()
        return [(r[0], r[1]) for r in rows]
    finally:
        con.close()


def embed(text: str) -> list[float]:
    """Эмбеддинг текста через Ollama /api/embeddings."""
    resp = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={"model": EMB_MODEL, "prompt": text},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["embedding"]


def vec_search(query: str, limit: int) -> list[tuple[int, float]]:
    """Векторный поиск: cos-подобие в Python по заметкам из базы."""
    con = sqlite3.connect(DB_PATH)
    try:
        # если в notes есть колонка embedding — используем её;
        # пока считаем на лету для простоты
        rows = con.execute("SELECT id, title, summary FROM notes").fetchall()
        if not rows:
            return []
        q_vec = embed(query)
        scored = []
        for note_id, title, summary in rows:
            text = f"{title} {summary or ''}"
            v_vec = embed(text)
            num = sum(a * b for a, b in zip(q_vec, v_vec))
            den = (sum(a * a for a in q_vec) ** 0.5) * (sum(b * b for b in v_vec) ** 0.5) or 1.0
            scored.append((note_id, num / den))
        scored.sort(key=lambda x: -x[1])
        return scored[:limit]
    finally:
        con.close()


def hybrid_search(query: str) -> list[tuple[int, float]]:
    """Слияние FTS и векторного поиска по RRF."""
    fts_hits = fts_search(query, TOP_K_FTS)
    try:
        vec_hits = vec_search(query, TOP_K_VEC)
    except Exception:
        # Ollama недоступна или эмбеддер не загружен — работаем на FTS
        vec_hits = []

    scores: dict[int, float] = {}
    for rank, (note_id, _) in enumerate(fts_hits):
        scores[note_id] = scores.get(note_id, 0.0) + 1.0 / (RRF_K + rank + 1)
    for rank, (note_id, _) in enumerate(vec_hits):
        scores[note_id] = scores.get(note_id, 0.0) + 1.0 / (RRF_K + rank + 1)

    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return ranked[:CONTEXT_LIMIT]


def get_note(note_id: int) -> tuple[str, str] | None:
    con = sqlite3.connect(DB_PATH)
    try:
        row = con.execute("SELECT title, summary FROM notes WHERE id = ?", (note_id,)).fetchone()
        return (row[0], row[1] or "") if row else None
    finally:
        con.close()


# ---------- Генерация ----------

def build_prompt(message: str, sources: list[tuple[str, str]], concise: bool) -> str:
    ctx_blocks = "\n\n".join(
        f"[Заметка {i + 1}] {title}\n{body}" for i, (title, body) in enumerate(sources)
    )
    style = "Отвечай кратко, 1-3 предложения." if concise else "Отвечай развёрнуто."
    system = (
        "Ты — локальный ассистент. Отвечай на русском. "
        "Опирайся прежде всего на заметки из базы. "
        "Если заметок по теме нет — так и скажи и ответь общими знаниями. "
        "Не выдумывай названия методов и терминов: если не уверен — скажи об этом прямо. "
        + style
    )
    if ctx_blocks:
        return f"{system}\n\nЗаметки:\n{ctx_blocks}\n\nВопрос: {message}"
    return f"{system}\n\nВопрос: {message}"


def generate(prompt: str, model: str = GEN_MODEL) -> str:
    resp = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "30m",
        },
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()["response"].strip()


# ---------- Эндпоинты ----------

@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    start = time.perf_counter()
    model = PROFILES.get(req.profile, PROFILES["default"])
    concise = req.concise or req.profile == "fast"

    try:
        hits = hybrid_search(req.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"search error: {e}")

    sources: list[tuple[str, str]] = []
    for note_id, _score in hits:
        note = get_note(note_id)
        if note:
            sources.append(note)

    prompt = build_prompt(req.message, sources, concise)
    try:
        answer = generate(prompt, model)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ollama error: {e}")

    latency = int((time.perf_counter() - start) * 1000)
    titles = [title for title, _ in sources]
    return ChatResponse(answer=answer, sources=titles, latency_ms=latency)


@app.get("/health")
def health():
    return {"status": "ok"}
