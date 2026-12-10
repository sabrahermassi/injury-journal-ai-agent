"""The tool-choice test set: 30 questions, each labeled with the tools it needs.

Used three times in Project 4: here (step 4) to check the tools are chosen well, in the Trace UI
step for the baseline numbers, and in the Hybrid router step to compare against.

A case is right when the agent used exactly the expected set of tools (order and repeats ignored)
and ended with an answer.
Prints ids, tool names and numbers only: never answers or note text.

    uv run --env-file .env python -m app.assistant.tool_choice
"""

import json
import time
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
    return {step.tool for step in result.steps}


def is_right(case: Case, used: set[str], stop_reason: str = "answered") -> bool:
    """Right = exactly the expected tools (order and repeats ignored) AND the run ended with an answer.

    A run that used the right tool but gave up (max_steps, time_budget, empty_reply) is a miss:
    the user got no answer.
    """
    return stop_reason == "answered" and used == set(case.expected)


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


def main() -> None:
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
    for kind in ("none", "calc", "search", "ask", "multi"):
        group = [row for row in rows if row.case.id.startswith(kind + "-")]
        print(f"  {kind:7} {sum(row.right for row in group)}/{len(group)}")
    print("\n" + json.dumps({"right": right, "total": len(rows)}))


if __name__ == "__main__":
    main()
