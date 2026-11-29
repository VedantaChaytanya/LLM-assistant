"""Ядро ассистента: обращение к Ollama с fallback-ответом и извлечением заметок."""
import json
import re
import time

import requests

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen-fast"

EXTRACT_SYSTEM = (
    "Ты классификатор реплик личного журнала. еши, стоит ли сохранить реплику как заметку.\n"
    "равило границы: заметка — это факт, паттерн, решение или проблема с конкретикой; "
    "болтовня — приветствие, благодарность или чистая эмоция без фактов.\n"
    "звлекай ТЬ если реплика содержит: план или решение на будущее; просьбу или команду; "
    "проблему с деталями (что не получилось и почему); устойчивую привычку или повторяющийся "
    "паттерн, которые стоит отслеживать.\n"
    " извлекай: приветствия и благодарности; эмоции и жалобы без конкретики; "
    "общие наблюдения о быте и самочувствии, если из них не следует задача.\n"
    "Сомневаешься — не извлекай.\n"
    "римеры:\n"
    'еплика: "апомни позвонить маме в пятницу" → '
    '{"should_extract": true, "title": "озвонить маме в пятницу", "tags": ["напоминание"], "summary": "апоминание: позвонить маме в пятницу."}\n'
    'еплика: "Сделал коммит, не сохранив файл, и удивлялся, почему история пустая" → '
    '{"should_extract": true, "title": "оммит без сохранённого файла", "tags": ["git", "ошибка"], "summary": "Сделал коммит без сохранения файла, история пустая."}\n'
    'еплика: "Третью неделю подряд начинаю день со списка задач" → '
    '{"should_extract": true, "title": "ривычка: план дня с утра", "tags": ["привычка"], "summary": "Третью неделю подряд пишет план дня с утра."}\n'
    'еплика: "аметил, что до десяти утра работаю максимально собранно" → '
    '{"should_extract": true, "title": "тренний фокус", "tags": ["наблюдение"], "summary": "учший фокус с утра до десяти."}\n'
    'еплика: "пять обедаю за компьютером и не замечаю вкуса еды" → '
    '{"should_extract": true, "title": "бед перед экраном", "tags": ["привычка"], "summary": "овторяется: ест обед перед экраном, не замечая еды."}\n'
    'еплика: "Спасибо, всё получилось!" → {"should_extract": false}\n'
    'еплика: "ривет, как дела?" → {"should_extract": false}\n'
    'еплика: "еня бесит, что постоянно прерывают" → {"should_extract": false}\n'
    "тветь строго одним JSON-объектом без пояснений.\n"
    'ля извлечения: {"should_extract": true, "title": "...", "tags": ["..."], "summary": "..."}\n'
    'ля отказа: {"should_extract": false}'
)


class Assistant:
    def __init__(self, url=OLLAMA_URL, model=DEFAULT_MODEL, timeout=120):
        self.url = url
        self.model = model
        self.timeout = timeout

    def _chat(self, messages, temperature=None):
        payload = {"model": self.model, "messages": messages, "stream": False}
        if temperature is not None:
            payload["options"] = {"temperature": temperature}
        resp = requests.post(self.url + "/api/chat", json=payload, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "").strip()

    def answer(self, question: str) -> dict:
        start = time.perf_counter()
        try:
            text = self._chat([{"role": "user", "content": question}])
            source = "ollama"
            if not text:
                raise ValueError("пустой ответ")
        except (requests.RequestException, ValueError):
            text = f"ривет! Ты спросил: {question}"
            source = "fallback"
        ttft = time.perf_counter() - start
        return {"response": text, "ttft": ttft, "source": source}

    def extract_note(self, text: str) -> dict:
        try:
            raw = self._chat([
                {"role": "system", "content": EXTRACT_SYSTEM},
                {"role": "user", "content": text},
            ], temperature=0.2)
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

