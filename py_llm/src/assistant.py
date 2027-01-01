"""Ядро ассистента: обращение к Ollama с fallback-ответом и извлечением заметок."""
import datetime
import json
import os
import re
import sqlite3
import time

import requests

from guards import GuardResult, guard_rerun, run_guards
from search_hybrid import hybrid_search

WEEKDAYS_RU = ["понедельник", "вторник", "среда", "четверг",
               "пятница", "суббота", "воскресенье"]

OLLAMA_URL = (os.environ.get("OLLAMA_URL") or "http://localhost:11434").rstrip("/")
DEFAULT_MODEL = os.environ.get("ASSISTANT_MODEL") or "qwen-fast"
DEFAULT_KEEP_ALIVE = os.environ.get("ASSISTANT_KEEP_ALIVE", "30m")

# Порог релевантности для RAG-источников
# hybrid_search возвращает разные шкалы:
#   fts     → abs(bm25)/(1+abs(bm25)) ∈ [0, 1)
#   vector  → косинус ∈ [0, 1]
#   both    → косинус * 2.0 ∈ [0, 2]
# Единый порог 0.4 — сознательное упрощение:
#   FTS ≥0.4 — умеренное лексическое совпадение;
#   vector ≥0.4 — косинус ≈ "довольно похож";
#   both ≥0.4 → косинус ≥0.2 — мягче, т.к. уже буст.
# Калибровка — после v1.0.
RAG_TOP_K = 3
RAG_THRESHOLD = 0.4

EXTRACT_SYSTEM = (
    "Ты классификатор реплик личного журнала. Реши, стоит ли сохранить реплику как заметку.\n"
    "Правило границы: заметка — это факт, паттерн, решение или проблема с конкретикой; "
    "болтовня — приветствие, благодарность или чистая эмоция без фактов.\n"
    "Извлекай ТОЛЬКО если реплика содержит: план или решение на будущее; просьбу или команду; "
    "проблему с деталями (что не получилось и почему); устойчивую привычку или повторяющийся "
    "паттерн, которые стоит отслеживать.\n"
    "Не извлекай: приветствия и благодарности; эмоции и жалобы без конкретики; "
    "общие наблюдения о быте и самочувствии, если из них не следует задача.\n"
    "Сомневаешься — не извлекай.\n"
    "Примеры:\n"
    'Реплика: "Запомни позвонить маме в пятницу" → '
    '{"should_extract": true, "title": "Позвонить маме в пятницу", "tags": ["напоминание"], "summary": "Напоминание: позвонить маме в пятницу."}\n'
    'Реплика: "Сделал коммит, не сохранив файл, и удивлялся, почему история пустая" → '
    '{"should_extract": true, "title": "Коммит без сохранённого файла", "tags": ["git", "ошибка"], "summary": "Сделал коммит без сохранения файла, история пустая."}\n'
    'Реплика: "Третью неделю подряд начинаю день со списка задач" → '
    '{"should_extract": true, "title": "Привычка: план дня с утра", "tags": ["привычка"], "summary": "Третью неделю подряд пишет план дня с утра."}\n'
    'Реплика: "Заметил, что до десяти утра работаю максимально собранно" → '
    '{"should_extract": true, "title": "Утренний фокус", "tags": ["наблюдение"], "summary": "Лучший фокус с утра до десяти."}\n'
    'Реплика: "Опять обедаю за компьютером и не замечаю вкуса еды" → '
    '{"should_extract": true, "title": "Обед перед экраном", "tags": ["привычка"], "summary": "Повторяется: ест обед перед экраном, не замечая еды."}\n'
    'Реплика: "Спасибо, всё получилось!" → {"should_extract": false}\n'
    'Реплика: "Привет, как дела?" → {"should_extract": false}\n'
    'Реплика: "Меня бесит, что постоянно прерывают" → {"should_extract": false}\n'
    "Ответь строго одним JSON-объектом без пояснений.\n"
    'Для извлечения: {"should_extract": true, "title": "...", "tags": ["..."], "summary": "..."}\n'
    'Для отказа: {"should_extract": false}\n'
    "ОТВЕЧАЙ ТОЛЬКО валидным JSON без какого-либо текста до или после. Если реплика не стоит сохранения — ответь {\"should_extract\": false}."
)


def build_system_prompt(concise: bool = False) -> str:
    now = datetime.datetime.now()
    today_line = (f"Сегодняшняя дата: {now.strftime('%Y-%m-%d')}, "
                  f"{WEEKDAYS_RU[now.weekday()]}.")
    style = "Отвечай кратко, 1-3 предложения." if concise else "Отвечай развёрнуто."
    return (
        "Ты — локальный ассистент. Отвечай на русском. "
        "Опирайся прежде всего на заметки из базы. "
        + today_line
        + " Если заметок по теме нет — так и скажи и ответь общими знаниями. "
        "Не выдумывай названия методов и терминов: если не уверен — скажи об этом прямо. "
        "Отвечай только на русском языке. Не вставляй в ответ служебные пометки, "
        "статусы, оценки или метки (например, answered, needs_review, guard). "
        + style
    )


