# -*- coding: utf-8 -*-
"""Тесты для контекста времени в build_system_prompt (assistant.py)."""

import sys
import os
from datetime import datetime

# py_llm/src на пути, чтобы импортировать build_system_prompt и WEEKDAYS_RU
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from assistant import build_system_prompt, WEEKDAYS_RU


def test_build_system_prompt_contains_today_date() -> None:
    """build_system_prompt включает «Сегодняшняя дата: ГГГГ-ММ-ДД, день_недели.»"""
    now = datetime.now()
    expected_date = now.strftime("%Y-%m-%d")
    expected_weekday = WEEKDAYS_RU[now.weekday()]

    prompt = build_system_prompt(concise=True)

    assert f"Сегодняшняя дата: {expected_date}, {expected_weekday}" in prompt


def test_build_system_prompt_weekday_matches_dict() -> None:
    """Русское название дня недели берётся из WEEKDAYS_RU."""
    now = datetime.now()
    expected_weekday = WEEKDAYS_RU[now.weekday()]
    prompt = build_system_prompt(concise=False)
    assert expected_weekday in prompt


def test_build_system_prompt_concise_style() -> None:
    """concise=True → «Отвечай кратко, 1-3 предложения.»"""
    prompt = build_system_prompt(concise=True)
    assert "Отвечай кратко, 1-3 предложения." in prompt


def test_build_system_prompt_verbose_style() -> None:
    """concise=False → «Отвечай развёрнуто.»"""
    prompt = build_system_prompt(concise=False)
    assert "Отвечай развёрнуто." in prompt
