"""Eval: прогоняет test_dialogs.json через Assistant и собирает отчёт по классификатору."""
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

    passed = []
    failed = []
    skipped_fallback = []
    slow = []
    skipped_extract = []
    errors = []
    tp = tn = fp = fn = 0

    for d in data["dialogs"]:
        did = d["id"]
        expect = d.get("expect", {})
        try:
            res = assistant.answer(d["user_text"])
        except Exception as e:  # noqa: BLE001
            failed.append((did, f"исключение: {e}"))
            continue

        if res["source"] == "fallback":
            skipped_fallback.append(did)
            continue

        if res["ttft"] > LATENCY_LIMIT:
            slow.append((did, res["ttft"]))

        if expect.get("should_extract") is not None:
            ex = assistant.extract_note(d["user_text"])
            se = ex.get("should_extract")

            if "error" in ex or "raw" in ex:
                skipped_extract.append((did, ex))
                continue

            if not isinstance(se, bool):
                skipped_extract.append((did, ex))
                continue

            got = se
            if got is not expect["should_extract"]:
                kind = "FN" if expect["should_extract"] else "FP"
                fn += 1 if expect["should_extract"] else 0
                fp += 1 if not expect["should_extract"] else 0
                errors.append((did, kind, expect["should_extract"], got, ex))
            else:
                if expect["should_extract"]:
                    tp += 1
                else:
                    tn += 1
                passed.append((did, res["ttft"]))
        else:
            passed.append((did, res["ttft"]))

    total = tp + tn + fp + fn
    print("\n=== Отчёт классификатора ===")
    print(f"TP={tp} TN={tn} FP={fp} FN={fn}")
    print(f"total={total}, passed={tp+tn}, точность={((tp+tn)/total) if total else 0:.2f}")
    print(f"skipped_fallback: {len(skipped_fallback)} (id: {skipped_fallback})")
    print(f"slow: {len(slow)} (id: {[d for d, _ in slow]})")
    print(f"skipped_extract: {len(skipped_extract)} (id: {[d for d, _ in skipped_extract]})")
    if errors:
        print("ошибки классификации:")
        for did, kind, exp, got, raw in errors:
            print(f"  [ERR] id={did}: {kind}, ожидал={exp}, получил={got}")
    for did, ttft in passed:
        print(f"  [ OK ] id={did}: {ttft:.2f}s")
    print("ВНИМАНИЕ: проверяется только should_extract; note/habits/tags не проверяются.")
    if skipped_fallback:
        print("ВНИМАНИЕ: eval не засчитан — есть skipped_fallback.")
    if skipped_fallback or skipped_extract:
        print("ВНИМАНИЕ: есть пропущенные (fallback/extract) — eval не засчитан.")
        sys.exit(2)
    if total == 0:
        print("классификатор не проверен")
        sys.exit(2)
    if errors or failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
