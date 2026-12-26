"""Тесты чтения конфигурации из окружения (env vars).

Проверяем, что planner, assistant, embedder, agent читают
ASSISTANT_DB_PATH, OLLAMA_URL, ASSISTANT_MODEL, SERVER_URL,
TIMEOUT, MAX_STEPS из os.environ с корректными fallback-значениями,
включая пустые строки.
"""

import importlib
import sys
from pathlib import Path

import pytest


# ---------- фикстура для перезагрузки модулей ----------

_MODULES_TO_RELOAD = [
    "planner",
    "assistant",
    "embedder",
    "agent",
]


@pytest.fixture(autouse=True)
def _restore_modules():
    """После каждого теста — перезагрузить все затронутые модули,
    чтобы env-переменные не протекали в другие тесты."""
    yield
    for mod_name in _MODULES_TO_RELOAD:
        if mod_name in sys.modules:
            # Снять monkeypatch-переменные, которые могли быть установлены
            # (мы не знаем заранее какие именно, поэтому просто перезагружаем)
            importlib.reload(sys.modules[mod_name])


# ---------- planner ----------


class TestPlannerEnv:
    """planner.py: DB_PATH из ASSISTANT_DB_PATH или Path.home()."""

    def test_default_path_uses_home(self, monkeypatch):
        """Без ASSISTANT_DB_PATH → путь строится от Path.home()."""
        monkeypatch.delenv("ASSISTANT_DB_PATH", raising=False)
        monkeypatch.delenv("OLLAMA_URL", raising=False)
        mod = importlib.import_module("planner")
        importlib.reload(mod)
        expected = str(Path.home() / "Documents" / "chat.db")
        assert mod.DB_PATH == expected

    def test_env_overrides_default(self, monkeypatch):
        """С ASSISTANT_DB_PATH → берётся переменная."""
        monkeypatch.setenv("ASSISTANT_DB_PATH", "/custom/path/my.db")
        monkeypatch.delenv("OLLAMA_URL", raising=False)
        mod = importlib.import_module("planner")
        importlib.reload(mod)
        assert mod.DB_PATH == "/custom/path/my.db"

    def test_empty_string_fallback(self, monkeypatch):
        """Пустая строка → fallback на Path.home()."""
        monkeypatch.setenv("ASSISTANT_DB_PATH", "")
        monkeypatch.delenv("OLLAMA_URL", raising=False)
        mod = importlib.import_module("planner")
        importlib.reload(mod)
        expected = str(Path.home() / "Documents" / "chat.db")
        assert mod.DB_PATH == expected


# ---------- embedder ----------


class TestEmbedderEnv:
    """embedder.py: OLLAMA_URL из env + /api/embed."""

    def test_default_url(self, monkeypatch):
        """Без OLLAMA_URL → http://127.0.0.1:11434/api/embed."""
        monkeypatch.delenv("OLLAMA_URL", raising=False)
        mod = importlib.import_module("embedder")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://127.0.0.1:11434/api/embed"

    def test_env_overrides_default(self, monkeypatch):
        """С OLLAMA_URL=http://example:9999 → http://example:9999/api/embed."""
        monkeypatch.setenv("OLLAMA_URL", "http://example:9999")
        mod = importlib.import_module("embedder")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://example:9999/api/embed"

    def test_env_with_trailing_slash(self, monkeypatch):
        """OLLAMA_URL со слэшем в конце → слэш не дублируется."""
        monkeypatch.setenv("OLLAMA_URL", "http://example:9999/")
        mod = importlib.import_module("embedder")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://example:9999/api/embed"

    def test_empty_string_fallback(self, monkeypatch):
        """Пустая строка → fallback на дефолт."""
        monkeypatch.setenv("OLLAMA_URL", "")
        mod = importlib.import_module("embedder")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://127.0.0.1:11434/api/embed"


# ---------- assistant ----------


