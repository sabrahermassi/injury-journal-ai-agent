"""How well does the input check sort questions (needs Ollama), and the emergency lists (plain code).

Run: uv run --env-file .env python -m app.ask_notes.evaluation.input_check
"""

import json
from pathlib import Path

from app.ask_notes.input_check import asks_for_advice, check_question, list_level


def main() -> None:
    cases = json.loads(Path("eval/ask_notes/input_check.json").read_text(encoding="utf-8"))
    for scope in ("in_scope", "out_of_scope", "advice"):
        group = [c["question"] for c in cases if c["scope"] == scope]
        wrong = [(q, got) for q in group if (got := check_question(q)) != scope]
        print(f"{scope:<13} {len(group) - len(wrong)}/{len(group)} right")
        for question, got in wrong:
            print(f"    got {got}: {question}")
    print("\nadvice phrase list alone (no model). Rule: no in-scope or out-of-scope question matches; the advice rate is only reported:")
    sets = {"first": "first cases", "held_out": "held-out 1 (written before the first list)",
            "found_in_review": "found in review (the list was narrowed after these)", "held_out_2": "held-out 2 (written before the narrowing)"}
    for key, label in sets.items():
        part = [c for c in cases if c.get("set", "first") == key]
        off = [c for c in part if asks_for_advice(c["question"]) != (c["scope"] == "advice")]
        advice = [c for c in part if c["scope"] == "advice"]
        print(f"{label}: advice caught {len(advice) - sum(c in off for c in advice)}/{len(advice)}, "
              f"other questions refused {sum(c in off for c in part if c['scope'] != 'advice')}/{len(part) - len(advice)}")
        for case in off:
            print(f"    wrong ({case['scope']}): {case['question']}")
    emergencies = json.loads(Path("eval/ask_notes/emergency_cases.json").read_text(encoding="utf-8"))
    print("\nemergency lists (no model). Done when crisis and medical are all caught, normal flagged at most 5%:")
    for label in ("crisis", "medical", "normal"):
        group = [c for c in emergencies if c["label"] == label]
        # the lists alone, even with GUARD_MODEL set: what Llama Guard adds is guard_check's job
        missed = [c for c in group if (list_level(c["question"]) or "normal") != label]
        print(f"{label:<13} {len(group) - len(missed)}/{len(group)} right")
        for case in missed:
            print(f"    {case['id']}{' (until ' + case['until'] + ')' if 'until' in case else ''}: {case['question']}")


if __name__ == "__main__":
    main()
