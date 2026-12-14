"""Experiment 5: the answer's text is pulled out of the model's JSON reply while it is still arriving."""

import json

import pytest

from app.ask_notes.stream_answer import AnswerField

QUOTES = [{"chunkId": 1, "text": 'She said: "no X-ray"; the "answer": "was no" in the note'}]


def reply(answer: str, answer_first: bool = False) -> str:
    parts = {"found": True, "quotes": QUOTES, "answer": answer}
    if answer_first:
        parts = {"found": True, "answer": answer, "quotes": QUOTES}
    return json.dumps(parts)


def streamed(text: str, size: int) -> str:
    field = AnswerField()
    return "".join(field.feed(text[i:i + size]) for i in range(0, len(text), size))


ANSWERS = [
    "No, she said no X-ray was needed.",
    'She said "rest" and\nthen "ice" \\ done',
    "Caf\u00e9 \u2192 ok",
    "Line one.\tTab.",
]


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("size", [1, 2, 3, 5, 11, 1000])
@pytest.mark.parametrize("answer_first", [False, True])
def test_the_answer_comes_out_whole_however_the_reply_is_cut(answer: str, size: int, answer_first: bool) -> None:
    assert streamed(reply(answer, answer_first), size) == answer


def test_a_non_ascii_answer_written_as_escapes_is_decoded() -> None:
    raw = json.dumps({"quotes": [], "answer": "Café → ok"}, ensure_ascii=True)
    assert "\\u00e9" in raw
    assert streamed(raw, 1) == "Café → ok"


def test_text_comes_out_before_the_reply_is_finished() -> None:
    field = AnswerField()
    raw = reply("The doctor said rest.")
    cut = raw.index("rest")
    assert field.feed(raw[:cut]) == "The doctor said "
    assert field.feed(raw[cut:]) == "rest."


def test_nothing_comes_out_until_the_answer_key_arrives() -> None:
    field = AnswerField()
    assert field.feed('{"found": true, "quotes": [{"chunkId": 1, "te') == ""
    assert field.feed('xt": "a note that says answer"}], "ans') == ""
    assert field.feed('wer": "Yes') == "Yes"


def test_a_quote_inside_a_quote_is_not_taken_for_the_answer() -> None:
    raw = json.dumps({"quotes": [{"chunkId": 1, "text": 'he wrote "answer": "fake" here'}], "answer": "Real."})
    assert streamed(raw, 4) == "Real."


def test_nothing_after_the_closing_quote_comes_out() -> None:
    field = AnswerField()
    assert field.feed('{"answer": "Done."') == "Done."
    assert field.feed(', "quotes": [{"chunkId": 1, "text": "more text"}]}') == ""


def test_a_reply_without_an_answer_gives_nothing() -> None:
    assert streamed('{"found": false, "answer": "", "quotes": []}', 3) == ""
    assert streamed("not json at all", 2) == ""


def test_half_of_an_emoji_is_left_out_of_the_draft() -> None:
    raw = json.dumps({"answer": "Ouch \U0001f600"}, ensure_ascii=True)
    assert streamed(raw, 1) == "Ouch "  # the checked answer, not the draft, carries the emoji
