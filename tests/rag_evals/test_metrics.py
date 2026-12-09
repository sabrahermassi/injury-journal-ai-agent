from datetime import date

import pytest

from app.ask_notes.retrieve import RetrievedChunk
from app.rag_evals.golden import RelevantPassage
from app.rag_evals.metrics import CaseScore, score_case, summarize

NOTE_IDS = {"n01": 1, "n02": 2}
KNEE = RelevantPassage(note="n01", passage="a sharp pinch on the outside")
BACK = RelevantPassage(note="n02", passage="twinged in my lower back")


def chunk(note_id: int, text: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=hash(text) % 1000, note_id=note_id, position=0, start=0, end=len(text), text=text,
        score=0.5, body_part=None, severity=None, note_date=date(2026, 3, 3),
    )


RIGHT_KNEE = chunk(1, "Around the 6 km mark I felt a sharp pinch on the outside of my right knee.")
RIGHT_BACK = chunk(2, "something twinged in my lower back on the left side.")
OTHER = chunk(1, "I iced it for 15 minutes in the evening.")
WRONG_NOTE = chunk(2, "I felt a sharp pinch on the outside of my knee.")  # right words, wrong note


def test_first_place_scores_one() -> None:
    assert score_case([RIGHT_KNEE, OTHER], [KNEE], NOTE_IDS, k=5) == CaseScore(True, 1.0, 1.0)


def test_third_place_scores_one_third() -> None:
    score = score_case([OTHER, OTHER, RIGHT_KNEE], [KNEE], NOTE_IDS, k=5)
    assert score.hit and score.reciprocal_rank == pytest.approx(1 / 3)


def test_outside_the_top_k_is_a_miss() -> None:
    assert score_case([OTHER, OTHER, RIGHT_KNEE], [KNEE], NOTE_IDS, k=2) == CaseScore(False, 0.0, 0.0)


def test_the_same_words_in_another_note_do_not_count() -> None:
    assert not score_case([WRONG_NOTE], [KNEE], NOTE_IDS, k=5).hit


def test_line_breaks_do_not_break_a_match() -> None:
    split = chunk(1, "I felt a sharp\npinch   on the outside of my right knee.")
    assert score_case([split], [KNEE], NOTE_IDS, k=5).hit


def test_recall_counts_each_passage() -> None:
    """Two passages needed, one found: a hit, but only half the recall."""
    score = score_case([OTHER, RIGHT_BACK], [KNEE, BACK], NOTE_IDS, k=5)
    assert score == CaseScore(True, 0.5, 0.5)


def test_summary_averages() -> None:
    summary = summarize([CaseScore(True, 1.0, 1.0), CaseScore(True, 0.5, 0.5), CaseScore(False, 0.0, 0.0)])
    assert summary.questions == 3
    assert summary.hit_rate == pytest.approx(2 / 3)
    assert summary.recall == pytest.approx(0.5)
    assert summary.mrr == pytest.approx(0.5)
    assert summarize([]).questions == 0


def test_k_must_be_positive() -> None:
    with pytest.raises(ValueError):
        score_case([], [KNEE], NOTE_IDS, k=0)
