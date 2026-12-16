"""Neighbour chunks, with a real Postgres (docker compose up -d). Without DATABASE_URL the database tests are skipped."""

import os
import uuid
from collections.abc import Iterator
from datetime import date

import pytest

from app.ask_notes import neighbours
from app.ask_notes.neighbours import with_neighbours
from app.ask_notes.retrieve import RetrievedChunk, retrieve
from app.ask_notes.setup_db import setup_db
from app.core.db import connect

MODEL = "nomic-embed-text"
needs_database = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="needs DATABASE_URL (docker compose up -d)")

HIT, FAR = [1.0] + [0.0] * 767, [0.0, 1.0] + [0.0] * 766  # a chunk close to the question, and one far from it
# (page, section, text) in document order: position 0 to 4
PARTS = [(1, "Findings", "zero"), (1, "Findings", "one"), (2, "Plan", "two"), (2, "Plan", "three"), (3, "Plan", "four")]


def save_document(user_id: str, hits: set[int]) -> None:
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO documents (user_id, file_hash, file_path, original_name, page_count, doc_date)"
            " VALUES (%s, %s, 'data/docs/none', 'report.pdf', 3, %s) RETURNING id",
            (user_id, str(uuid.uuid4()), date(2024, 3, 12)),
        ).fetchone()
        assert row is not None
        for position, (page, section, text) in enumerate(PARTS):
            conn.execute(
                "INSERT INTO chunks (document_id, position, page, section_title, text, embedding, embed_model)"
                " VALUES (%s, %s, %s, %s, %s, %s::vector, %s)",
                (row[0], position, page, section, text, str(HIT if position in hits else FAR), MODEL),
            )


@pytest.fixture
def users(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, str]]:
    monkeypatch.setattr("app.ask_notes.retrieve.embed_query", lambda text, model: HIT)
    setup_db()
    user, other = f"test-{uuid.uuid4()}", f"test-{uuid.uuid4()}"
    yield user, other
    with connect() as conn:
        conn.execute("DELETE FROM documents WHERE user_id = ANY(%s)", ([user, other],))


def found(user: str, count: int) -> list[RetrievedChunk]:
    return retrieve("anything", MODEL, None, count, user, documents=True)


def words(chunks: list[RetrievedChunk]) -> list[str]:
    return [c.text for c in chunks]


@needs_database
def test_a_chunk_brings_the_chunk_before_it_but_not_one_of_another_section(users: tuple[str, str]) -> None:
    save_document(users[0], hits={1})
    assert words(with_neighbours(found(users[0], 1), MODEL, users[0])) == ["zero", "one"]  # "two" is in the Plan section


@needs_database
def test_the_first_chunk_has_no_previous_and_the_last_has_no_next(users: tuple[str, str]) -> None:
    save_document(users[0], hits={0})
    assert words(with_neighbours(found(users[0], 1), MODEL, users[0])) == ["zero", "one"]
    save_document(users[1], hits={4})
    assert words(with_neighbours(found(users[1], 1), MODEL, users[1])) == ["three", "four"]


@needs_database
def test_a_chunk_that_was_found_itself_is_not_added_again_and_stays_in_the_order_the_search_gave(users: tuple[str, str]) -> None:
    save_document(users[0], hits={3, 4})
    chunks = found(users[0], 2)
    assert sorted(words(chunks)) == ["four", "three"]
    result = with_neighbours(chunks, MODEL, users[0])
    assert sorted(words(result)) == ["four", "three", "two"]  # "two" once, and "three" and "four" once each
    assert [c.chunk_id for c in result].count(chunks[0].chunk_id) == 1


@needs_database
def test_a_neighbour_has_its_own_page_section_and_title_and_the_score_of_the_chunk_that_brought_it(users: tuple[str, str]) -> None:
    save_document(users[0], hits={3})
    hit = found(users[0], 1)[0]
    before, same = with_neighbours([hit], MODEL, users[0])[:2]
    assert (before.text, before.page, before.section_title, before.title, before.score) == ("two", 2, "Plan", "report.pdf", hit.score)
    assert same == hit
    after = with_neighbours([hit], MODEL, users[0])[2]
    assert (after.text, after.page) == ("four", 3)  # the next chunk is on page 3: its quote is cited with page 3


@needs_database
def test_another_users_chunks_are_never_read_as_neighbours(users: tuple[str, str]) -> None:
    save_document(users[0], hits={1})
    hit = found(users[0], 1)
    assert with_neighbours(hit, MODEL, users[1]) == hit  # asked as someone else: nothing comes back


def test_note_chunks_are_left_as_they_are_and_no_query_is_made(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(neighbours, "connect", lambda **kwargs: pytest.fail("a note needs no query"))
    note = RetrievedChunk(chunk_id=1, note_id=4, position=2, start=0, end=5, text="knee", score=1.0, body_part=None, severity=None, note_date=None)
    assert with_neighbours([note], MODEL, "u1") == [note]
