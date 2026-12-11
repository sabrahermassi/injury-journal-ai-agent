"""Turning the best search's chunks into Journal notes. No database, no model."""

import pytest

from app.ask_notes.retrieve import RetrievedChunk
from app.journal.notes import MIN_MATCH, best_per_note, journal_notes


def chunk(note_id: int, score: float) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=note_id * 10, note_id=note_id, position=0, start=0, end=1, text="x",
                          score=score, body_part=None, severity=None, note_date=None)


def test_each_note_keeps_its_best_chunk_best_note_first() -> None:
    chunks = [chunk(1, 2.0), chunk(2, 7.5), chunk(1, 4.0), chunk(3, 1.0)]
    assert best_per_note(chunks) == {2: 7.5, 1: 4.0, 3: 1.0}
    assert list(best_per_note(chunks)) == [2, 1, 3]


def test_notes_minilm_calls_unrelated_are_dropped() -> None:
    assert best_per_note([chunk(1, MIN_MATCH), chunk(2, MIN_MATCH - 0.01), chunk(3, -12.0)]) == {1: MIN_MATCH}


def test_nothing_found_never_reaches_the_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.journal.notes.best_search", lambda *args: [chunk(1, -12.0)])
    monkeypatch.setattr("app.journal.notes.connect", lambda **kwargs: pytest.fail("no query needed"))
    assert journal_notes(None, "zzqx", "nomic-embed-text") == []


def test_text_needs_an_embed_model() -> None:
    with pytest.raises(ValueError):
        journal_notes(None, "knee", None)
