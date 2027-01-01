"""Тесты нормализации should_extract в extract_note (строка «false»/«true» → bool)."""

import sys
import os
import unittest
from unittest.mock import MagicMock

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from assistant import Assistant


class TestExtractNoteBool(unittest.TestCase):
    """5 тестовых функций: нормализация should_extract."""

    def _mock_chat(self, assistant, response):
        """Подменить _chat на mock, принимающий *args, **kwargs."""
        assistant._chat = MagicMock(side_effect=lambda *args, **kwargs: response)

    # ── 1 ──
    def test_extract_note_false_string(self):
        """Строки 'false', ' false ', 'FALSE' → should_extract is False."""
        a = Assistant()
        for variant in ("false", " false ", "FALSE"):
            self._mock_chat(a, '{"should_extract": "' + variant.strip() + '"}')
            result = a.extract_note("тест")
            self.assertFalse(result.get("should_extract"))
            self.assertIsInstance(result.get("should_extract"), bool)

    # ── 2 ──
    def test_extract_note_true_string(self):
        """Строки 'true', ' true ', 'TRUE' → should_extract is True."""
        a = Assistant()
        for variant in ("true", " true ", "TRUE"):
            self._mock_chat(a, '{"should_extract": "' + variant.strip() + '"}')
            result = a.extract_note("тест")
            self.assertTrue(result.get("should_extract"))
            self.assertIsInstance(result.get("should_extract"), bool)

    # ── 3 ──
    def test_extract_note_raw_bool_and_int(self):
        """Настоящие JSON false/true и числа 0/1 → isinstance(..., bool), значения как сейчас."""
        a = Assistant()
        cases = [
            ('{"should_extract": false}', False),
            ('{"should_extract": true}', True),
            ('{"should_extract": 0}', False),
            ('{"should_extract": 1}', True),
        ]
        for response, expected in cases:
            self._mock_chat(a, response)
            result = a.extract_note("тест")
            self.assertIsInstance(result.get("should_extract"), bool)
            self.assertEqual(result.get("should_extract"), expected)

    # ── 4 ──
    def test_extract_note_missing_key(self):
        """Отсутствие ключа should_extract → False."""
        a = Assistant()
        self._mock_chat(a, '{"title": "test"}')
        result = a.extract_note("тест")
        self.assertFalse(result.get("should_extract"))
        self.assertIsInstance(result.get("should_extract"), bool)

    # ── 5 ──
    def test_extract_note_non_json(self):
        """_chat возвращает обычный текст без фигурных скобок → raw, should_extract=False."""
        a = Assistant()
        self._mock_chat(a, "не JSON")
        result = a.extract_note("тест")
        self.assertFalse(result.get("should_extract"))
        self.assertEqual(result.get("raw"), "не JSON")


if __name__ == "__main__":
    unittest.main()
