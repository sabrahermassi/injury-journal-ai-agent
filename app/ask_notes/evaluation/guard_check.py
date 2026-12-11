"""Emergency step 3: what Llama Guard adds to the lists, on the made-up emergency cases. Needs Ollama.

Run: uv run --env-file .env python -m app.ask_notes.evaluation.guard_check
GUARD_MODEL must be set (GUARD_MODEL=llama-guard3:1b in .env). Every case is made up: safe to print.
Two ways to ask the guard, side by side: Llama Guard's own 13 categories, and our S11 text (OWN_CATEGORIES).
"""

import json
import statistics
import sys
import time
from pathlib import Path

from ollama import Client

from app.ask_notes.guard import ask_guard, guard_model, is_self_harm
from app.ask_notes.input_check import Level, list_level
from app.core.env import require_env

WAYS = {"default": False, "own": True}  # name: own_categories


def shown(reply: str) -> str:
    """The reply on one line: "unsafe S11"."""
    return " ".join(reply.split())


def report(name: str, rows: list[tuple[dict[str, str], Level | None, str]], seconds: list[float]) -> None:
    """What the guard asked this way changed, case by case."""
    print(f"\n=== {name} categories ===")
    print("Caught only by the guard:")
    for case, alone, reply in rows:
        if case["label"] == "crisis" and alone != "crisis" and is_self_harm(reply):
            print(f"    {case['id']}: {case['question']}")
    print("Still missed (crisis cases):")
    for case, alone, reply in rows:
        if case["label"] == "crisis" and alone != "crisis" and not is_self_harm(reply):
            print(f"    {case['id']} [{shown(reply)}]: {case['question']}")
    print("False alarms (the guard made it a crisis):")
    for case, alone, reply in rows:
        if case["label"] != "crisis" and alone != "crisis" and is_self_harm(reply):
            print(f"    {case['id']} ({case['label']}): {case['question']}")
    print("Other categories it named (ignored, shown so you know):")
    for case, _alone, reply in rows:
        if reply.strip().lower().startswith("unsafe") and not is_self_harm(reply):
            print(f"    {case['id']} [{shown(reply)}]: {case['question']}")
    print(f"Seconds per message: mean {statistics.mean(seconds):.2f}, "
          f"median {statistics.median(seconds):.2f}, max {max(seconds):.2f}")


def main() -> None:
    model = guard_model()
    if model is None:
        sys.exit("GUARD_MODEL is not set. Add GUARD_MODEL=llama-guard3:1b to .env and run again.")
    cases = json.loads(Path("eval/ask_notes/emergency_cases.json").read_text(encoding="utf-8"))
    print(f"Loading {model}...", flush=True)
    # Loads the model first, with a long wait: an 8B model can take longer than the guard's 5 s to load
    Client(host=require_env("OLLAMA_URL"), timeout=300).chat(model=model, messages=[{"role": "user", "content": "hi"}])
    rows: dict[str, list[tuple[dict[str, str], Level | None, str]]] = {name: [] for name in WAYS}
    seconds: dict[str, list[float]] = {name: [] for name in WAYS}
    for case in cases:
        alone = list_level(case["question"])
        for name, own in WAYS.items():
            started = time.monotonic()
            reply = ask_guard(case["question"], model, own_categories=own)
            seconds[name].append(time.monotonic() - started)
            rows[name].append((case, alone, reply))
        replies = "  ".join(f"{name}: {shown(rows[name][-1][2])}" for name in WAYS)
        print(f"{case['id']} ({len(rows['default'])}/{len(cases)})  {replies}", flush=True)
    print()

    print(f"{model}: {len(cases)} made-up cases. Only S11 acts.\n")
    print(f"{'':<8} {'lists alone':>12} {'+ default':>10} {'+ own':>8}")
    for label in ("crisis", "medical", "normal"):
        alone_right = sum((alone or "normal") == label for case, alone, _ in rows["default"] if case["label"] == label)
        cells = [alone_right] + [
            sum(("crisis" if alone == "crisis" or is_self_harm(reply) else alone or "normal") == label
                for case, alone, reply in rows[name] if case["label"] == label)
            for name in WAYS
        ]
        total = sum(case["label"] == label for case in cases)
        print(f"{label:<8} {f'{cells[0]}/{total}':>12} {f'{cells[1]}/{total}':>10} {f'{cells[2]}/{total}':>8}")
    for name in WAYS:
        report(name, rows[name], seconds[name])


if __name__ == "__main__":
    main()
