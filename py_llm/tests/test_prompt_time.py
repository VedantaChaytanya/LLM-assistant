# -*- coding: utf-8 -*-
"""Тесты для контекста времени в build_prompt."""

import sys
import os
from datetime import datetime

# backend на пути, чтобы импортировать build_prompt и WEEKDAYS_RU
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))

from main import build_prompt, WEEKDAYS_RU


def test_build_prompt_contains_today_date() -> None:
    """build_prompt включает «Сегодня: ДД.ММ.ГГГГ, день_недели.»"""
    now = datetime.now()
    expected_date = now.strftime("%d.%m.%Y")
    expected_weekday = WEEKDAYS_RU[now.weekday()]

    prompt = build_prompt("тест", [], concise=True)

    assert f"Сегодня: {expected_date}, {expected_weekday}" in prompt


def test_build_prompt_weekday_matches_dict() -> None:
    """Русское название дня недели берётся из WEEKDAYS_RU."""
    now = datetime.now()
    expected_weekday = WEEKDAYS_RU[now.weekday()]
    prompt = build_prompt("тест", [], concise=False)
    assert expected_weekday in prompt


def test_build_prompt_with_sources_unchanged() -> None:
    """С sources промпт по-прежнему содержит «[Заметка 1]»."""
    sources = [("Заметка", "Содержимое")]
    prompt = build_prompt("вопрос", sources, concise=False)
    assert "[Заметка 1]" in prompt
    assert "Заметка" in prompt
    assert "Содержимое" in prompt


def test_build_prompt_trust_instruction() -> None:
    """build_prompt содержит инструкцию «доверяй только этой строке»."""
    prompt = build_prompt("тест", [], concise=False)
    assert "доверяй только этой строке" in prompt
