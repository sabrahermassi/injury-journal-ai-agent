"""OWASP input checks for every endpoint: unknown fields are rejected and huge bodies are refused
before they are read. No model and no database: every request here fails before reaching one."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.core.request_limits import MAX_BODY_BYTES

client = TestClient(app)


@pytest.mark.parametrize(
    "path, body",
    [
        ("/notes", {"text": "knee sore", "user_id": "someone-else"}),
        ("/retrieve", {"question": "knee", "admin": True}),
        ("/ask", {"question": "knee", "top_k": 3, "debug": True}),
        ("/ask/stream", {"question": "knee", "extra": 1}),
        ("/retrieve", {"question": "knee", "filters": {"body_part": "knee", "bodypart": "ankle"}}),
        ("/assistant/stream", {"conversation_id": str(uuid.uuid4()), "question": "hi", "role": "system"}),
        ("/assistant/confirm", {"conversation_id": str(uuid.uuid4()), "key": str(uuid.uuid4()),
                                "decision": "confirm", "force": True}),
        ("/extract", {"note": "knee sore", "model": "other"}),
        ("/index", {"notes": ["knee sore"], "replace": True}),
        ("/search", {"query": "knee", "filters": {"severity": 5}}),
    ],
)
def test_unknown_fields_are_rejected(path: str, body: dict[str, object]) -> None:
    response = client.post(path, json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "extra_forbidden"


@pytest.mark.parametrize(
    "path, body",
    [
        ("/extract", {"note": "x" * 20_001}),
        ("/index", {"notes": ["knee"] * 101}),
        ("/index", {"notes": ["x" * 20_001]}),
        ("/search", {"query": "x" * 1_001}),
        ("/search", {"query": "knee", "filters": {"body_part": "x" * 101}}),
    ],
)
def test_project_1_endpoints_have_length_limits(path: str, body: dict[str, object]) -> None:
    assert client.post(path, json=body).status_code == 422


def test_body_over_the_limit_is_refused_by_its_content_length() -> None:
    body = b'{"text": "' + b"x" * MAX_BODY_BYTES + b'"}'
    response = client.post("/notes", content=body, headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert "larger than" in response.json()["detail"]


def test_body_without_content_length_is_counted_and_refused() -> None:
    """Sent in chunks with no Content-Length header: the bytes that arrive are counted instead."""

    def chunks() -> Iterator[bytes]:
        yield b'{"text": "'
        for _ in range(11):
            yield b"x" * 100_000
        yield b'"}'

    response = client.post("/notes", content=chunks(), headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_content_length_that_is_not_a_number_is_refused() -> None:
    response = client.post("/notes", content=b"{}", headers={"content-type": "application/json",
                                                             "content-length": "abc"})
    assert response.status_code == 400


def test_body_under_the_limit_still_reaches_validation() -> None:
    """A normal-size body goes through: here it fails the usual 422 check, not the size check."""
    assert client.post("/notes", json={"text": ""}).status_code == 422