def sanitize_answer(text: str) -> str:
    """Убирает служебные метки-вербдикты из ответа модели."""
    lines = text.splitlines()
    cleaned = []
    for line in lines:
        if re.match(r"^\s*вопрос\s+(не\s+|not\s+)?answered[.!\s]*$", line, re.IGNORECASE):
            continue
        cleaned.append(line)
    result = "\n".join(cleaned).strip()
    if not result:
        return "Не удалось получить ответ, попробуй переформулировать."
    return result


class Assistant:
    def __init__(self, url=OLLAMA_URL, model=DEFAULT_MODEL, timeout=120):
        self.url = url
        self.model = model
        self.timeout = timeout

    def _chat(self, messages, temperature=None, format_=None):
        payload = {"model": self.model, "messages": messages, "stream": False, "keep_alive": DEFAULT_KEEP_ALIVE}
        if temperature is not None:
            payload["options"] = {"temperature": temperature}
        if format_ is not None:
            payload["format"] = format_
        resp = requests.post(self.url + "/api/chat", json=payload, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "").strip()

    def answer(self, question: str, concise: bool = False,
               history: list[dict] | None = None) -> dict:
        # RAG: поиск релевантных заметок (не входит в ttft)
        sources: list[dict] = []
        rag_notes: list[dict] = []
        try:
            hits = hybrid_search(question, top_k=10)
            rag_notes = [h for h in hits if h["score"] >= RAG_THRESHOLD][:RAG_TOP_K]
            sources = [
                {"id": h["id"], "title": h["title"], "score": h["score"]}
                for h in rag_notes
            ]
        except Exception as e:  # noqa: BLE001
            # Поиск не должен ронять чат: если hybrid_search/векторный канал
            # упал (нет Ollama, БД недоступна), отвечаем без источников.
            print(f"[RAG] поиск упал: {type(e).__name__}: {e}")

        start = time.perf_counter()
        text = ""
        source = "ollama"
        rerun_first: GuardResult | None = None
        system = build_system_prompt(concise)

        if rag_notes:
            notes_block = "Найденные заметки:\n" + "\n".join(
                f"- {n['title']}: {n['summary']}" for n in rag_notes
            )
            user_content = f"{notes_block}\n\nВопрос: {question}"
        else:
            user_content = question

        messages = [{"role": "system", "content": system}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_content})

        try:
            text = self._chat(messages)
            rerun_first = guard_rerun(text)
            if not rerun_first.passed:
                text = self._chat(messages)
                rerun_first = guard_rerun(text)  # recheck second attempt
        except requests.RequestException:
            text = ""
        if not text or (rerun_first is not None and not rerun_first.passed):
            sources = []
            text = f"Привет! Ты спросил: {question}"
            source = "fallback"
        ttft = time.perf_counter() - start
        try:
            guards_result = run_guards(text)
        except sqlite3.OperationalError as e:
            rr = guard_rerun(text)
            guards_result = {
                "rerun": {"passed": rr.passed, "reason": rr.reason},
                "facts": {"passed": False, "reason": f"db_degraded: {e}"},
                "all_passed": False,
            }
        # Для fallback — синтетический rerun (провал модели, а не guard_rerun)
        if source == "fallback":
            guards_result["rerun"] = {"passed": False, "reason": "no_answer_after_retry"}
            guards_result["all_passed"] = False
        text = sanitize_answer(text)
        return {"response": text, "ttft": ttft, "source": source,
                "guards": guards_result,
                "guard_failed": not guards_result["all_passed"],
                "sources": sources}

    def extract_note(self, text: str) -> dict:
        try:
            raw = self._chat([
                {"role": "system", "content": EXTRACT_SYSTEM},
                {"role": "user", "content": text},
            ], temperature=0.2, format_="json")
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if not match:
                return {"should_extract": False, "raw": raw[:200]}
            data = json.loads(match.group(0))
            se = data.get("should_extract")
            if isinstance(se, str):
                se = se.strip().lower() == "true"
            data["should_extract"] = bool(se)
            data.setdefault("title", "")
            data["tags"] = data.get("tags") if isinstance(data.get("tags"), list) else []
            data.setdefault("summary", "")
            data["category"] = "заметка"
            return data
        except (requests.RequestException, ValueError, json.JSONDecodeError) as e:
            return {"should_extract": False, "error": str(e)}
