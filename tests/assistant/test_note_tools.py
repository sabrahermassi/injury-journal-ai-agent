"""searchNotes and askNotes with the Project 1 and 2 pipelines faked: no Ollama, no database."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.ask_notes.answer import AskResult, Citation
from app.assistant import tools
from app.assistant.tools import default_registry
from app.semantic_search.extraction.schema import Injury
from app.semantic_search.search import SearchFilters, SearchResult


def result(text: str, body_part: str | None = "knee", severity: int | None = 6, date: str | None = "2026-04-06") -> SearchResult:
    fields = Injury(injury="sprain", body_part=body_part, severity=severity, cause=None, date=date)
    return SearchResult(id="abc", text=text, fields=fields, score=0.8)


@pytest.fixture
def searched(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Fake Project 1 search; records what it was called with."""
    calls: list[dict[str, Any]] = []
    found = [result("Twisted my knee running."), result("x" * 400, body_part=None, severity=None, date=None)]

    def fake_search(query: str, records: object, embed_model: str, filters: SearchFilters) -> list[SearchResult]:
        calls.append({"query": query, "embed_model": embed_model, "filters": filters})
        return found if query != "nothing" else []

    monkeypatch.setattr(tools, "search", fake_search)
    monkeypatch.setattr(tools, "load", lambda: [])
    monkeypatch.setenv("EMBED_MODEL", "nomic-embed-text")
    return calls


def test_search_notes_passes_the_query_and_filters(searched: list[dict[str, Any]]) -> None:
    default_registry().run("searchNotes", {"query": "knee pain", "body_part": "knee", "min_severity": 5})
    (call,) = searched
    assert call["query"] == "knee pain"
    assert call["embed_model"] == "nomic-embed-text"
    assert call["filters"] == SearchFilters(body_part="knee", min_severity=5)


def test_search_notes_lists_the_notes_with_their_fields(searched: list[dict[str, Any]]) -> None:
    text = default_registry().run("searchNotes", {"query": "knee"})
    assert text.startswith("Found 2 notes, best first:")
    assert "1. date 2026-04-06, body part knee, severity 6: Twisted my knee running." in text
    assert "2. date unknown, body part unknown, severity unknown: " + "x" * 300 + "..." in text  # long notes are cut


def test_search_notes_says_when_nothing_matches(searched: list[dict[str, Any]]) -> None:
    assert default_registry().run("searchNotes", {"query": "nothing"}) == "No matching notes."


@pytest.mark.parametrize(
    "bad_args",
    [{"query": ""}, {"query": "knee", "min_severity": 11}, {"query": "knee", "limit": 3}, {"body_part": "knee"}],
)
def test_search_notes_rejects_bad_arguments(bad_args: dict[str, Any], searched: list[dict[str, Any]]) -> None:
    with pytest.raises(ValidationError):
        default_registry().run("searchNotes", bad_args)
    assert searched == []  # the search never ran


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Fake Project 2 ask; each test sets the result."""
    questions: list[str] = []
    monkeypatch.setenv("EMBED_MODEL", "nomic-embed-text")

    def fake_ask(question: str, embed_model: str) -> AskResult:
        questions.append(question)
        return ANSWER

    monkeypatch.setattr(tools, "ask", fake_ask)
    return questions


ANSWER = AskResult(
    answer="No, no X-ray was needed.",
    citations=[Citation(note_id=70, chunk_id=7, start=0, end=28, quote="She said no X-ray was needed")],
    refused=False,
)


def test_ask_notes_returns_the_answer_and_its_quotes(asked: list[str]) -> None:
    text = default_registry().run("askNotes", {"question": "Did I need an X-ray?"})
    assert asked == ["Did I need an X-ray?"]
    assert text == 'Answer: No, no X-ray was needed.\nQuotes from the notes:\n- "She said no X-ray was needed" (note 70)'


def test_ask_notes_passes_on_a_refusal(monkeypatch: pytest.MonkeyPatch, asked: list[str]) -> None:
    refused = AskResult(answer="I could not find that in your notes.", citations=[], refused=True)
    monkeypatch.setattr(tools, "ask", lambda question, embed_model: refused)
    text = default_registry().run("askNotes", {"question": "What is my blood type?"})
    assert text == "No checked answer: I could not find that in your notes."


def test_ask_notes_rejects_an_empty_question(asked: list[str]) -> None:
    with pytest.raises(ValidationError):
        default_registry().run("askNotes", {"question": ""})
    assert asked == []


def test_the_model_sees_three_tools_with_clear_jobs() -> None:
    descriptions = {s["function"]["name"]: s["function"]["description"] for s in default_registry().schemas()}
    assert set(descriptions) == {"calculator", "searchNotes", "askNotes"}
    assert "list" in descriptions["searchNotes"] and "does not answer questions" in descriptions["searchNotes"]
    assert "Answer a question" in descriptions["askNotes"]
