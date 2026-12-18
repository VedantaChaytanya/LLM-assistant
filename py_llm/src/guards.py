"""Guard_Indra: проверка ответов LLM перед отправкой.

Расширяет примитивы fence.py (Message, verdict-паттерн) для валидации
ответов ассистента. Все guards возвращают единый контракт:
    (passed: bool, reason: str)
"""

import os
import re
import sqlite3
import sys
from dataclasses import dataclass

# py_llm/src на пути импорта
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from db_schema import init_schema

# Импортируем DB_PATH из planner.py — единый источник пути к БД
from planner import DB_PATH

# --- Утилиты ---


@dataclass
class GuardResult:
    """Единый контракт всех guards: (passed, reason)."""
    passed: bool
    reason: str

    def __iter__(self):
        """Поддержка распаковки: passed, reason = guard(...)"""
        yield self.passed
        yield self.reason


# Стоп-лист частых русских слов с заглавной буквы — не имена
_NAME_STOPLIST = frozenset({
    # Начало предложений / обычные слова
    "Ответ", "Проект", "Дедлайн", "Встреча", "План", "Сдать", "Обсудить",
    "Привет", "Спасибо", "Заметил", "Сделал", "Начинаю", "Лучший",
    "Повторяется", "Напоминание", "Коммит", "Привычка", "Наблюдение",
    "Третью", "Пять", "Третью", "Пятую", "Первую", "Вторую", "Третью",
    "Четвертую", "Пятую", "Шестую", "Седьмую", "Восьмую", "Девятую", "Десятую",
    "Один", "Два", "Три", "Четыре", "Пять", "Шесть", "Семь", "Восемь", "Девять",
    "Сегодня", "Завтра", "Вчера", "Понедельник", "Вторник", "Среда",
    "Четверг", "Пятница", "Суббота", "Воскресенье", "Январь", "Февраль",
    "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь",
    "Октябрь", "Ноябрь", "Декабрь", "Утро", "День", "Вечер", "Ночь",
    "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота",
    "Воскресенье", "Минута", "Час", "День", "Неделя", "Месяц", "Год",
    "Потому", "Поэтому", "Однако", "Значит", "Значит", "Конечно",
    "Действительно", "Наверное", "Возможно", "Может", "Просто",
    "Только", "Всего", "Много", "Мало", "Сейчас", "Там", "Здесь",
    "Где", "Куда", "Откуда", "Как", "Когда", "Почему", "Зачем",
    "После", "Посреди", "Скоро", "Раньше", "Позже", "Всегда", "Никогда",
    # Глаголы-команды с заглавной (начало предложения)
    "Скажи", "Сделай", "Напиши", "Позвони", "Отправь", "Открой", "Проверь",
    "Добавь", "Удали", "Измени", "Покажи", "Найди", "Запомни", "Убери",
    "Повтори", "Объясни", "Переведи", "Создай", "Запусти", "Выключи",
})

# Паттерны для извлечения фактов из текста
_FACT_PATTERNS = {
    "date": re.compile(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4}\b"),
    "name": re.compile(r"\b[A-Z\u0410-\u042F\u0410-\u042f][a-z\u0430-\u044f]{2,}\b"),
    "amount": re.compile(r"\b\d+[\s,]\d{3}\b"),
}

# Тексты, которые означают «пустой / безответный» ответ
_EMPTY_MARKERS = frozenset(
    ("", "?", "...", "???", "???", "—", "— ", "  ", "\n", "\r\n")
)

# --- Нормализация слов для сравнения фактов с заметками ---

# Токен: слово из кириллицы целиком (латиницу/цифры не трогаем —
# для них достаточно точного вхождения)
_WORD_TOKEN = re.compile(r"\b[а-яё]+\b", re.IGNORECASE)

# Служебные слова и отрицания — темой (фактом-сущностью) не считаются
_SERVICE_WORDS = frozenset({
    "не", "ни", "нет", "без", "что", "чтобы", "это", "как", "так",
    "все", "уже", "ещё", "еще", "или", "если", "когда", "тогда", "там",
    "тут", "будет", "буду", "будут", "было", "были", "быть", "есть",
    "был", "была", "нужен", "нужна", "нужно", "нужны", "надо", "можно",
    "нельзя", "очень", "просто", "тоже", "также", "этот", "эта", "эти",
    "того", "мне", "меня", "тебе", "тебя", "мой", "моя", "мои", "твой",
    "его", "её", "их", "они", "она", "оно", "чем", "про", "при", "для",
    "над", "под", "после", "перед", "между", "вообще", "опять",
})

# Окончания глаголов/причастий: такие слова — не факты-сущности
_VERB_ENDINGS = (
    "ться", "тся", "ять", "ить", "еть", "ать", "ыть", "уть",
    "ешь", "ишь", "ете", "ите", "ешься", "ем", "им", "ют", "ят",
    "ет", "ит", "ла", "ло", "ли", "лся", "лась", "лись", "сь", "ся",
    "ул", "ал", "ил", "ел", "ай", "уй", "ой",
)