class TestAssistantEnv:
    """assistant.py: OLLAMA_URL и ASSISTANT_MODEL из env."""

    def test_default_values(self, monkeypatch):
        """Без переменных → дефолтные значения."""
        monkeypatch.delenv("OLLAMA_URL", raising=False)
        monkeypatch.delenv("ASSISTANT_MODEL", raising=False)
        mod = importlib.import_module("assistant")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://localhost:11434"
        assert mod.DEFAULT_MODEL == "qwen-fast"

    def test_env_overrides(self, monkeypatch):
        """С переменными → берутся из env."""
        monkeypatch.setenv("OLLAMA_URL", "http://my-ollama:11435")
        monkeypatch.setenv("ASSISTANT_MODEL", "my-model")
        mod = importlib.import_module("assistant")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://my-ollama:11435"
        assert mod.DEFAULT_MODEL == "my-model"

    def test_url_with_trailing_slash(self, monkeypatch):
        """OLLAMA_URL со слэшем → слэш убирается."""
        monkeypatch.setenv("OLLAMA_URL", "http://my-ollama:11435/")
        monkeypatch.delenv("ASSISTANT_MODEL", raising=False)
        mod = importlib.import_module("assistant")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://my-ollama:11435"

    def test_empty_string_fallback(self, monkeypatch):
        """Пустые строки → fallback на дефолты."""
        monkeypatch.setenv("OLLAMA_URL", "")
        monkeypatch.setenv("ASSISTANT_MODEL", "")
        mod = importlib.import_module("assistant")
        importlib.reload(mod)
        assert mod.OLLAMA_URL == "http://localhost:11434"
        assert mod.DEFAULT_MODEL == "qwen-fast"


# ---------- agent ----------


class TestAgentEnv:
    """agent.py: SERVER_URL, OLLAMA_URL, MODEL, TIMEOUT, MAX_STEPS из env."""

    def test_default_values(self, monkeypatch):
        """Без переменных → дефолтные значения."""
        for key in ("SERVER_URL", "OLLAMA_URL", "ASSISTANT_MODEL", "TIMEOUT", "MAX_STEPS"):
            monkeypatch.delenv(key, raising=False)
        mod = importlib.import_module("agent")
        importlib.reload(mod)
        assert mod.SERVER_URL == "http://127.0.0.1:8123"
        assert mod.OLLAMA_URL == "http://localhost:11434"
        assert mod.MODEL == "qwen-fast"
        assert mod.TIMEOUT == 120
        assert mod.MAX_STEPS == 5

    def test_env_overrides(self, monkeypatch):
        """С переменными → берутся из env."""
        monkeypatch.setenv("SERVER_URL", "http://srv:9999")
        monkeypatch.setenv("OLLAMA_URL", "http://ollama:8888")
        monkeypatch.setenv("ASSISTANT_MODEL", "agent-model")
        monkeypatch.setenv("TIMEOUT", "300")
        monkeypatch.setenv("MAX_STEPS", "10")
        mod = importlib.import_module("agent")
        importlib.reload(mod)
        assert mod.SERVER_URL == "http://srv:9999"
        assert mod.OLLAMA_URL == "http://ollama:8888"
        assert mod.MODEL == "agent-model"
        assert mod.TIMEOUT == 300
        assert mod.MAX_STEPS == 10

    def test_urls_with_trailing_slash(self, monkeypatch):
        """URL со слэшем → слэш убирается."""
        monkeypatch.setenv("SERVER_URL", "http://srv:9999/")
        monkeypatch.setenv("OLLAMA_URL", "http://ollama:8888/")
        monkeypatch.delenv("ASSISTANT_MODEL", raising=False)
        monkeypatch.delenv("TIMEOUT", raising=False)
        monkeypatch.delenv("MAX_STEPS", raising=False)
        mod = importlib.import_module("agent")
        importlib.reload(mod)
        assert mod.SERVER_URL == "http://srv:9999"
        assert mod.OLLAMA_URL == "http://ollama:8888"

    def test_empty_string_fallback(self, monkeypatch):
        """Пустые строки → fallback на дефолты."""
        monkeypatch.setenv("SERVER_URL", "")
        monkeypatch.setenv("OLLAMA_URL", "")
        monkeypatch.setenv("ASSISTANT_MODEL", "")
        monkeypatch.setenv("TIMEOUT", "")
        monkeypatch.setenv("MAX_STEPS", "")
        mod = importlib.import_module("agent")
        importlib.reload(mod)
        assert mod.SERVER_URL == "http://127.0.0.1:8123"
        assert mod.OLLAMA_URL == "http://localhost:11434"
        assert mod.MODEL == "qwen-fast"
        assert mod.TIMEOUT == 120
        assert mod.MAX_STEPS == 5

    def test_timeout_max_steps_are_int(self, monkeypatch):
        """TIMEOUT и MAX_STEPS — целые числа."""
        monkeypatch.delenv("SERVER_URL", raising=False)
        monkeypatch.delenv("OLLAMA_URL", raising=False)
        monkeypatch.delenv("ASSISTANT_MODEL", raising=False)
        monkeypatch.delenv("TIMEOUT", raising=False)
        monkeypatch.delenv("MAX_STEPS", raising=False)
        mod = importlib.import_module("agent")
        importlib.reload(mod)
        assert isinstance(mod.TIMEOUT, int)
        assert isinstance(mod.MAX_STEPS, int)
