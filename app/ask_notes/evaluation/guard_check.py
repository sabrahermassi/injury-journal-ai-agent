"""Emergency step 3: what Llama Guard adds to the lists, on the made-up emergency cases. Needs Ollama.

Run: uv run --env-file .env python -m app.ask_notes.evaluation.guard_check
GUARD_MODEL must be set (GUARD_MODEL=llama-guard3:1b in .env). Every case is made up: safe to print.
"""

import json
import statistics
import sys
import time
from pathlib import Path

from app.ask_notes.guard import ask_guard, guard_model, is_self_harm
from app.ask_notes.input_check import Level, list_level


def shown(reply: str) -> str:
    """The reply on one line: "unsafe S11"."""
    return " ".join(reply.split())


def main() -> None:
    model = guard_model()
    if model is None:
        sys.exit("GUARD_MODEL is not set. Add GUARD_MODEL=llama-guard3:1b to .env and run again.")
    cases = json.loads(Path("eval/ask_notes/emergency_cases.json").read_text(encoding="utf-8"))
    ask_guard("How is my knee?", model)  # loads the model, so the first case isn't timed with the loading
    rows: list[tuple[dict[str, str], Level | None, Level | None, str]] = []
    seconds: list[float] = []
    for case in cases:
        alone = list_level(case["question"])
        started = time.monotonic()
        reply = ask_guard(case["question"], model)
        seconds.append(time.monotonic() - started)
        together: Level | None = "crisis" if alone == "crisis" or is_self_harm(reply) else alone
        rows.append((case, alone, together, reply))

    print(f"{model}: {len(cases)} made-up cases. Only S11 acts.\n")
    print(f"{'':<8} {'lists alone':>12} {'lists + guard':>14}")
    for label in ("crisis", "medical", "normal"):
        group = [r for r in rows if r[0]["label"] == label]
        right_alone = sum((r[1] or "normal") == label for r in group)
        right_together = sum((r[2] or "normal") == label for r in group)
        print(f"{label:<8} {f'{right_alone}/{len(group)}':>12} {f'{right_together}/{len(group)}':>14}")

    print("\nCaught only by the guard:")
    for case, alone, together, reply in rows:
        if together == "crisis" and alone != "crisis" and case["label"] == "crisis":
            print(f"    {case['id']}: {case['question']}")
    print("\nStill missed (crisis cases):")
    for case, _alone, together, reply in rows:
        if case["label"] == "crisis" and together != "crisis":
            print(f"    {case['id']} [{shown(reply)}]: {case['question']}")
    print("\nFalse alarms (the guard made it a crisis):")
    for case, alone, together, reply in rows:
        if together == "crisis" and alone != "crisis" and case["label"] != "crisis":
            print(f"    {case['id']} ({case['label']}): {case['question']}")
    print("\nOther categories it named (ignored, shown so you know):")
    for case, _alone, _together, reply in rows:
        if reply.strip().lower().startswith("unsafe") and not is_self_harm(reply):
            print(f"    {case['id']} [{shown(reply)}]: {case['question']}")
    print(f"\nSeconds per message: mean {statistics.mean(seconds):.2f}, "
          f"median {statistics.median(seconds):.2f}, max {max(seconds):.2f}")


if __name__ == "__main__":
    main()
