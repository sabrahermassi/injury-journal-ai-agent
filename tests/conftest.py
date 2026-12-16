import pytest

from app.ask_notes import answer, guard
from app.core import query_log


@pytest.fixture(autouse=True)
def saved_traces(monkeypatch: pytest.MonkeyPatch) -> list[query_log.QueryTrace]:
    """Every test: query log rows are collected in this list instead of written to Postgres.

    So running the tests never adds fake rows to your real query_log table.
    Tests of the real write (tests/core/test_query_log_db.py) put the real save back.
    """
    saved: list[query_log.QueryTrace] = []
    monkeypatch.setattr(query_log, "save", saved.append)
    return saved


@pytest.fixture(autouse=True)
def guard_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test: Llama Guard is off, even if your shell has GUARD_MODEL set, so no test calls Ollama.
    Tests of the guard (tests/ask_notes/test_guard.py) turn it on with a fake model."""
    monkeypatch.delenv("GUARD_MODEL", raising=False)
    guard.forget_verdicts()


@pytest.fixture(autouse=True)
def neighbours_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test: no neighbour chunks are read, so a test that fakes the search with PDF chunks needs no Postgres. Tests of the
    neighbours call app.ask_notes.neighbours directly."""
    monkeypatch.setattr(answer, "with_neighbours", lambda chunks, embed_model, user_id: chunks)


@pytest.fixture(autouse=True)
def exact_path_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test: the exact path (a named doctor or date narrows the PDFs by SQL) does not open a database connection, so a
    test that fakes the search needs no Postgres. Tests of the exact path itself call app.ask_notes.exact_path directly."""
    monkeypatch.setattr(answer, "with_exact_filters", lambda question, filters, user_id, embed_model: filters)
