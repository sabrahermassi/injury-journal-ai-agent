import pytest
from fastapi.testclient import TestClient

from app.api import app

client = TestClient(app)


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A fake ingest_note that records each note, so tests can check it was (or wasn't) called."""
    notes: list[str] = []

    def fake_ingest(text: str, model: str) -> dict[str, object]:
        notes.append(text)
        return {"note_id": 1, "created": True, "chunks": 1}

    monkeypatch.setattr("app.ask_notes.router.ingest_note", fake_ingest)
    monkeypatch.setenv("EMBED_MODEL", "nomic-embed-text")
    return notes


def test_nul_character_is_rejected_before_saving(saved: list[str]) -> None:
    assert client.post("/notes", json={"text": "knee\x00pain"}).status_code == 422
    assert saved == []


def test_removed_question_endpoints_are_gone() -> None:
    """Since Project 4.1 every question goes through /assistant/stream."""
    for path in ("/retrieve", "/ask", "/ask/stream"):
        assert client.post(path, json={"question": "knee"}).status_code == 404
