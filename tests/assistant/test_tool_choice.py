"""The tool-choice test set is well formed, and the scoring is right. The real run needs Ollama."""

from collections import Counter

from app.assistant.agent import AgentResult, ToolStep
from app.assistant.tool_choice import Case, is_right, load_cases, tools_used
from app.assistant.tools import default_registry


def test_thirty_cases_with_unique_ids() -> None:
    cases = load_cases()
    assert len(cases) == 30
    assert len({case.id for case in cases}) == 30


def test_every_expected_tool_exists() -> None:
    names = set(default_registry().names())
    assert all(set(case.expected) <= names for case in load_cases())


def test_cases_need_none_one_or_several_tools() -> None:
    kinds = Counter(case.id.split("-")[0] for case in load_cases())
    assert kinds == {"none": 5, "calc": 6, "search": 7, "ask": 7, "multi": 5}
    assert all(len(case.expected) >= 2 for case in load_cases() if case.id.startswith("multi-"))
    assert all(case.expected == [] for case in load_cases() if case.id.startswith("none-"))


def step(tool: str) -> ToolStep:
    return ToolStep(tool=tool, arguments={}, result="", status="ran", seconds=0.0)


def test_right_means_exactly_the_expected_set_of_tools() -> None:
    case = Case(id="multi-x", question="q", expected=["searchNotes", "askNotes"])
    result = AgentResult(answer="", stop_reason="answered", model_calls=3, steps=[step("askNotes"), step("searchNotes"), step("askNotes")])
    assert tools_used(result) == {"searchNotes", "askNotes"}
    assert is_right(case, tools_used(result))  # order and repeats do not matter
    assert not is_right(case, {"searchNotes"})  # one missing
    assert not is_right(case, {"searchNotes", "askNotes", "calculator"})  # one extra
    assert is_right(Case(id="none-x", question="hi", expected=[]), set())
