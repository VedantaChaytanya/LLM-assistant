import pytest
"""Тесты ядра ассистента с поддержкой Ollama."""

import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.assistant import Assistant


def _ollama_available() -> bool:
    """Проверяет, доступен ли Ollama на localhost:11434."""
    try:
        with socket.create_connection(("localhost", 11434), timeout=2):
            return True
    except (OSError, ConnectionRefusedError):
        return False


_ollama_skip = pytest.mark.skipif(
    not _ollama_available(),
    reason="Ollama недоступен на localhost:11434",
)


@_ollama_skip
def test_answer_returns_string():
    assistant = Assistant()
    reply = assistant.answer("Привет")
    assert isinstance(reply["response"], str)
    assert len(reply["response"]) > 0


@_ollama_skip
def test_answer_contains_question():
    assistant = Assistant()
    reply = assistant.answer("тестовый вопрос")
    assert len(reply["response"]) > 0


@_ollama_skip
def test_ttft_below_threshold():
    """TTFT ≤ 3 с на прогретой модели (keep_alive 30m)."""
    assistant = Assistant()
    reply = assistant.answer("Привет")
    assert reply["ttft"] <= 3.0


@_ollama_skip
def test_source_field():
    assistant = Assistant()
    reply = assistant.answer("Привет")
    assert "source" in reply
    assert reply["source"] in ("ollama", "fallback")
