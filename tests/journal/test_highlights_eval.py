"""The highlights eval only runs on a database ending in _eval. Only the guard is tested: no database, no model."""

import pytest

from app.journal.highlights_eval import database_name


def test_the_name_comes_from_the_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/injury_eval")
    assert database_name() == "injury_eval"


def test_a_dbname_in_the_query_replaces_the_name_in_the_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/injury_eval?dbname=injury_ai")
    assert database_name() == "injury_ai"
