# -*- coding: utf-8 -*-
"""
LLM-ассистент: FastAPI-бэкенд с гибридным RAG.
Поиск: FTS5 (лексический) + векторный (bge-m3 через Ollama), слияние по RRF.
Генерация: qwen2.5:1.5b через Ollama (localhost:11434), профили fast/organize.
"""

import re
import sqlite3
import sys
import time
import datetime
import os
import requests
from array import array
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# py_llm/src на пути, чтобы backend мог импортировать db_schema и guards
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py_llm", "src"))
from db_schema import init_schema
from guards import run_guards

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

WEEKDAYS_RU = {
    0: "понедельник", 1: "вторник", 2: "среда", 3: "четверг",
    4: "пятница", 5: "суббота", 6: "воскресенье",
}

app = FastAPI(title="LLM Assistant API")


@app.on_event("startup")
def _startup():
    init_schema(DB_PATH)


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
    """Векторный поиск: читает векторы из note_vectors,
    для заметок без вектора считает на лету и кэширует."""
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute("SELECT id, title, summary FROM notes ORDER BY id").fetchall()
        if not rows:
            return []

        q_vec = embed(query)
        q_norm = sum(a * a for a in q_vec) ** 0.5 or 1.0

        cached = {
            r[0]: r[1]
            for r in con.execute("SELECT note_id, vec FROM note_vectors")
        }

        scored = []
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        for note_id, title, summary in rows:
            vec = cached.get(note_id)
            if vec is None:
                # считаем на лету и сохраняем в кэш
                text = f"{title} {summary or ''}".strip()
                if not text:
                    continue
                vec = embed(text)
                con.execute(
                    "INSERT OR REPLACE INTO note_vectors (note_id, vec, dim, updated_at) "
                    "VALUES (?, ?, ?, ?)",
                    (note_id, array("f", vec).tobytes(), len(vec), now),
                )
                con.commit()
            else:
                vec = array("f").frombytes(vec).tolist()

            num = sum(a * b for a, b in zip(q_vec, vec))
            v_norm = sum(b * b for b in vec) ** 0.5 or 1.0
            scored.append((note_id, num / (q_norm * v_norm)))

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
    now = datetime.datetime.now()
    time_line = (
        f"Сегодня: {now.strftime('%d.%m.%Y')}, {WEEKDAYS_RU[now.weekday()]}. "
        "Вопросы о дате, дне недели, «сегодня» и «завтра» отвечай строго по этой строке. "
        "Прошлые упоминания даты или дня недели в этой переписке могут быть ошибочными — "
        "доверяй только этой строке. "
    )
    system = (
        "Ты — локальный ассистент. Отвечай на русском. "
        "Опирайся прежде всего на заметки из базы. "
        + time_line
        + "Если заметок по теме нет — так и скажи и ответь общими знаниями. "
        "Не выдумывай названия методов и терминов: если не уверен — скажи об этом прямо. "
        "Отвечай только на русском языке. Не вставляй в ответ служебные пометки, "
        "статусы, оценки или метки (например, answered, needs_review, guard). "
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


def sanitize_answer(text: str) -> str:
    """Убирает служебные метки-вербдикты из ответа модели."""
    lines = text.splitlines()
    cleaned = []
    for line in lines:
        if re.match(r"^\s*вопрос\s+(не\s+|not\s+)?answered[.!\s]*$", line, re.IGNORECASE):
            continue  # отбрасываем строку-вербдикт
        cleaned.append(line)
    result = "\n".join(cleaned).strip()
    if not result:
        return "Не удалось получить ответ, попробуй переформулировать."
    return result


# ---------- Эндпоинты ----------

@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    start = time.perf_counter()
    model = PROFILES.get(req.profile, PROFILES["default"])
    concise = req.concise or req.profile == "fast"

    # ── Guard_Indra: проверка входящего сообщения ──
    guard_failed = False
    guard_reason = ""
    try:
        guards_result = run_guards(req.message)
        guard_failed = not guards_result["all_passed"]
        guard_reason = guards_result.get("reason", "")
    except Exception as e:
        # fail-open: если guards сломался — пропускаем сообщение дальше
        print(f"[guard] error: {e}")

    if guard_failed:
        latency = int((time.perf_counter() - start) * 1000)
        print(f"[guard] guard_failed: True  reason: {guard_reason}  latency_ms: {latency}")
        return ChatResponse(
            answer="Этот запрос я выполнить не могу. Попробуй переформулировать.",
            sources=[],
            latency_ms=latency,
        )

    search_start = time.perf_counter()
    try:
        hits = hybrid_search(req.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"search error: {e}")

    search_latency_ms = int((time.perf_counter() - search_start) * 1000)
    print(f"[guard] guard_failed: {guard_failed}  reason: {guard_reason}  search_latency_ms: {search_latency_ms}")

    sources: list[tuple[str, str]] = []
    for note_id, _score in hits:
        note = get_note(note_id)
        if note:
            sources.append(note)

    prompt = build_prompt(req.message, sources, concise)
    try:
        raw_answer = generate(prompt, model)
        answer = sanitize_answer(raw_answer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ollama error: {e}")

    latency = int((time.perf_counter() - start) * 1000)
    titles = [title for title, _ in sources]
    return ChatResponse(answer=answer, sources=titles, latency_ms=latency)


@app.get("/health")
def health():
    return {"status": "ok"}
