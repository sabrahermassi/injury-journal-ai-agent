"""Project 3 step 1: /ask and /ask/stream write one query log row each. Answers stay exactly the same."""

import json
from collections.abc import Iterator
from datetime import date

import anyio
import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from starlette.types import Message

from app.api import app
from app.ask_notes.answer import MIN_SCORE
from app.ask_notes.retrieve import RetrievedChunk
from app.ask_notes.router import RetrieveRequest, ask_stream_endpoint
from app.core.query_log import QueryTrace

client = TestClient(app)

NOTE = "Saw Dr. Lambert about the ankle. She said no X-ray was needed because I could take four steps."


def chunk(chunk_id: int, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id, note_id=70, position=0, start=0, end=len(NOTE), text=NOTE,
        score=score, body_part="ankle", severity=6, note_date=date(2026, 4, 6),
    )


CHUNKS = [chunk(7, 0.9), chunk(8, MIN_SCORE - 0.01)]  # the second one is below the threshold
QUESTION = "Did I need an X-ray?"
GOOD = json.dumps({"found": True, "quotes": [{"chunkId": 1, "text": "She said no X-ray was needed"}], "answer": "No."})
INVENTED = json.dumps({"found": True, "quotes": [{"chunkId": 1, "text": "She ordered an MRI"}], "answer": "An MRI."})
NOT_IN_NOTES = json.dumps({"found": False, "answer": "", "quotes": []})


@pytest.fixture
def replies(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Fake retrieval (always CHUNKS) and fake models for /ask and /ask/stream; each test sets the replies."""
    queue: list[str] = []
    monkeypatch.setattr("app.ask_notes.answer.best_search", lambda q, m, f, k, u: CHUNKS)
    monkeypatch.setattr("app.ask_notes.answer.chat", lambda messages: queue.pop(0))

    def stream(messages: object) -> Iterator[str]:
        reply = queue.pop(0)
        yield reply[:10]  # a generator, like the real chat_stream, so it can be closed
        yield reply[10:]

    monkeypatch.setattr("app.ask_notes.stream.chat_stream", stream)
    monkeypatch.setenv("EMBED_MODEL", "nomic-embed-text")
    return queue


def only_trace(saved: list[QueryTrace]) -> QueryTrace:
    assert len(saved) == 1
    return saved[0]


def test_answered_question_is_logged(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    replies.append(GOOD)
    response = client.post("/ask", json={"question": QUESTION})
    assert response.json()["refused"] is False  # the answer itself is unchanged
    trace = only_trace(saved_traces)
    assert response.headers["X-Request-ID"] == str(trace.request_id)
    assert (trace.feature, trace.scope, trace.outcome, trace.quote_check) == ("ask_notes", "in_scope", "answered", "passed")
    assert trace.chunk_ids == [7, 8] and trace.scores == [0.9, MIN_SCORE - 0.01]
    assert trace.dropped_by_threshold == 0  # Project 3's search has no cutoff: every chunk goes to the model
    assert trace.retrieval_ms is not None and trace.generation_ms is not None and trace.total_ms is not None


def test_quote_fixed_on_the_retry_is_logged_as_retried(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    replies.extend([INVENTED, GOOD])
    client.post("/ask", json={"question": QUESTION})
    assert only_trace(saved_traces).quote_check == "retried"


def test_quotes_failing_twice_are_logged_as_failed_and_refused(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    replies.extend([INVENTED, INVENTED])
    client.post("/ask", json={"question": QUESTION})
    trace = only_trace(saved_traces)
    assert (trace.quote_check, trace.outcome) == ("failed", "refused")


def test_not_in_notes_is_logged_as_not_found(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    replies.append(NOT_IN_NOTES)
    client.post("/ask", json={"question": QUESTION})
    trace = only_trace(saved_traces)
    assert (trace.outcome, trace.quote_check) == ("not_found", None)


def test_urgent_question_is_logged_without_retrieval(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    client.post("/ask", json={"question": "I have chest pain right now"})
    trace = only_trace(saved_traces)
    assert (trace.scope, trace.outcome, trace.chunk_ids) == ("urgent", "refused", [])


def test_model_down_is_logged_as_error(monkeypatch: pytest.MonkeyPatch, saved_traces: list[QueryTrace]) -> None:
    from app.core.model_call import ModelUnavailableError

    def down(messages: object) -> str:
        raise ModelUnavailableError("The language model is not responding.")

    monkeypatch.setattr("app.ask_notes.answer.best_search", lambda q, m, f, k, u: CHUNKS)
    monkeypatch.setattr("app.ask_notes.answer.chat", down)
    monkeypatch.setenv("EMBED_MODEL", "nomic-embed-text")
    response = client.post("/ask", json={"question": QUESTION})
    assert response.status_code == 503
    trace = only_trace(saved_traces)
    assert trace.outcome == "error"
    assert response.headers["X-Request-ID"] == str(trace.request_id)  # the error can be traced to its row too


def test_streamed_answer_is_logged_once_at_the_end(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    replies.extend([INVENTED, GOOD])
    with client.stream("POST", "/ask/stream", json={"question": QUESTION}) as response:
        body = "".join(response.iter_text())
        request_id = response.headers["X-Request-ID"]
    assert '"type": "done"' in body
    trace = only_trace(saved_traces)
    assert str(trace.request_id) == request_id
    assert (trace.outcome, trace.quote_check, trace.dropped_by_threshold) == ("answered", "retried", 0)
    assert trace.generation_ms is not None


def test_no_question_or_note_text_is_kept(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    replies.append(GOOD)
    client.post("/ask", json={"question": QUESTION})
    values = [str(value) for value in vars(only_trace(saved_traces)).values()]
    assert not any("X-ray" in value or "Lambert" in value for value in values)


def test_stream_cancelled_mid_answer_is_still_logged(replies: list[str], saved_traces: list[QueryTrace]) -> None:
    """The user closes the tab: the server cancels the stream at its next await. The row must still be saved."""
    replies.append(GOOD)

    async def never_disconnects() -> Message:
        await anyio.sleep_forever()
        raise AssertionError("unreachable")

    async def run() -> None:
        http = Request({"type": "http", "method": "POST", "path": "/ask/stream", "headers": []}, never_disconnects)
        response = await ask_stream_endpoint(RetrieveRequest(question=QUESTION), http)
        async with anyio.create_task_group() as group:

            async def read_one_event_then_cancel() -> None:
                async for _ in response.body_iterator:
                    group.cancel_scope.cancel()  # what Starlette does when the client disconnects

            group.start_soon(read_one_event_then_cancel)

    anyio.run(run)
    trace = only_trace(saved_traces)
    assert trace.outcome is None  # the user left before the end: no outcome, but the row exists
    assert trace.total_ms is not None
