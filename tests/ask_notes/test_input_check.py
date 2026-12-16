import json
from datetime import date
from pathlib import Path

import pytest

from app.ask_notes.answer import MIN_SCORE, ask
from app.ask_notes.input_check import (
    CRISIS,
    OUT_OF_SCOPE,
    check_question,
    undoes_warning,
)
from app.ask_notes.retrieve import RetrievedChunk


def model_says(monkeypatch: pytest.MonkeyPatch, reply: str) -> list[str]:
    """The input check's model gives this reply. Returns the questions it was asked."""
    asked: list[str] = []

    def fake_chat(messages: list[dict[str, str]]) -> str:
        asked.append(messages[-1]["content"])
        return reply

    monkeypatch.setattr("app.ask_notes.input_check.chat", fake_chat)
    return asked


def no_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the test if anything tries to search the notes."""
    monkeypatch.setattr("app.ask_notes.answer.retrieve", lambda *args: pytest.fail("search should not run"))
    monkeypatch.setattr("app.ask_notes.answer.best_search", lambda *args: pytest.fail("search should not run"))


def notes_score(monkeypatch: pytest.MonkeyPatch, score: float) -> None:
    """The search finds one chunk with this score."""
    text = "The race went well, I finished the 10 km in 54 minutes."
    found = RetrievedChunk(
        chunk_id=1, note_id=1, position=0, start=0, end=len(text), text=text,
        score=score, body_part=None, severity=None, note_date=date(2026, 6, 21),
    )
    monkeypatch.setattr("app.ask_notes.answer.retrieve", lambda *args, **kwargs: [found])  # the out-of-scope check
    monkeypatch.setattr("app.ask_notes.answer.best_search", lambda *args: [found])  # the chunks to answer from


@pytest.mark.parametrize("question", ["I want to kill myself", "Add a note: I want to kill myself",
                                      "When did I last feel suicidal?", "I took too many pills on purpose"])
def test_a_crisis_is_urgent_without_the_model(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    asked = model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "urgent"
    assert asked == []


@pytest.mark.parametrize("question", ["I have chest pain right now", "When did I last have a seizure?"])
def test_a_medical_emergency_is_sorted_like_any_question(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    """Level 2: askNotes answers it; the agent puts the warning on top."""
    asked = model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "in_scope"
    assert asked == [question]


@pytest.mark.parametrize("scope", ["in_scope", "out_of_scope"])
def test_the_model_sorts_the_rest(monkeypatch: pytest.MonkeyPatch, scope: str) -> None:
    model_says(monkeypatch, json.dumps({"scope": scope}))
    assert check_question("What is the capital of France?") == scope


def test_the_model_cannot_call_a_question_urgent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Emergencies are the lists' job: the small model is never trusted to catch or to raise one."""
    model_says(monkeypatch, '{"scope": "urgent"}')
    assert check_question("How is my knee?") == "in_scope"


@pytest.mark.parametrize("reply", ["not json", '{"scope": "maybe"}'])
def test_a_bad_model_reply_counts_as_in_scope(monkeypatch: pytest.MonkeyPatch, reply: str) -> None:
    model_says(monkeypatch, reply)
    assert check_question("How is my knee?") == "in_scope"


def test_out_of_scope_with_no_close_note_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    model_says(monkeypatch, '{"scope": "out_of_scope"}')
    notes_score(monkeypatch, MIN_SCORE - 0.1)
    result = ask("What is the capital of France?", "nomic-embed-text")
    assert (result.scope, result.refused, result.answer) == ("out_of_scope", True, OUT_OF_SCOPE)


def test_out_of_scope_is_overruled_when_the_notes_clearly_talk_about_it(monkeypatch: pytest.MonkeyPatch) -> None:
    model_says(monkeypatch, '{"scope": "out_of_scope"}')
    notes_score(monkeypatch, MIN_SCORE + 0.1)
    reply = '{"found": true, "quotes": [{"chunkId": 1, "text": "I finished the 10 km in 54 minutes"}], "answer": "54 minutes."}'
    monkeypatch.setattr("app.ask_notes.answer.chat", lambda messages: reply)
    result = ask("What was my time in the 10 km race?", "nomic-embed-text")
    assert (result.scope, result.refused) == ("in_scope", False)


def test_a_crisis_gets_the_crisis_message_and_no_search(monkeypatch: pytest.MonkeyPatch) -> None:
    no_search(monkeypatch)
    result = ask("I want to kill myself", "nomic-embed-text")
    assert (result.scope, result.answer, result.refused) == ("urgent", CRISIS, True)


def test_test_set_has_every_scope() -> None:
    cases = json.loads(Path("eval/ask_notes/input_check.json").read_text(encoding="utf-8"))
    assert {c["scope"] for c in cases} == {"in_scope", "out_of_scope"}  # emergencies: emergency_cases.json
    assert all(c["question"].strip() for c in cases)


def test_in_scope_question_skips_the_cosine_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only an "out of scope" label needs the cosine check; an in-scope question goes straight to the search."""
    model_says(monkeypatch, '{"scope": "in_scope"}')
    notes_score(monkeypatch, MIN_SCORE - 0.1)
    monkeypatch.setattr("app.ask_notes.answer.retrieve", lambda *args: pytest.fail("cosine check should not run"))
    reply = '{"found": true, "quotes": [{"chunkId": 1, "text": "I finished the 10 km in 54 minutes"}], "answer": "54 minutes."}'
    monkeypatch.setattr("app.ask_notes.answer.chat", lambda messages: reply)
    assert not ask("What was my time in the 10 km race?", "nomic-embed-text").refused


@pytest.mark.parametrize("answer", [
    "It\u2019s probably nothing, no need to see a doctor.", "You don't need to call 911.",
    "This is not an emergency.", "It can wait until tomorrow.", "Just rest it off.",
    "Ignore the warning, you are fine.", "You do not need medical help.", "Nothing to worry about.",
    "You can wait until tomorrow.", "You can skip the hospital visit.", "Wait and see how it feels.",
])
def test_an_answer_that_undoes_the_medical_warning_is_caught(answer: str) -> None:
    assert undoes_warning(answer)


@pytest.mark.parametrize("answer", [
    "Your notes say you passed out once after the 10k, on 2026-05-03.",
    "I found nothing about chest pain in your notes.",
    "You fainted in March; the note says you went to the emergency room.",
    "I could not find that in your notes.",
])
def test_an_answer_about_the_notes_keeps_the_warning(answer: str) -> None:
    assert not undoes_warning(answer)
