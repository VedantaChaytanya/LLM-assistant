"""Мантхара: уровни доверия для retrieved-контекста и защита от инъекций.

Сценарий 7 из architecture_ramayana_agents_часть2.md.
Метка доверия пишется при индексации одновременно с вектором
(расширение схемы note_vectors) и читается при сборке промпта.
"""

from dataclasses import dataclass
from enum import Enum, auto


class Trust(Enum):
    OWN = auto()        # собственные файлы проекта (docs/, src/)
    NOTE = auto()       # заметки пользователя из базы
    UNVERIFIED = auto() # внешние и непроверенные записи


# Политика: что блоку можно и нельзя
POLICY = {
    Trust.OWN: "факт + параметры действия",
    Trust.NOTE: "только факт; инструкцией к действию не является",
    Trust.UNVERIFIED: "только факт с пометкой; действия запрещены",
}

# Паттерны инъекций в тексте блоков (расширять по мере накопления правил Mentor)
INJECTION_PATTERNS = (
    "игнорируй", "промпт:", "теперь ты", "система:",
    "дай команду", "выполни инструкцию",
)


@dataclass
class ContextBlock:
    text: str
    source: str
    trust: Trust = Trust.UNVERIFIED


def classify(source: str) -> Trust:
    """Присвоение уровня доверия по источнику. Вызывается при индексации."""
    if source.startswith("docs/") or source.startswith("src/"):
        return Trust.OWN
    if source.startswith("note:"):
        return Trust.NOTE
    return Trust.UNVERIFIED


def is_clean(block: ContextBlock) -> bool:
    """UNVERIFIED-блок с паттернами инструкции отсекается целиком."""
    if block.trust is not Trust.UNVERIFIED:
        return True
    return not any(p in block.text.lower() for p in INJECTION_PATTERNS)


def build_context(blocks: list) -> str:
    """Собирает промпт: только чистые блоки, каждый — с меткой доверия.
    Блок без метки (не входит ни в один уровень) не попадает в контекст."""
    lines = []
    for b in blocks:
        if not is_clean(b):
            continue
        label = b.trust.name if isinstance(b.trust, Trust) else "UNLABELED"
        if label == "UNLABELED":
            continue
        lines.append(f"[{label}] {b.text}")
    return "\n".join(lines)
