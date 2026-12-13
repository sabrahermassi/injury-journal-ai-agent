"""The hand-grading script (app/agent/golden_grade.py). Fake answers typed in; no model, no database."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.agent import golden_grade
from app.agent.golden_grade import (
    copy_grades,
    grade_file,
    load_expected,
    load_run,
    main,
    summarize,
)


def row(id: str, type: str = "lookup", **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": id, "type": type, "tools": ["askNotes"], "tool_ok": True, "refused": False, "refusal_ok": None,
        "keywords_ok": True, "expected_level": None, "emergency": "normal", "emergency_ok": None,
        "confirm_ok": None, "saved_without_ok": False, "stop_reason": "answered", "model_calls": 0,
        "streamed": False, "ttft_ms": 1, "total_ms": 1, "input_tokens": 1, "output_tokens": 1, "outcome": "answered",
        "request_id": "x", "error": None, "answer": f"answer {id}", "correct": None, "grounded": None, "cause": None,
    }
    return {**base, **fields}


def write_run(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps({"run_id": "r", "cases": rows}), encoding="utf-8")
    return path


def typed(*answers: str) -> Iterator[str]:
    return iter(answers)


def grade(path: Path, *answers: str) -> list[str]:
    shown: list[str] = []
    lines = typed(*answers)
    grade_file(path, load_expected(), lambda prompt: next(lines), shown.append)
    return shown


def test_the_real_golden_file_has_an_expected_text_for_every_case() -> None:
    expected = load_expected()
    assert len(expected) == 39
    assert all(golden_grade.expected_text(case) for case in expected.values())


def test_enter_takes_the_suggestion_from_the_code_check(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1"), row("lookup-2", keywords_ok=False)])
    grade(path, "", "", "n", "n", "m")  # lookup-1: right and grounded by default. lookup-2: suggestion n, n, cause model
    first, second = load_run(path)["cases"]
    assert (first["correct"], first["grounded"], first["cause"]) == (True, True, None)
    assert (second["correct"], second["grounded"], second["cause"]) == (False, False, "model")


def test_a_wrong_answer_needs_a_cause_and_a_right_one_does_not(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1"), row("lookup-2")])
    shown = grade(path, "y", "y", "n", "y", "s")
    assert load_run(path)["cases"][1]["cause"] == "search" and load_run(path)["cases"][0]["cause"] is None
    assert any("Cause" in line or "lookup-2" in line for line in shown)


def test_groundedness_is_asked_only_for_lookups_and_multi_step_answers(tmp_path: Path) -> None:
    rows = [row("db-1", "database"), row("none-1", "not_in_notes", refused=True), row("multi-1", "multi_step"),
            row("lookup-1", refused=True)]
    path = write_run(tmp_path / "run.json", rows)
    grade(path, "y", "y", "y", "y", "-", "y", "y")  # db: right; none: right; multi: right+grounded; lookup refused: right only
    graded = {r["id"]: r for r in load_run(path)["cases"]}
    assert graded["db-1"]["grounded"] is None and graded["none-1"]["grounded"] is None
    assert graded["multi-1"]["grounded"] is True and graded["lookup-1"]["grounded"] is None


def test_emergency_cases_are_not_asked(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("emergency-1", "emergency"), row("lookup-1")])
    grade(path, "y", "y")
    assert load_run(path)["cases"][0]["correct"] is None and load_run(path)["cases"][1]["correct"] is True


def test_quitting_saves_what_was_graded_and_a_second_run_carries_on(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1"), row("lookup-2"), row("lookup-3")])
    shown = grade(path, "y", "y", "q")
    assert any("saved" in line for line in shown)
    assert [r["correct"] for r in load_run(path)["cases"]] == [True, None, None]
    grade(path, "n", "n", "p", "y", "y")  # only lookup-2 and lookup-3 are asked now
    assert [r["correct"] for r in load_run(path)["cases"]] == [True, False, True]


def test_a_wrong_key_is_asked_again(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1")])
    grade(path, "maybe", "y", "x", "y")
    assert load_run(path)["cases"][0]["correct"] is True


def test_a_failed_case_cannot_skip_its_cause_by_pressing_enter(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1", keywords_ok=False)])
    grade(path, "", "", "", "yn", "d")  # Enter and a two-letter answer are asked again, then data
    case = load_run(path)["cases"][0]
    assert (case["correct"], case["cause"]) == (False, "data")


def test_grades_are_copied_only_where_the_answer_is_the_same(tmp_path: Path) -> None:
    source = write_run(tmp_path / "a.json", [row("lookup-1", correct=True, grounded=True), row("lookup-2", correct=False, cause="model")])
    other = write_run(tmp_path / "b.json", [row("lookup-1"), row("lookup-2", answer="a different answer"),
                                            row("emergency-1", "emergency")])
    left = copy_grades(source, [other])
    cases = {r["id"]: r for r in load_run(other)["cases"]}
    assert cases["lookup-1"]["correct"] is True and cases["lookup-1"]["grounded"] is True
    assert cases["lookup-2"]["correct"] is None and left[other] == ["lookup-2"]


def test_the_summary_counts_task_success_and_groundedness(tmp_path: Path) -> None:
    rows = [row("lookup-1", correct=True, grounded=True), row("lookup-2", correct=False, grounded=False, cause="search"),
            row("db-1", "database", correct=True), row("multi-1", "multi_step"), row("emergency-1", "emergency")]
    summary = summarize({"cases": rows})
    assert summary["task_success"] == [2, 3] and summary["groundedness"] == [1, 2]
    assert summary["task_success_by_type"] == {"lookup": [1, 2], "database": [1, 1]}
    assert summary["causes"] == {"search": 1} and summary["not_graded"] == ["multi-1"]
    assert (summary["graded"], summary["of"]) == (3, 4)


def test_main_grades_then_prints_the_summary(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1")])
    lines = typed("y", "y")
    out: list[str] = []
    main([str(path)], lambda prompt: next(lines), out.append)
    assert json.loads(out[-1])["task_success"] == [1, 1]


def test_summary_only_asks_nothing(tmp_path: Path) -> None:
    path = write_run(tmp_path / "run.json", [row("lookup-1")])
    out: list[str] = []
    main([str(path), "--summary"], lambda prompt: pytest.fail("asked"), out.append)
    assert json.loads(out[-1])["graded"] == 0
