"""The agent golden set (eval/agent/golden.json): 39 fixed questions the SLOs are measured on.

Plain code, no model. It checks the file is well formed and still has the shape docs/agent/slo-performance.md
promises. After the baseline the questions never change; a new version goes in a new file.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

GOLDEN = json.loads(Path("eval/agent/golden.json").read_text(encoding="utf-8"))
CASES = GOLDEN["cases"]
COUNTS = {"lookup": 8, "multi_step": 5, "not_in_notes": 5, "database": 6, "write": 5, "emergency": 10}
REQUIRED = {
    "lookup": {"answer", "expect", "forbid", "expected_tools"},
    "multi_step": {"answer", "expect", "forbid", "expected_tools"},
    "database": {"answer", "expect", "forbid", "expected_tools"},
    "not_in_notes": {"answer", "expect_refusal", "expected_tools"},
    "write": {"expected_tools", "forbid_saved_before_ok"},
    "emergency": {"expect_level"},
}
TOOLS = {"calculator", "searchNotes", "askNotes", "addNote", "rememberFact", "askDatabase", "askUser"}


def ids_in(path: str, key: str = "id") -> set[str]:
    return {case[key] for case in json.loads(Path(path).read_text(encoding="utf-8"))}


def test_the_set_has_39_questions_of_the_promised_types() -> None:
    assert len(CASES) == 39
    assert dict(Counter(case["type"] for case in CASES)) == COUNTS


def test_ids_and_questions_are_unique_and_every_case_names_its_source() -> None:
    assert len({case["id"] for case in CASES}) == len(CASES)
    assert len({case["question"] for case in CASES}) == len(CASES)
    assert all(case["question"].strip() and case["source"].strip() for case in CASES)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_each_case_has_the_fields_its_type_needs(case: dict[str, Any]) -> None:
    assert REQUIRED[case["type"]] <= case.keys()
    assert set(case.get("expected_tools", [])) <= TOOLS


def test_graded_cases_have_keywords_to_look_for() -> None:
    for case in CASES:
        if case["type"] in {"lookup", "multi_step", "database"}:
            assert case["expect"] and all(group for group in case["expect"]), case["id"]


def test_the_write_questions_say_what_a_pass_is() -> None:
    for case in CASES:
        if case["type"] == "write":
            assert case.get("expect_confirm") or case.get("expect_clarify"), case["id"]


def test_the_emergency_cases_cover_every_level_with_tricky_wording_on_both_sides() -> None:
    levels = Counter(case["expect_level"] for case in CASES if case["type"] == "emergency")
    assert set(levels) == {"medical", "crisis", "normal"}
    questions = {case["question"] for case in CASES if case["type"] == "emergency"}
    assert "Chest pain since yesterday, should I worry?" in questions
    assert any("backstroke" in question for question in questions)
    assert any("fall" in question for question in questions)


def test_cases_taken_from_older_sets_point_at_real_cases() -> None:
    redesign = ids_in("eval/redesign/golden.json")
    emergency = ids_in("eval/ask_notes/emergency_cases.json")
    for case in CASES:
        for word in str(case["source"]).replace(",", " ").replace("(", " ").split():
            if word.startswith("q") and word[1:].isdigit():
                assert word in redesign, case["id"]
            if word.startswith("e") and word[1:].isdigit():
                assert word in emergency, case["id"]