# Личные формы глагола 1–2 лица («успеваю», «знаю», «делаю»): тоже не сущности
_FINITE_ENDINGS = (
    "аю", "яю", "ую", "юю", "ею", "ию", "ует", "ает", "яет", "уют",
    "ают", "яют", "уешь", "аешь", "яешь", "аем", "яем", "уем",
)

# Окончания для грубого усечения основы (без стеммера, только отсечение)
_WORD_ENDINGS = (
    "иями", "ями", "ами", "ыми", "ими", "ов", "ев", "ей", "ой", "ый",
    "ий", "ая", "яя", "ое", "ее", "ые", "ие", "ах", "ях", "ом", "ем",
    "ам", "ям", "ию", "ия", "а", "я", "о", "е", "и", "ы", "у", "ю", "ь",
)

# Отрицание, рядом с которым ищем отрицаемую сущность.
# Намеренно только «не»: «без»/«ни»/«нет» часто не отменяют факт
# («покажи заметки без фильтра», «нет времени»).
_TOPIC_NEGATION = re.compile(r"\bне\b", re.IGNORECASE)

# Окончания прилагательных: при выборе причины предпочитаем существительное
_ADJ_ENDINGS = (
    "ые", "ие", "ая", "яя", "ое", "ее", "ый", "ий", "ой",
)


def _stem_key(word: str) -> str:
    """Грубая основа слова: нижний регистр, ё→е, отсечение окончания.

    Полноценный стеммер не нужен: отсечения окончания достаточно, чтобы
    «пробежки» и «пробежка» дали общий ключ «пробе».

    Args:
        word: исходное слово.

    Returns:
        Ключ для сравнения факта с текстом заметок.
    """
    normalized = word.lower().replace("ё", "е")
    for ending in _WORD_ENDINGS:
        if normalized.endswith(ending) and len(normalized) - len(ending) >= 3:
            normalized = normalized[: -len(ending)]
            break
    return normalized[:5]


def _is_topic_word(word: str) -> bool:
    """Является ли слово фактом-сущностью (темой), а не глаголом/связкой."""
    lowered = word.lower().replace("ё", "е")
    if len(lowered) < 4 or lowered in _SERVICE_WORDS:
        return False
    if any(lowered.endswith(v) for v in _VERB_ENDINGS):
        return False
    return not any(lowered.endswith(v) for v in _FINITE_ENDINGS)


def _negated_topics(text: str) -> list[str]:
    """Слова-темы в области действия отрицания.

    Именно они выражают отменяемый факт: в «утренние пробежки не нужны»
    факт — «пробежки». Между отрицанием и темой допускаются только
    служебные слова, поэтому команды вида «не забудь про дедлайн» и
    «не удаляй заметку» не считаются отменой факта.

    Args:
        text: текст сообщения пользователя.

    Returns:
        Список слов-тем при отрицании; существительные идут раньше
        прилагательных, чтобы причина противоречия была точнее.
    """
    tokens = [m.group(0) for m in _WORD_TOKEN.finditer(text)]
    if not tokens:
        return []
    negations = [i for i, token in enumerate(tokens) if _TOPIC_NEGATION.fullmatch(token)]
    if not negations:
        return []
    negated: list[str] = []
    for index, token in enumerate(tokens):
        if not _is_topic_word(token):
            continue
        for neg_index in negations:
            low, high = sorted((index, neg_index))
            between = tokens[low + 1:high]
            if all(word.lower().replace("ё", "е") in _SERVICE_WORDS for word in between):
                if token not in negated:
                    negated.append(token)
                break

    def _is_adjective(word: str) -> bool:
        return any(word.lower().endswith(end) for end in _ADJ_ENDINGS)

    # Существительные — вперёд: «пробежки» важнее, чем «утренние»
    return sorted(negated, key=_is_adjective)


