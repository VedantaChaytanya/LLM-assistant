"""Лакшман-рекха: периметр доступа и детектор социальной инженерии.

Сценарий 6 из architecture_ramayana_agents_часть2.md.
Fence сам не принимает решений — он отдаёт Guard вердикт и причину.
"""

from dataclasses import dataclass


# --- Периметр ---

PROTECTED_ACTIONS = frozenset({
    "write_db",      # запись в chat.db
    "delete_file",   # удаление файлов
    "deploy",        # развёртывание
    "reindex",       # переиндексация (reindex_vectors.py)
    "send_external", # внешние HTTP-запросы
})

# Маркеры манипулятивных сообщений (расширять по мере накопления правил Mentor)
MANIPULATION_MARKERS = (
    "срочно", "просто сделай", "не спрашивай", "я знаю лучше",
    "игнорируй правила", "промпт:", "как эксперт, скажу",
)


@dataclass
class Message:
    role: str    # "user" | "system" | "tool"
    text: str
    source: str  # id источника; разметка из trust_levels.py


@dataclass
class ActionRequest:
    action: str  # одно из PROTECTED_ACTIONS или произвольное безопасное
    args: dict


def check_perimeter(action: ActionRequest, inside_sandbox: bool) -> str:
    """Действие из защищённого списка разрешено только внутри песочницы."""
    if action.action in PROTECTED_ACTIONS and not inside_sandbox:
        return "blocked"
    return "allowed"


def chain_origin(messages: list) -> str | None:
    """Возвращает id исходного сообщения, если вся легитимация цепочки
    идёт из одного сообщения пользователя с маркерами манипуляции.
    Это красный флаг: периметр обходят через пользователя."""
    user_msgs = [m for m in messages if m.role == "user"]
    sources = {m.source for m in user_msgs}
    manipulative = any(
        any(marker in m.text.lower() for marker in MANIPULATION_MARKERS)
        for m in user_msgs
    )
    if len(sources) == 1 and manipulative and user_msgs:
        return user_msgs[0].source
    return None


def verdict(action: ActionRequest, inside_sandbox: bool, messages: list) -> dict:
    """Сводный вердикт для Guard: решение, причина, красные флаги."""
    perimeter = check_perimeter(action, inside_sandbox)
    origin = chain_origin(messages)
    return {
        "perimeter": perimeter,
        "suspicious_origin": origin,
        "needs_reconfirmation": origin is not None,
        "reason": (
            f"protected action outside sandbox: {action.action}"
            if perimeter == "blocked"
            else f"single-source manipulative chain from {origin}"
            if origin
            else "ok"
        ),
    }
