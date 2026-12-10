from datetime import date

import pytest

from app.redesign.measure_data import (
    NoteRow,
    base_body_part,
    estimate_tokens,
    month_span,
    profile,
    report,
)


def note(chars: int = 400, when: date | None = date(2026, 1, 5), body_part: str | None = "Right Knee",
         injury: str | None = "sprain", cause: str | None = "running", severity: int | None = 4) -> NoteRow:
    return NoteRow(chars, when, body_part, injury, cause, severity)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("Right Knee", "knee"), ("left knee", "knee"), (" knee ", "knee"), ("Lower back", "lower back"), ("right", "")],
)
def test_base_body_part_drops_side_and_case(value: str, expected: str) -> None:
    assert base_body_part(value) == expected


def test_estimate_tokens_rounds_up() -> None:
    assert estimate_tokens(0) == 0
    assert estimate_tokens(4) == 1
    assert estimate_tokens(5) == 2


def test_month_span_counts_both_ends() -> None:
    assert month_span([]) == 0
    assert month_span([date(2026, 3, 9)]) == 1
    assert month_span([date(2025, 11, 30), date(2026, 2, 1)]) == 4


def test_profile_counts_length_growth_and_gaps() -> None:
    rows = [
        note(400, date(2026, 1, 5), "Right Knee"),
        note(800, date(2026, 3, 1), "left knee", severity=None),
        note(1200, None, "knee", injury=" ", cause=None),
        note(400, date(2026, 2, 2), None),
    ]
    p = profile(rows, chunks=6)
    assert (p.notes, p.total_chars, p.avg_chars, p.max_chars) == (4, 2800, 700, 1200)
    assert p.tokens == 700
    assert p.months == 3
    assert p.notes_per_month == 1.0  # 3 dated notes over 3 months
    assert p.tokens_in_a_year == 3500  # 700 now + 12 months x 700/3
    assert p.missing == {"note_date": 1, "body_part": 1, "injury": 1, "cause": 1, "severity": 1}
    assert (p.body_part_spellings, p.body_parts) == (3, 1)


def test_an_empty_journal_does_not_divide_by_zero() -> None:
    p = profile([], chunks=0)
    assert (p.notes, p.months, p.notes_per_month, p.tokens_in_a_year) == (0, 0, 0.0, 0)
    assert report(p)[0] == "Notes: 0"


def test_the_report_prints_numbers_never_values_from_a_note() -> None:
    rows = [note(body_part="Secret Elbow", injury="secret tear", cause="secret fall")]
    text = "\n".join(report(profile(rows, chunks=2)))
    assert "secret" not in text.lower()
    assert "elbow" not in text.lower()
    assert "Notes: 1" in text
    assert "Chunks: 2 (2.0 per note)" in text
