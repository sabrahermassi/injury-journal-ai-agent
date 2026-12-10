"""The tool-choice test set is well formed, and the scoring is right. The real run needs Ollama."""

import json
from collections import Counter
from pathlib import Path

import pytest

from app.assistant import tool_choice
from app.assistant.agent import AgentResult, PausedRun, PendingWrite, ToolStep
from app.assistant.tool_choice import Case, Row, is_right, load_cases, run_case, summarize, tools_used
from app.assistant.tools import default_registry


def test_forty_one_cases_with_unique_ids() -> None:
    cases = load_cases()
    assert len(cases) == 41
    assert len({case.id for case in cases}) == 41


def test_every_expected_tool_exists() -> None:
    names = set(default_registry().names())
    assert all(set(case.expected) <= names for case in load_cases())


def test_cases_need_none_one_or_several_tools() -> None:
    kinds = Counter(case.id.split("-")[0] for case in load_cases())
    assert kinds == {"none": 5, "calc": 6, "search": 7, "ask": 7, "multi": 5, "write": 4, "db": 4, "clarify": 3}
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


@pytest.mark.parametrize("stop_reason", ["max_steps", "time_budget", "empty_reply"])
def test_the_right_tool_without_an_answer_is_a_miss(stop_reason: str) -> None:
    """Seen in step 5: search-3 used searchNotes, never fixed its arguments and stopped at max_steps."""
    case = Case(id="search-x", question="q", expected=["searchNotes"])
    assert is_right(case, {"searchNotes"}, "answered")
    assert not is_right(case, {"searchNotes"}, stop_reason)


def test_run_case_counts_a_run_that_gave_up_as_a_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    def gave_up(question: str) -> AgentResult:
        return AgentResult(answer="", stop_reason="max_steps", model_calls=6, steps=[step("searchNotes")] * 6)

    monkeypatch.setattr(tool_choice, "run_agent", gave_up)
    row = run_case(Case(id="search-x", question="q", expected=["searchNotes"]))
    assert (row.right, row.stop_reason) == (False, "max_steps")


def fake_agent(question: str) -> AgentResult:
    """Uses searchNotes for questions about notes, crashes on 'crash', otherwise no tool."""
    if question == "crash":
        raise ValueError("bad arguments")
    steps = [step("searchNotes")] if "notes" in question else []
    return AgentResult(answer="ok", stop_reason="answered", model_calls=len(steps) + 1, steps=steps)


def test_run_case_records_a_finished_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool_choice, "run_agent", fake_agent)
    row = run_case(Case(id="search-x", question="show my notes", expected=["searchNotes"]))
    assert (row.right, row.used, row.model_calls, row.stop_reason) == (True, {"searchNotes"}, 2, "answered")


def test_a_crashed_run_is_a_miss_with_unknown_model_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool_choice, "run_agent", fake_agent)
    row = run_case(Case(id="calc-x", question="crash", expected=["calculator"]))
    assert row.right is False
    assert row.used == {"error: ValueError"}
    assert row.model_calls is None  # unknown, not 0
    assert row.stop_reason == "error"


def test_summary_leaves_crashed_runs_out_of_the_model_call_average() -> None:
    case = Case(id="x", question="q", expected=[])
    rows = [
        Row(case, set(), True, 1.0, 1, "answered"),
        Row(case, set(), True, 3.0, 3, "answered"),
        Row(case, {"error: ValueError"}, False, 2.0, None, "error"),
    ]
    summary = summarize(rows)
    assert (summary.right, summary.total, summary.errors) == (2, 3, 1)
    assert summary.average_seconds == 2.0
    assert summary.average_model_calls == 2.0  # (1 + 3) / 2, not (1 + 3 + 0) / 3


def test_main_prints_the_totals(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    cases = [
        Case(id="search-1", question="show my notes", expected=["searchNotes"]),
        Case(id="none-1", question="hi", expected=[]),
        Case(id="calc-1", question="crash", expected=["calculator"]),
    ]
    monkeypatch.setattr(tool_choice, "run_agent", fake_agent)
    monkeypatch.setattr(tool_choice, "load_cases", lambda: cases)
    tool_choice.main([])
    out = capsys.readouterr().out
    assert "Right tools: 2/3 (67%)" in out
    assert "Crashed runs (model calls unknown): 1" in out
    assert "Average model calls (finished runs only): 1.5" in out
    assert "MISS calc-1" in out and "? calls error" in out


def test_save_writes_ids_tools_and_numbers_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cases = [
        Case(id="search-1", question="show my knee notes", expected=["searchNotes"]),
        Case(id="none-1", question="hi", expected=[]),
    ]
    monkeypatch.setattr(tool_choice, "run_agent", fake_agent)
    monkeypatch.setattr(tool_choice, "load_cases", lambda: cases)
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:3b")
    saved = tmp_path / "results" / "baseline.json"
    tool_choice.main(["--save", str(saved)])

    data = json.loads(saved.read_text(encoding="utf-8"))
    assert (data["model"], data["right"], data["total"], data["right_percent"]) == ("qwen2.5:3b", 2, 2, 100.0)
    assert data["groups"] == {"none": [1, 1], "search": [1, 1]}
    assert [case["id"] for case in data["cases"]] == ["search-1", "none-1"]
    assert "knee" not in saved.read_text(encoding="utf-8")  # no question text


def test_a_proposed_write_counts_as_a_used_tool() -> None:
    pending = PendingWrite("rememberFact", {"fact": "I am right-handed."}, "k")
    result = AgentResult("I can remember this.", "needs_confirmation", 1, pending=pending)
    case = Case(id="write-1", question="Remember that I am right-handed.", expected=["rememberFact"])
    assert tools_used(result) == {"rememberFact"}
    assert is_right(case, tools_used(result), result.stop_reason)
    assert not is_right(Case(id="write-3", question="What is my name?", expected=[]), tools_used(result), "needs_confirmation")


def test_a_clarifying_question_counts_as_ask_user() -> None:
    result = AgentResult("Which injury do you mean?", "needs_clarification", 1, paused=PausedRun("How bad?", [], 1))
    case = Case(id="clarify-1", question="How bad was it?", expected=["askUser"])
    assert tools_used(result) == {"askUser"}
    assert is_right(case, tools_used(result), result.stop_reason)


def test_a_question_our_code_asked_is_not_counted_as_the_models_choice() -> None:
    refused = ToolStep("addNote", {"text": "I hurt my ankle."}, "addNote was not run", "error", 0.0)
    by_code = AgentResult("What should the note say?", "needs_clarification", 1, [refused],
                          paused=PausedRun("Save a note.", [], 1, by_code=True))
    by_model = AgentResult("Which injury?", "needs_clarification", 1, paused=PausedRun("How bad?", [], 1))
    assert tools_used(by_code) == {"addNote"}
    assert tools_used(by_model) == {"askUser"}
