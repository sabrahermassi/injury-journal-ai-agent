import pytest

from app.ask_notes import answer
from app.ask_notes.evaluation import pdf_neighbours
from app.ask_notes.evaluation.pdf_neighbours import Case, check_models_answered, faithful_per_question, keep_neighbours, summarize
from app.ask_notes.evaluation.table_chunks import DocumentQuestion
from app.ask_notes.retrieve import RetrievedChunk
from app.core.model_call import ModelUnavailableError


def case(answered: bool, faithful: bool | None, cited: bool = True, chars: int = 100) -> Case:
    return Case("q", answered, faithful, cited, chars)


def test_faithfulness_counts_judged_answers_only_and_a_refusal_makes_no_claim() -> None:
    arm = summarize("a", [case(True, True), case(True, False), case(True, None), case(False, None, cited=False)])
    assert (arm.questions, arm.answered, arm.judged, arm.faithful, arm.faithfulness, arm.cited_right) == (4, 3, 2, 1, 0.5, 3)


def test_nothing_answered_is_zero_not_an_error() -> None:
    assert summarize("a", [case(False, None)]).faithfulness == 0.0
    assert summarize("a", []).chars == 0.0


def test_neighbours_stay_only_when_faithfulness_goes_up() -> None:
    low, high = summarize("low", [case(True, True), case(True, False)]), summarize("high", [case(True, True), case(True, True)])
    assert keep_neighbours(low, high) and not keep_neighbours(high, low) and not keep_neighbours(high, high)


def test_each_question_counts_the_runs_in_which_its_answer_was_faithful() -> None:
    runs = [[case(True, True), case(True, False)], [case(True, True), case(True, True)], [case(False, None), case(True, False)]]
    assert faithful_per_question(runs) == [2, 1]


def test_a_model_that_times_out_is_counted_and_does_not_stop_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def too_slow(*args: object, **kwargs: object) -> None:
        raise ModelUnavailableError("The language model is not responding. Is Ollama running?")

    monkeypatch.setattr(answer, "search_chunks", lambda *args: [])
    monkeypatch.setattr(answer, "answer_from_chunks", too_slow)
    question = DocumentQuestion(id="q1", question="?", expected_document="a.pdf", expected_pages=[1])
    assert pdf_neighbours.run_case(question) == Case("?", False, None, False, 0)  # no chunk: refused, nothing to time out

    chunk = RetrievedChunk(chunk_id=1, document_id=2, position=0, text="abc", score=1.0, body_part=None, severity=None, note_date=None)
    monkeypatch.setattr(answer, "search_chunks", lambda *args: [chunk])
    timed_out = pdf_neighbours.run_case(question)
    assert (timed_out.timed_out, timed_out.answered, timed_out.chars) == (True, False, 3)
    assert summarize("a", [timed_out]).timed_out == 1


def test_more_timeouts_than_without_never_keeps_the_neighbours_even_when_faithfulness_is_higher() -> None:
    without = summarize("without", [case(True, True), case(True, False)])
    with_ = summarize("with", [case(True, True), Case("q", False, None, False, 100, timed_out=True)])
    assert with_.faithfulness > without.faithfulness and not keep_neighbours(without, with_)


def test_a_run_where_every_answer_of_an_arm_timed_out_stops_with_a_message() -> None:
    dead = summarize("with", [Case("q", False, None, False, 100, timed_out=True)] * 2)
    with pytest.raises(SystemExit, match="Ollama"):
        check_models_answered([summarize("without", [case(True, True)]), dead])
    check_models_answered([summarize("without", [case(True, True)]), summarize("with", [case(True, True), Case("q", False, None, False, 1, timed_out=True)])])
