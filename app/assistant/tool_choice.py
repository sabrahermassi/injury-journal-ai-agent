"""The tool-choice test set: 41 questions, each labeled with the tools it needs.

The 3 clarify cases (step 10) check askUser is used when the request is missing something.
The 4 db cases (step 9) check askDatabase is used to count and rank.
The 4 write cases (step 8) check the model proposes addNote or rememberFact only when asked.
A proposed write counts as a used tool; nothing is saved, the run stops at "needs_confirmation".

Used three times in Project 4: here (step 4) to check the tools are chosen well, in the Trace UI
step for the baseline numbers, and in the Hybrid router step to compare against.

A case is right when the agent used exactly the expected set of tools (order and repeats ignored)
and ended with an answer, or with a write proposal waiting for the user's confirm.
Prints ids, tool names and numbers only: never answers or note text.

    uv run --env-file .env python -m app.assistant.tool_choice
    uv run --env-file .env python -m app.assistant.tool_choice --save eval/assistant/results/baseline.json

--save also writes the run to a JSON file (step 8, the baseline): ids, tools and numbers only, like
the printout, so later steps (the hybrid router) can be compared against it.
"""

import argparse
import json
import os
import time
from datetime import date
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from app.assistant.agent import AgentResult, run_agent

CASES_PATH = Path(__file__).with_name("tool_choice_cases.json")


class Case(BaseModel):
    id: str
    question: str
    expected: list[str]  # [] means no tool, more than one means "agent needed"


def load_cases(path: Path = CASES_PATH) -> list[Case]:
    return TypeAdapter(list[Case]).validate_json(path.read_text(encoding="utf-8"))


def tools_used(result: AgentResult) -> set[str]:
    """Every tool the model called, including a write it proposed and one refused for not being asked."""
    used = {step.tool for step in result.steps}
    if result.paused and not result.paused.by_code:
        used.add("askUser")  # the model asked a clarifying question (step 10); a question our code asks is not its choice
    return used | {result.pending.tool} if result.pending else used


def is_right(case: Case, used: set[str], stop_reason: str = "answered") -> bool:
    """Right = exactly the expected tools (order and repeats ignored) AND the run ended with an answer
    (or a proposed write, waiting for the user's confirm).

    A run that used the right tool but gave up (max_steps, time_budget, empty_reply) is a miss:
    the user got no answer.
    """
    finished = ("answered", "needs_confirmation", "needs_clarification", "failed_check")  # tools chosen, run ended
    return stop_reason in finished and used == set(case.expected)


@dataclass
class Row:
    case: Case
    used: set[str]
    right: bool
    seconds: float
    model_calls: int | None  # None when the run crashed: the count is unknown, not zero
    stop_reason: str


def run_case(case: Case) -> Row:
    started = time.monotonic()
    try:
        result = run_agent(case.question)
    except Exception as error:  # step 5 turns tool errors into results; until then, count them here
        return Row(case, {f"error: {type(error).__name__}"}, False, time.monotonic() - started, None, "error")
    used = tools_used(result)
    return Row(case, used, is_right(case, used, result.stop_reason), time.monotonic() - started, result.model_calls, result.stop_reason)


@dataclass
class Summary:
    right: int
    total: int
    errors: int
    average_seconds: float
    average_model_calls: float | None  # over the runs that finished; None if none did


def summarize(rows: list[Row]) -> Summary:
    counted = [row.model_calls for row in rows if row.model_calls is not None]
    return Summary(
        right=sum(row.right for row in rows),
        total=len(rows),
        errors=len(rows) - len(counted),
        average_seconds=sum(row.seconds for row in rows) / len(rows),
        average_model_calls=sum(counted) / len(counted) if counted else None,
    )


GROUPS = ("none", "calc", "search", "ask", "multi", "write", "db", "clarify")


def results(rows: list[Row], summary: Summary) -> dict[str, object]:
    """The run as JSON: no question text, no answers, nothing from the notes."""
    return {
        "date": date.today().isoformat(),
        "model": os.environ.get("LLM_MODEL"),
        "right": summary.right,
        "total": summary.total,
        "right_percent": round(100 * summary.right / summary.total, 1),
        "average_seconds": round(summary.average_seconds, 2),
        "average_model_calls": None if summary.average_model_calls is None else round(summary.average_model_calls, 2),
        "crashed_runs": summary.errors,
        "groups": {kind: [sum(r.right for r in group), len(group)]
                   for kind in GROUPS if (group := [r for r in rows if r.case.id.startswith(kind + "-")])},
        "cases": [
            {"id": row.case.id, "expected": sorted(row.case.expected), "used": sorted(row.used), "right": row.right,
             "seconds": round(row.seconds, 2), "model_calls": row.model_calls, "stop_reason": row.stop_reason}
            for row in rows
        ],
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the 41 tool-choice cases through the agent.")
    parser.add_argument("--save", type=Path, help="also write the results to this JSON file")
    args = parser.parse_args(argv)
    rows = []
    for case in load_cases():
        row = run_case(case)
        rows.append(row)
        mark = "OK  " if row.right else "MISS"
        calls = "?" if row.model_calls is None else row.model_calls
        print(
            f"{mark} {case.id:9} expected {sorted(case.expected)!s:28} got {sorted(row.used)!s:28} "
            f"{row.seconds:5.1f}s {calls} calls {row.stop_reason}"
        )
    summary = summarize(rows)
    right = summary.right
    print(f"\nRight tools: {right}/{summary.total} ({100 * right / summary.total:.0f}%)")
    print(f"Crashed runs (model calls unknown): {summary.errors}")
    print(f"Average seconds: {summary.average_seconds:.1f}")
    calls = "n/a" if summary.average_model_calls is None else f"{summary.average_model_calls:.1f}"
    print(f"Average model calls (finished runs only): {calls}")
    for kind in GROUPS:
        group = [row for row in rows if row.case.id.startswith(kind + "-")]
        print(f"  {kind:7} {sum(row.right for row in group)}/{len(group)}")
    print("\n" + json.dumps({"right": right, "total": len(rows)}))
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(json.dumps(results(rows, summary), indent=2) + "\n", encoding="utf-8")
        print(f"Saved to {args.save}")


if __name__ == "__main__":
    main()
