"""Эмбеддинг заметок через Ollama API (/api/embed, модель bge-m3)."""

import json
import os
import urllib.error
import urllib.request

EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3")
EMBED_DIM = 1024
_OLLAMA_BASE = (os.environ.get("OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")
OLLAMA_URL = _OLLAMA_BASE + "/api/embed"


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Послать список текстов в Ollama и вернуть список векторов (1024-мерных).

    Raises:
        RuntimeError: если Ollama недоступен или ответ не содержит .embeddings.
    """
    payload = json.dumps({"model": EMBED_MODEL, "input": texts}).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, ConnectionRefusedError) as exc:
        raise RuntimeError(
            f"Ollama недоступна на {OLLAMA_URL}: проверьте, запущен ли `ollama serve`. "
            f"Ошибка: {exc}"
        ) from exc

    embeddings = body.get("embeddings")
    if not embeddings or len(embeddings) != len(texts):
        raise RuntimeError(
            f"Ollama вернул {len(embeddings) if embeddings else 0} векторов, "
            f"ожидается {len(texts)}. Ответ: {body}"
        )
    if any(len(v) != EMBED_DIM for v in embeddings):
        bad = [len(v) for v in embeddings if len(v) != EMBED_DIM]
        raise RuntimeError(
            f"Неверная размерность вектора: найдены длины {bad}, "
            f"ожидается {EMBED_DIM}"
        )

    return [list(v) for v in embeddings]
