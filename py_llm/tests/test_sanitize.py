# -*- coding: utf-8 -*-
"""Тесты для sanitize_answer — уборка служебных меток из ответа модели."""

import sys
import os

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# backend на пути, чтобы импортировать sanitize_answer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))

from main import sanitize_answer


def test_sanitize_verdict_only() -> None:
    """Одна строка-вербдикт → fallback."""
    result = sanitize_answer("Вопрос не answered.")
    assert result == "Не удалось получить ответ, попробуй переформулировать."


def test_sanitize_verdict_with_content() -> None:
    """Вербдикт + содержательная строка → только содержательная."""
    result = sanitize_answer("Вопрос не answered.\nСегодня пятница.")
    assert result == "Сегодня пятница."


def test_sanitize_no_verdict() -> None:
    """Без вербдикта — без изменений."""
    text = "Сегодня пятница."
    result = sanitize_answer(text)
    assert result == text


def test_sanitize_content_with_word() -> None:
    """«answered» как часть содержательной строки — не отбрасываем."""
    text = "Вопрос answered: да, сегодня пятница."
    result = sanitize_answer(text)
    assert result == text


def test_sanitize_multiline_verdict() -> None:
    """Несколько строк, первая — вербдикт."""
    result = sanitize_answer("Вопрос answered.\nПервый абзац.\nВторой абзац.")
    assert result == "Первый абзац.\nВторой абзац."


def test_sanitize_empty_input() -> None:
    """Пустой ввод → fallback."""
    result = sanitize_answer("")
    assert result == "Не удалось получить ответ, попробуй переформулировать."


def test_sanitize_case_insensitive() -> None:
    """Регистронезависимая проверка вербдикта."""
    result = sanitize_answer("вопрос answered.")
    assert result == "Не удалось получить ответ, попробуй переформулировать."

    result = sanitize_answer("ВОПРОС NOT ANSWERED!")
    assert result == "Не удалось получить ответ, попробуй переформулировать."
