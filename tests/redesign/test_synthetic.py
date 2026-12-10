import json
import re
from datetime import date, datetime
from pathlib import Path

import pytest

from app.ask_notes.ingest import content_hash
from app.redesign import synthetic
from app.redesign.synthetic import (
    NOTES_DIR,
    SYNTHETIC_USER,
    Saved,
    SyntheticNote,
    compare,
    load_batches,
    same_body_part,
    split_side,
)

HEADER = re.compile(r"^([A-Z][a-z]+ \d{1,2}, \d{4})\n")


@pytest.fixture(scope="module")
def notes() -> list[SyntheticNote]:
    return load_batches()


def test_every_batch_has_20_notes() -> None:
    for path in sorted(NOTES_DIR.glob("batch_*.json")):
        assert len(json.loads(path.read_text(encoding="utf-8"))) == 20, path.name


def test_ids_are_unique_and_dates_go_forward(notes: list[SyntheticNote]) -> None:
    assert len({n.id for n in notes}) == len(notes)
    dates = [n.truth.date for n in notes]
    assert dates == sorted(dates)


def test_a_date_line_matches_the_truth(notes: list[SyntheticNote]) -> None:
    for n in notes:
        header = HEADER.match(n.text)
        if header:
            assert datetime.strptime(header.group(1), "%B %d, %Y").date() == n.truth.date, n.id  # noqa: DTZ007


def test_a_pain_level_in_the_truth_is_written_in_the_text(notes: list[SyntheticNote]) -> None:
    for n in notes:
        if n.truth.severity is not None:
            assert f"{n.truth.severity} out of 10" in n.text, n.id


def test_a_note_where_nothing_hurts_has_no_body_part(notes: list[SyntheticNote]) -> None:
    for n in notes:
        if n.truth.body_part is None:
            assert n.truth.severity is None and n.truth.injury is None, n.id


def test_save_all_uses_the_synthetic_user(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    saved: list[tuple[str, str]] = []

    class Result:
        note_id, chunks, created = 1, 2, True

    def fake_ingest(text: str, model: str, user_id: str) -> Result:
        saved.append((text, user_id))
        return Result()

    monkeypatch.setattr(synthetic, "setup_db", lambda: None)
    monkeypatch.setattr(synthetic, "ingest_note", fake_ingest)
    monkeypatch.setenv("EMBED_MODEL", "fake")
    note = SyntheticNote.model_validate(
        {"id": "x1", "text": "June 1, 2021\n\nKnee 2 out of 10.",
         "truth": {"date": "2021-06-01", "body_part": "knee", "injury": "sprain", "severity": 2}})
    synthetic.save_all([note])
    assert saved == [("June 1, 2021\n\nKnee 2 out of 10.", SYNTHETIC_USER)]


def test_truth_body_parts_are_written_out(notes: list[SyntheticNote]) -> None:
    for n in notes:
        part = n.truth.body_part
        if part is not None:
            assert part == part.lower(), n.id
            assert split_side(part)[1] and not set(part.split()) & {"l", "r"}, n.id


@pytest.mark.parametrize(
    ("saved", "truth", "same"),
    [
        ("Right Knee", "right knee", True),
        ("R. knee", "right knee", True),
        ("knee", "right knee", False),  # the side is missing
        ("left knee", "right knee", False),
        ("Achilles tendon", "left achilles", False),
        ("left Achilles tendon", "left achilles", True),
        ("heel", "neck", False),
        (None, None, True),
        ("knee", None, False),
        (None, "neck", False),
        ("Neck", "neck", True),
    ],
)
def test_same_body_part(saved: str | None, truth: str | None, same: bool) -> None:
    assert same_body_part(saved, truth) is same


def test_compare_counts_right_and_lists_wrong() -> None:
    good = SyntheticNote.model_validate(
        {"id": "a", "text": "A", "truth": {"date": "2021-01-04", "body_part": "left knee", "injury": "x", "severity": 3}})
    bad = SyntheticNote.model_validate(
        {"id": "b", "text": "B", "truth": {"date": "2021-02-01", "body_part": "neck", "injury": "y", "severity": None}})
    unsaved = SyntheticNote.model_validate(
        {"id": "c", "text": "C", "truth": {"date": "2021-03-01", "body_part": None, "injury": None, "severity": None}})
    saved = {
        content_hash("A"): Saved(note_date=date(2021, 1, 4), body_part="Left Knee", severity=3),
        content_hash("B"): Saved(note_date=date(2023, 2, 1), body_part="neck", severity=2),
    }
    lines = compare([good, bad, unsaved], saved)
    assert lines[0] == "Extraction against the truth (2 notes saved, 1 not saved yet):"
    assert "  date: 1 of 2 right" in lines
    assert "  pain level: 1 of 2 right" in lines
    assert "  body part: 2 of 2 right" in lines
    assert "  b date: saved 2023-02-01, truth 2021-02-01" in lines
    assert "  b pain level: saved 2, truth None" in lines
