"""Офлайн-тест целостности eval-набора test_dialogs.json."""
import json
from pathlib import Path

DATA = Path(__file__).parent / "test_dialogs.json"
BAD_STARTS = ("оманда", "ривет", "оставил", "аметил", "авёл", "обавил", "еня")


def _load():
    data = json.loads(DATA.read_text(encoding="utf-8-sig"))
    return data["dialogs"]


def test_dataset_has_15_dialogs():
    dialogs = _load()
    assert len(dialogs) == 15


def test_unique_ids_1_to_15():
    dialogs = _load()
    ids = [d["id"] for d in dialogs]
    assert set(ids) == set(range(1, 16))


def test_no_leading_whitespace():
    dialogs = _load()
    for d in dialogs:
        assert d["user_text"] == d["user_text"].lstrip(), f"id={d['id']}: ведущий пробел"


def test_no_truncated_starts():
    dialogs = _load()
    texts = [d["user_text"] for d in dialogs]
    assert not any(t.startswith(bad) for t in texts for bad in BAD_STARTS), \
        f"Обнаружены обрезанные начала: {[t[:10] for t in texts if any(t.startswith(b) for b in BAD_STARTS)]}"


def test_expect_should_extract_is_bool():
    dialogs = _load()
    for d in dialogs:
        se = d.get("expect", {}).get("should_extract")
        assert isinstance(se, bool), f"id={d['id']}: should_extract={se!r} не bool"


def test_expect_is_dict():
    dialogs = _load()
    for d in dialogs:
        exp = d.get("expect")
        assert isinstance(exp, dict), f"id={d['id']}: expect={exp!r} не dict"
