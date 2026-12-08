import pytest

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
