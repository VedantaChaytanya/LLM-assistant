"""аннер: прогоняет test_dialogs.json через Assistant и собирает отчёт."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from assistant import Assistant  # noqa: E402

DATA = Path(__file__).parent / "test_dialogs.json"
LATENCY_LIMIT = 35.0


def main():
    data = json.loads(DATA.read_text(encoding="utf-8-sig"))
    assistant = Assistant(model="qwen-fast", timeout=120)

    passed, failed = [], []

    for d in data["dialogs"]:
        did = d["id"]
        expect = d.get("expect", {})
        try:
            res = assistant.answer(d["user_text"])
        except Exception as e:  # noqa: BLE001
            failed.append((did, f"исключение: {e}"))
            continue

        if res["source"] == "fallback":
            failed.append((did, "fallback: Ollama не ответила"))
            continue
        if res["ttft"] > LATENCY_LIMIT:
            failed.append((did, f"медленно: {res['ttft']:.1f}s"))
            continue

        if expect.get("should_extract") is not None:
            ex = assistant.extract_note(d["user_text"])
            got = ex.get("should_extract")
            if got is not expect["should_extract"]:
                failed.append((did, f"extract: ожидал {expect['should_extract']}, получил {got} ({ex})"))
                continue

        passed.append((did, res["ttft"]))

    print("\n=== тчёт ===")
    print(f"пройдено: {len(passed)}, упало: {len(failed)}")
    for did, msg in failed:
        print(f"  [FAIL] id={did}: {msg}")
    for did, ttft in passed:
        print(f"  [ OK ] id={did}: {ttft:.2f}s")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
