"""Ядро ассистента: обращение к Ollama с fallback-ответом."""

import time

import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "tinyllama"


class Assistant:
    def __init__(self, url=OLLAMA_URL, model=DEFAULT_MODEL, timeout=10):
        self.url = url
        self.model = model
        self.timeout = timeout

    def answer(self, question: str) -> dict:
        start = time.perf_counter()
        try:
            resp = requests.post(
                self.url,
                json={"model": self.model, "prompt": question, "stream": False},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            text = resp.json().get("response", "").strip()
            source = "ollama"
            if not text:
                text = f"Привет! Ты спросил: {question}"
                source = "fallback"
        except (requests.RequestException, ValueError):
            text = f"Привет! Ты спросил: {question}"
            source = "fallback"
        ttft = time.perf_counter() - start
        return {"response": text, "ttft": ttft, "source": source}
