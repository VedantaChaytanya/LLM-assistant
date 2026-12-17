"""Ядро ассистента: обращение к Ollama с fallback-ответом и извлечением заметок."""
import json
import os
import re
import sqlite3
import time

import requests

from guards import GuardResult, guard_rerun, run_guards

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen-fast"
DEFAULT_KEEP_ALIVE = os.environ.get("ASSISTANT_KEEP_ALIVE", "30m")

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
    'Реплика: "Пять обедаю за компьютером и не замечаю вкуса еды" → '
    '{"should_extract": true, "title": "Обед перед экраном", "tags": ["привычка"], "summary": "Повторяется: ест обед перед экраном, не замечая еды."}\n'
    'Реплика: "Спасибо, всё получилось!" → {"should_extract": false}\n'
    'Реплика: "Привет, как дела?" → {"should_extract": false}\n'
    'Реплика: "Меня бесит, что постоянно прерывают" → {"should_extract": false}\n'
    "Ответь строго одним JSON-объектом без пояснений.\n"
    'Для извлечения: {"should_extract": true, "title": "...", "tags": ["..."], "summary": "..."}\n'
    'Для отказа: {"should_extract": false}\n'
    "ОТВЕЧАЙ ТОЛЬКО валидным JSON без какого-либо текста до или после. Если реплика не стоит сохранения — ответь {\"should_extract\": false}."
)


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

    def answer(self, question: str) -> dict:
        start = time.perf_counter()
        text = ""
        source = "ollama"
        rerun_first: GuardResult | None = None
        try:
            text = self._chat([{"role": "user", "content": question}])
            rerun_first = guard_rerun(text)
            if not rerun_first.passed:
                text = self._chat([{"role": "user", "content": question}])
                rerun_first = guard_rerun(text)  # recheck second attempt
        except requests.RequestException:
            text = ""
        if not text or (rerun_first is not None and not rerun_first.passed):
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
        return {"response": text, "ttft": ttft, "source": source,
                "guards": guards_result,
                "guard_failed": not guards_result["all_passed"]}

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
            data["should_extract"] = bool(data.get("should_extract"))
            data.setdefault("title", "")
            data["tags"] = data.get("tags") if isinstance(data.get("tags"), list) else []
            data.setdefault("summary", "")
            data["category"] = "заметка"
            return data
        except (requests.RequestException, ValueError, json.JSONDecodeError) as e:
            return {"should_extract": False, "error": str(e)}
