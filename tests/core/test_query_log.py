import os
import uuid
from collections.abc import Iterator

import httpx
import pytest

from app.ask_notes.setup_db import setup_db
from app.core import query_log
from app.core.db import connect
from app.core.model_call import ModelUnavailableError
from app.core.query_log import QueryTrace
from app.core.query_log_report import format_table, summarize

# --- without a database: the trace and its helpers ---


def test_helpers_do_nothing_without_a_trace() -> None:
    """Scripts and tests that call the same code without a trace must not fail."""
    assert query_log.current() is None
    query_log.add_tokens(10, 5)
    with query_log.timed("retrieval_ms"):
        pass


def test_tracing_collects_tokens_and_time_then_saves(saved_traces: list[QueryTrace]) -> None:
    with query_log.tracing("ask_notes") as trace:
        assert query_log.current() is trace
        query_log.add_tokens(100, 20)
        query_log.add_tokens(50, None)  # Ollama may leave a count out
        with query_log.timed("retrieval_ms"):
            pass
    assert query_log.current() is None  # the trace ends with the block
    assert saved_traces == [trace]
    assert (trace.input_tokens, trace.output_tokens) == (150, 20)
    assert trace.retrieval_ms is not None and trace.retrieval_ms >= 0
    assert trace.total_ms is not None and trace.total_ms >= trace.retrieval_ms


def test_a_failure_is_saved_as_error_and_raised_again(saved_traces: list[QueryTrace]) -> None:
    with pytest.raises(ValueError), query_log.tracing("ask_notes"):
        raise ValueError("boom")
    assert saved_traces[0].outcome == "error"


def test_a_slow_model_is_saved_as_timeout() -> None:
    try:
        raise httpx.ReadTimeout("too slow")
    except httpx.ReadTimeout as slow:
        try:
            raise ModelUnavailableError("not responding") from slow
        except ModelUnavailableError as error:
            assert query_log.failure_outcome(error) == "timeout"
    assert query_log.failure_outcome(ModelUnavailableError("down")) == "error"


def test_a_row_holds_ids_and_numbers_only() -> None:
    """The guard against logging health data: no column of the row can hold free text."""
    row = query_log.as_row(QueryTrace(feature="ask_notes"))
    text_columns = {key for key, value in row.items() if isinstance(value, str)}
    allowed = {"feature", "user_id", "scope", "quote_check", "outcome", "run_id", "case_id", "search_mode"}
    assert text_columns <= allowed
    assert set(QueryTrace.__dataclass_fields__) - {"started"} == set(row)  # every field is saved


def test_format_table() -> None:
    table = format_table([])
    assert table.splitlines()[0].split()[:3] == ["feature", "requests", "avg"]


# --- with a real database ---

needs_db = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="needs DATABASE_URL (docker compose up -d)")


@pytest.fixture
def real_save(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the real save back and give each test its own feature user, deleted afterwards."""
    monkeypatch.setattr(query_log, "save", REAL_SAVE)
    setup_db()
    user_id = f"test-{uuid.uuid4()}"
    yield user_id
    with connect(with_vectors=False) as conn:
        conn.execute("DELETE FROM query_log WHERE user_id = %s", (user_id,))


REAL_SAVE = query_log.save  # the real function, saved before the autouse fixture replaces it


@needs_db
def test_a_trace_is_written_to_postgres(real_save: str) -> None:
    trace = QueryTrace(
        feature="ask_notes", user_id=real_save, scope="in_scope", chunk_ids=[3, 1], scores=[0.81, 0.7],
        dropped_by_threshold=1, quote_check="retried", outcome="answered", input_tokens=900, output_tokens=60,
        retrieval_ms=12.4, generation_ms=800.6, total_ms=850.0,
    )
    query_log.save(trace)
    with connect(with_vectors=False) as conn:
        row = conn.execute(
            "SELECT chunk_ids, dropped_by_threshold, quote_check, outcome, input_tokens, generation_ms"
            " FROM query_log WHERE request_id = %s",
            (trace.request_id,),
        ).fetchone()
    assert row == ([3, 1], 1, "retried", "answered", 900, 801)


@needs_db
def test_a_failed_write_never_raises(real_save: str) -> None:
    trace = QueryTrace(feature="ask_notes", user_id=real_save, quote_check="maybe")  # type: ignore[arg-type]
    query_log.save(trace)  # breaks the CHECK rule: logged as a warning, not raised


@needs_db
def test_summary_per_feature(real_save: str) -> None:
    for outcome, ms in (("answered", 100.0), ("not_found", 300.0), ("timeout", 60_000.0)):
        query_log.save(QueryTrace(feature="agent", user_id=real_save, outcome=outcome, total_ms=ms))  # type: ignore[arg-type]
    summary = next(s for s in summarize(days=1) if s.feature == "agent")
    assert summary.requests >= 3
    assert summary.max_ms is not None and summary.max_ms >= 60_000
