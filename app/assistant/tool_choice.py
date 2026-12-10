"""The tool-choice test set: 30 questions, each labeled with the tools it needs.

Used three times in Project 4: here (step 4) to check the tools are chosen well, in the Trace UI
step for the baseline numbers, and in the Hybrid router step to compare against.

A case is right when the agent used exactly the expected set of tools (order and repeats ignored).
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


def is_right(case: Case, used: set[str]) -> bool:
    return used == set(case.expected)


@dataclass
class Row:
    case: Case
    used: set[str]
    right: bool
    seconds: float
    model_calls: int
    stop_reason: str


def run_case(case: Case) -> Row:
    started = time.monotonic()
    try:
        result = run_agent(case.question)
    except Exception as error:  # step 5 turns tool errors into results; until then, count them here
        return Row(case, {f"error: {type(error).__name__}"}, False, time.monotonic() - started, 0, "error")
    used = tools_used(result)
    return Row(case, used, is_right(case, used), time.monotonic() - started, result.model_calls, result.stop_reason)


def main() -> None:
    rows = []
    for case in load_cases():
        row = run_case(case)
        rows.append(row)
        mark = "OK  " if row.right else "MISS"
        print(
            f"{mark} {case.id:9} expected {sorted(case.expected)!s:28} got {sorted(row.used)!s:28} "
            f"{row.seconds:5.1f}s {row.model_calls} calls {row.stop_reason}"
        )
    right = sum(row.right for row in rows)
    print(f"\nRight tools: {right}/{len(rows)} ({100 * right / len(rows):.0f}%)")
    print(f"Average seconds: {sum(row.seconds for row in rows) / len(rows):.1f}")
    print(f"Average model calls: {sum(row.model_calls for row in rows) / len(rows):.1f}")
    for kind in ("none", "calc", "search", "ask", "multi"):
        group = [row for row in rows if row.case.id.startswith(kind + "-")]
        print(f"  {kind:7} {sum(row.right for row in group)}/{len(group)}")
    print("\n" + json.dumps({"right": right, "total": len(rows)}))


if __name__ == "__main__":
    main()