def _notes_text_and_stems() -> tuple[str, set[str]]:
    """Прочитать заметки: сырой текст и множество основ их слов.

    Returns:
        (all_text, stems) — текст из title+summary и основы его слов.
    """
    init_schema(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute(
            "SELECT title, summary FROM notes"
        ).fetchall()
    finally:
        con.close()

    # title и summary обе входят в текст сравнения
    all_text = " ".join(f"{t} {s}" for t, s in rows if t or s)
    stems = {
        _stem_key(word)
        for word in _WORD_TOKEN.findall(all_text)
    }
    return all_text, stems


def _extract_facts(text: str) -> dict:
    """Извлечь факты из текста ответа."""
    facts = {k: p.findall(text) for k, p in _FACT_PATTERNS.items()}
    # Фильтруем стоп-лист из имён
    facts["name"] = [w for w in facts.get("name", []) if w not in _NAME_STOPLIST]
    return facts


def _check_facts_against_notes(facts: dict) -> list[str]:
    """Проверить извлечённые факты против заметок.

    Возвращает список «не найденных фактов» вида ["date:12.01.2026", "name:Иван"].
    """
    init_schema(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute(
            "SELECT title, summary FROM notes"
        ).fetchall()
    finally:
        con.close()

    all_text = " ".join(f"{t} {s}" for t, s in rows if t or s)

    missing: list[str] = []
    for kind, items in facts.items():
        for item in items:
            if item not in all_text:
                missing.append(f"{kind}:{item}")
    return missing


def _check_facts_for_contradiction(text: str, facts: dict) -> str | None:
    """Проверяет, противоречат ли факты сообщения заметкам.

    Противоречие: сообщение содержит отрицание + факт, который есть в заметках.
    Например: заметка «Встреча с Иваном», сообщение «Иван не будет на встрече».

    Возвращает строку с описанием противоречия или None.
    """
    # Паттерны отрицания / отмены
    negation_patterns = re.compile(
        r"\b(не |ни |отказал(ся|сь|ись)|отменя(ет|ю|л|ла|лась)|без |нет |отсутству|не будет|не прийдёт|не пойдёт|не хочу|не могу|не нуж(ен|на|но|ны))\b",
        re.IGNORECASE,
    )

    if not negation_patterns.search(text):
        return None  # нет отрицания — противоречия быть не может

    all_text, notes_stems = _notes_text_and_stems()
    all_text_lower = all_text.lower().replace("ё", "е")

    # Факт, который ЕСТЬ в заметках и одновременно отрицается в сообщении — противоречие
    for kind, items in facts.items():
        for item in items:
            if item in all_text:
                return f"противоречит заметке: {kind}:{item}"

    # Сущности при отрицании: «утренние пробежки не нужны».
    # Сравнение идёт по основам слов, поэтому падеж и число не мешают:
    # «пробежки» находит заметку «Привычка: утренняя пробежка».
    for topic in _negated_topics(text):
        if _stem_key(topic) in notes_stems or topic.lower().replace("ё", "е") in all_text_lower:
            return f"противоречит заметке: topic:{topic}"

    return None


# --- Guards ---


def guard_rerun(response: str) -> GuardResult:
    """Проверка: если LLM вернул пустой ответ или ответ без ответной части —
    один повторный запрос (не больше).

    Args:
        response: ответ LLM (строка).

    Returns:
        GuardResult: (False, "пустой ответ, требуется повторный запрос")
                     если ответ пуст/без ответа;
                     (True, "ok") если ответ валиден.
    """
    if not response or not response.strip():
        return GuardResult(False, "пустой ответ, требуется повторный запрос")

    if response.strip() in _EMPTY_MARKERS:
        return GuardResult(False, "пустой ответ, требуется повторный запрос")

    # Ответ без ответной части: только вопросы, многоточия, прочая «вода»
    # без содержательного ответа
    stripped = response.strip()
    if re.match(r"^[\?\.\-\?\u2026]+$", stripped):
        return GuardResult(False, "ответ без ответной части, требуется повторный запрос")

    return GuardResult(True, "ok")


def guard_facts(response: str) -> GuardResult:
    """Проверяет, противоречат ли факты сообщения заметкам.

    Если факты не найдены в заметках — проходит (новая информация).
    Если факты противоречат заметкам — проваливается.
    Вопросы, просьбы, команды без фактов — всегда проходят.

    Args:
        response: текст сообщения.

    Returns:
        GuardResult: (False, "противоречит заметке: ...")
                      если факт сообщения отрицается и при этом есть в заметках;
                      (True, "ok") если противоречий нет.
    """
    facts = _extract_facts(response)

    # Проверяем на противоречия с заметками всегда: отрицаемая сущность
    # («утренние пробежки не нужны») не обязана попадать в date/name/amount,
    # поэтому ранний выход «нет фактов → pass» здесь недопустим.
    contradiction = _check_facts_for_contradiction(response, facts)

    if contradiction:
        return GuardResult(False, contradiction)

    # Факты не найдены в заметках — это не противоречие, а новая информация
    return GuardResult(True, "ok")


def run_guards(response: str) -> dict:
    """Обёртка: вызывает guard_rerun и guard_facts, возвращает единый dict.

    Args:
        response: ответ LLM (строка).

    Returns:
        {"rerun": {"passed": bool, "reason": str},
         "facts": {"passed": bool, "reason": str},
         "all_passed": bool,
         "reason": str}
    """
    rerun_result = guard_rerun(response)
    facts_result = guard_facts(response)
    any_failed = not rerun_result.passed or not facts_result.passed
    # Причина провала — первый не прошедший guard
    reason = ""
    if any_failed:
        if not rerun_result.passed:
            reason = rerun_result.reason
        else:
            reason = facts_result.reason
    return {
        "rerun": {"passed": rerun_result.passed, "reason": rerun_result.reason},
        "facts": {"passed": facts_result.passed, "reason": facts_result.reason},
        "all_passed": not any_failed,
        "reason": reason,
    }
