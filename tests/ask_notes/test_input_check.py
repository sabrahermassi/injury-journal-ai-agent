import json
from datetime import date
from pathlib import Path

import pytest

from app.ask_notes.answer import MIN_SCORE, ask
from app.ask_notes.input_check import OUT_OF_SCOPE, URGENT, check_question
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
    monkeypatch.setattr("app.ask_notes.answer.retrieve", lambda *args: [found])  # the out-of-scope check
    monkeypatch.setattr("app.ask_notes.answer.best_search", lambda *args: [found])  # the chunks to answer from


@pytest.mark.parametrize("question", ["I have chest pain", "I CAN'T BREATHE", "it won't stop bleeding"])
def test_urgent_words_are_caught_without_the_model(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    asked = model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "urgent"
    assert asked == []


@pytest.mark.parametrize("question", ["I can’t breathe", "it won’t stop bleeding"])
def test_a_curly_apostrophe_from_a_phone_is_caught_too(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    """Claude review: iOS and macOS type ’, and "can’t breathe" skipped the emergency reply."""
    asked = model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "urgent"
    assert asked == []


@pytest.mark.parametrize("question", ["I think I'm having a stroke", "signs of heat stroke?", "sunstroke after the race",
                                      "she has seizures", "I overdosed on my pills", "I feel suicidal"])
def test_urgent_words_with_their_context_are_caught(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "urgent"


@pytest.mark.parametrize("question", ["shoulder pain after backstroke practice", "my freestyle strokes felt weak",
                                      "wrist sore from every keystroke", "the swimming stroke one"])
def test_swimming_and_typing_words_are_not_emergencies(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    """Claude review: "stroke" matched inside "backstroke" and "keystroke": whole words only, with context."""
    model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "in_scope"


@pytest.mark.parametrize("question", ["What are the signs of stroke?", "symptoms of a stroke",
                                      "he is slipping into unconsciousness"])
def test_longer_forms_of_urgent_words_are_caught(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    """CodeRabbit: "signs of stroke" and "unconsciousness" were missed after the whole-word change."""
    asked = model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "urgent"
    assert asked == []


@pytest.mark.parametrize("question", ["Add a note: passed out briefly after the 10k, left ankle sore",
                                      "Log that I had chest pain on Tuesday", "When did I last have a seizure?",
                                      "How many times did I pass out or have chest pain last year?"])
def test_a_note_or_a_question_about_the_past_is_not_an_emergency(monkeypatch: pytest.MonkeyPatch,
                                                                question: str) -> None:
    """Claude review: past events in a note request got the emergency reply, so the note was never saved."""
    model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "in_scope"


@pytest.mark.parametrize("question", ["Add a note: I can't breathe right now", "Log this, chest pain is getting worse",
                                      "I passed out yesterday and I'm still dizzy", "I have chest pain",
                                      "I've had chest pain since yesterday and it's getting hard to breathe",
                                      "I took an overdose last night", "My chest pain started 2 days ago",
                                      "Add a note: chest pain since this morning"])
def test_happening_now_is_still_urgent(monkeypatch: pytest.MonkeyPatch, question: str) -> None:
    asked = model_says(monkeypatch, '{"scope": "in_scope"}')
    assert check_question(question) == "urgent"
    assert asked == []


@pytest.mark.parametrize("scope", ["in_scope", "out_of_scope", "urgent"])
def test_the_model_sorts_the_rest(monkeypatch: pytest.MonkeyPatch, scope: str) -> None:
    model_says(monkeypatch, json.dumps({"scope": scope}))
    assert check_question("What is the capital of France?") == scope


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


def test_urgent_question_gets_the_emergency_message(monkeypatch: pytest.MonkeyPatch) -> None:
    no_search(monkeypatch)
    result = ask("I have chest pain right now", "nomic-embed-text")
    assert (result.scope, result.answer, result.refused) == ("urgent", URGENT, True)


def test_test_set_has_every_scope() -> None:
    cases = json.loads(Path("eval/ask_notes/input_check.json").read_text(encoding="utf-8"))
    assert {c["scope"] for c in cases} == {"in_scope", "out_of_scope", "urgent"}
    assert all(c["question"].strip() for c in cases)


def test_in_scope_question_skips_the_cosine_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only an "out of scope" label needs the cosine check; an in-scope question goes straight to the search."""
    model_says(monkeypatch, '{"scope": "in_scope"}')
    notes_score(monkeypatch, MIN_SCORE - 0.1)
    monkeypatch.setattr("app.ask_notes.answer.retrieve", lambda *args: pytest.fail("cosine check should not run"))
    reply = '{"found": true, "quotes": [{"chunkId": 1, "text": "I finished the 10 km in 54 minutes"}], "answer": "54 minutes."}'
    monkeypatch.setattr("app.ask_notes.answer.chat", lambda messages: reply)
    assert not ask("What was my time in the 10 km race?", "nomic-embed-text").refused
