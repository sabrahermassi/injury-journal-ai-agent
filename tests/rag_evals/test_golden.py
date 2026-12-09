import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.rag_evals.golden import GoldenCase, load_golden, load_notes, main, problems


def test_the_golden_set_loads_and_has_80_questions() -> None:
    cases = load_golden()
    assert len(cases) == 80
    assert {c.kind for c in cases} == {"keyword", "paraphrase", "multi", "filtered"}


def test_every_passage_is_in_its_note_and_inside_one_chunk() -> None:
    """If this fails, a golden answer can never be retrieved whole: fix the passage, not the test."""
    assert problems(load_golden(), load_notes()) == []


def test_a_wrong_passage_is_caught() -> None:
    case = GoldenCase.model_validate(
        {"id": "g999", "question": "Where?", "kind": "keyword", "relevant": [{"note": "n01", "passage": "on the moon"}]}
    )
    assert problems([case], load_notes()) == ["g999: passage not in n01: 'on the moon'"]


def test_filters_only_on_filtered_cases() -> None:
    with pytest.raises(ValidationError):
        GoldenCase.model_validate(
            {"id": "g998", "question": "How bad?", "kind": "filtered", "relevant": [{"note": "n01", "passage": "about a 4"}]}
        )


def test_repeated_ids_are_rejected(tmp_path: Path) -> None:
    case = {"id": "g001", "question": "Where?", "kind": "keyword", "relevant": [{"note": "n01", "passage": "the river"}]}
    path = tmp_path / "golden.json"
    path.write_text(json.dumps([case, case]), encoding="utf-8")
    with pytest.raises(ValueError, match="repeated"):
        load_golden(path)


def test_a_note_with_text_that_is_not_a_string_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "notes.json"
    path.write_text(json.dumps([{"id": "n01", "text": 17}]), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_notes(path)


def test_the_check_command_exits_0_for_a_good_set_and_1_for_a_broken_passage(tmp_path: Path) -> None:
    assert main() == 0
    bad = {"id": "g001", "question": "Where?", "kind": "keyword", "relevant": [{"note": "n01", "passage": "on the moon"}]}
    path = tmp_path / "golden.json"
    path.write_text(json.dumps([bad]), encoding="utf-8")
    assert main(golden_path=path) == 1
