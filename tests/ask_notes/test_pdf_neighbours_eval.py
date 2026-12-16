from app.ask_notes.evaluation.pdf_neighbours import Case, faithful_per_question, keep_neighbours, summarize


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
