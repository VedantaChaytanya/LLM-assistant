"""Тесты ядра ассистента."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


from src.assistant import Assistant  # noqa: E402


def test_answer_returns_string():
    assistant = Assistant()
    reply = assistant.answer("Привет")
    assert isinstance(reply["response"], str)
    assert len(reply["response"]) > 0


def test_answer_contains_question():
    assistant = Assistant()
    reply = assistant.answer("тестовый вопрос")
    assert "тестовый вопрос" in reply["response"]


def test_ttft_below_threshold():
    assistant = Assistant()
    reply = assistant.answer("Привет")
    assert reply["ttft"] <= 3.0
