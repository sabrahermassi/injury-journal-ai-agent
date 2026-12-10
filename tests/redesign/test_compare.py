from datetime import date

import pytest

from app.ask_notes.retrieve import RetrievedChunk
from app.assistant.database import UnsafeQueryError
from app.redesign import compare
from app.redesign.compare import (
    GoldenCase,
    Outcome,
    cag_context,
    context_size,
    load_golden,
    matches,
    only_journal,
    report,
    run_cag,
    run_case,
    run_sql,
    strip_fences,
)


@pytest.mark.parametrize(
    ("answer", "expect", "ok"),
    [
        ("You hurt your lower back 3 times.", [["3", "three"]], True),
        ("Three times.", [["3", "three"]], True),
        ("It was 13 times.", [["3"]], False),  # whole words only
        ("On April 3, 2022.", [["april", "-04-"], ["3", "03"]], True),
        ("On 2022-04-03.", [["april", "-04-"], ["3", "03"]], True),
        ("In April.", [["april"], ["3"]], False),  # every group must match
        ("A volar plate sprain.", [["volar plate"]], True),
        ("Time: 1:52:40", [["1:52"]], True),
    ],
)
def test_matches(answer: str, expect: list[list[str]], ok: bool) -> None:
    assert matches(answer, expect) is ok


def test_forbidden_words_make_an_answer_wrong() -> None:
    answer = "You saw Dr. Okafor three times for the Achilles and once for a finger."
    assert matches(answer, [["3", "three"]])
    assert not matches(answer, [["3", "three"]], ["and once", "four"])


def test_every_right_answer_scores_as_right() -> None:
    for case in load_golden():
        assert matches(case.answer, case.expect, case.forbid), case.id


def test_the_golden_set_is_well_formed() -> None:
    cases = load_golden()
    assert len(cases) >= 60
    assert len({c.id for c in cases}) == len(cases)
    for case in cases:
        assert all(group and all(word.strip() for word in group) for group in case.expect), case.id


def test_context_size_fits_the_prompt() -> None:
    assert context_size(100) == 4_096
    assert context_size(7_000) == 8_192
    assert context_size(100_000) == 32_768


def test_strip_fences() -> None:
    assert strip_fences("```sql\nSELECT 1\n```") == "SELECT 1"
    assert strip_fences("SELECT 1") == "SELECT 1"


@pytest.mark.parametrize(
    "query",
    ["SELECT text FROM notes", "SELECT * FROM public.journal", "SELECT * FROM pg_user", "SELECT * FROM chunks"],
)
def test_only_journal_refuses_other_tables(query: str) -> None:
    with pytest.raises(UnsafeQueryError):
        only_journal(query)


def test_only_journal_ignores_words_in_quotes() -> None:
    query = "SELECT count(*) FROM journal WHERE text ILIKE '%notes%'"
    assert only_journal(query) == query


def test_cag_sends_every_note_in_order() -> None:
    sent: list[list[dict[str, str]]] = []

    def fake_call(messages: list[dict[str, str]]) -> str:
        sent.append(messages)
        return "Twice."

    outcome = run_cag("How many?", ["first note", "second note"], fake_call)
    system = sent[0][0]["content"]
    assert system.index("Note 1:\nfirst note") < system.index("Note 2:\nsecond note")
    assert sent[0][1] == {"role": "user", "content": "How many?"}
    assert (outcome.answer, outcome.calls) == ("Twice.", 1)
    assert outcome.context_tokens > 0
    assert cag_context(["a"]) == "Note 1:\na"


def test_sql_retries_once_then_answers_from_the_rows() -> None:
    replies = iter(["SELECT broken", "```sql\nSELECT count(*) AS n FROM journal\n```", "You wrote 40 notes."])
    sent: list[list[dict[str, str]]] = []

    def fake_call(messages: list[dict[str, str]]) -> str:
        sent.append(list(messages))
        return next(replies)

    def fake_select(query: str) -> tuple[list[str], list[tuple[object, ...]]]:
        if "broken" in query:
            raise UnsafeQueryError("bad")
        return ["n"], [(40,)]

    outcome = run_sql("How many notes?", fake_call, fake_select)
    assert outcome.answer == "You wrote 40 notes."
    assert outcome.calls == 3
    assert outcome.sql == ["SELECT broken", "SELECT count(*) AS n FROM journal"]
    assert outcome.error is None
    assert "40" in sent[2][0]["content"]


def test_sql_gives_up_after_two_failures() -> None:
    def fake_select(query: str) -> tuple[list[str], list[tuple[object, ...]]]:
        raise UnsafeQueryError("bad")

    outcome = run_sql("How many?", lambda messages: "SELECT x", fake_select)
    assert (outcome.calls, outcome.error) == (2, "UnsafeQueryError")


def test_a_crash_is_a_wrong_answer_and_the_report_adds_up() -> None:
    case = GoldenCase(id="q1", kind="count", question="How many?", answer="3", expect=[["3"]])

    def crash(question: str) -> Outcome:
        raise RuntimeError("model down")

    bad = run_case(case, "rag", crash)
    good = run_case(case, "cag", lambda q: Outcome(answer="3 times", calls=1, context_tokens=500))
    assert (bad.correct, bad.error) == (False, "RuntimeError")
    assert good.correct
    lines = report([bad, good])
    assert lines[0].startswith("rag: 0 of 1 right (0%)")
    assert lines[2].startswith("cag: 1 of 1 right (100%)")
    assert "about 500 tokens sent per question" in lines[2]


@pytest.mark.parametrize(("argv", "user"), [([], "synthetic"), (["--user", "synthetic-truth"], "synthetic-truth")])
def test_main_reads_the_chosen_users_notes(monkeypatch: pytest.MonkeyPatch, argv: list[str], user: str) -> None:
    asked: list[str] = []

    def no_notes(user_id: str = "synthetic") -> list[str]:
        asked.append(user_id)
        return []

    monkeypatch.setattr(compare, "all_notes", no_notes)
    monkeypatch.setattr("sys.argv", ["compare", *argv])
    with pytest.raises(SystemExit):
        compare.main()
    assert asked == [user]


def test_the_sql_prompt_has_no_example_values() -> None:
    assert "right knee" not in compare.WRITE_SQL
    assert "'%ankle%'" not in compare.WRITE_SQL


def test_ollama_call_uses_the_chosen_model(monkeypatch: pytest.MonkeyPatch) -> None:
    used: list[dict[str, object]] = []

    class FakeMessage:
        content = "ok"

    class FakeResponse:
        message = FakeMessage()

    class FakeClient:
        def __init__(self, host: str, timeout: float) -> None:
            pass

        def chat(self, **kwargs: object) -> FakeResponse:
            used.append(kwargs)
            return FakeResponse()

    monkeypatch.setattr(compare, "Client", FakeClient)
    monkeypatch.setenv("OLLAMA_URL", "http://fake")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:3b")
    assert compare.ollama_call([{"role": "user", "content": "hi"}], "qwen2.5:7b") == "ok"
    assert compare.ollama_call([{"role": "user", "content": "hi"}]) == "ok"
    assert [u["model"] for u in used] == ["qwen2.5:7b", "qwen2.5:3b"]


def test_ollama_call_caps_the_reply_and_the_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    class FakeMessage:
        content = "ok"

    class FakeResponse:
        message = FakeMessage()

    class FakeClient:
        def __init__(self, host: str, timeout: float) -> None:
            seen["timeout"] = timeout

        def chat(self, **kwargs: object) -> FakeResponse:
            seen["options"] = kwargs["options"]
            return FakeResponse()

    monkeypatch.setattr(compare, "Client", FakeClient)
    monkeypatch.setenv("OLLAMA_URL", "http://fake")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:3b")
    compare.ollama_call([{"role": "user", "content": "hi"}])
    assert seen["options"]["num_predict"] == compare.MAX_REPLY_TOKENS  # type: ignore[index]
    assert seen["timeout"] == compare.TIMEOUT_SECONDS


def test_a_timed_out_call_counts_as_wrong_and_the_run_goes_on() -> None:
    case = compare.GoldenCase(id="q99", kind="count", question="How many?", answer="3", expect=[["3"]])

    def stuck(question: str) -> compare.Outcome:
        raise TimeoutError

    result = compare.run_case(case, "sql", stuck)
    assert not result.correct
    assert result.error == "TimeoutError"


def test_injuries_split_one_body_part_by_the_gap_between_notes() -> None:
    rows = [(date(2021, 4, 10), "lower back", 7), (date(2021, 4, 25), "lower back", 1),
            (date(2022, 3, 19), "lower back", 4), (date(2021, 4, 12), "right wrist", None),
            (None, "lower back", 5), (date(2021, 5, 1), None, 2)]
    found = compare.injuries(rows)
    assert [(i.body_part, len(i.pains)) for i in found] == [("lower back", 2), ("right wrist", 1), ("lower back", 1)]


def test_summary_counts_and_averages_in_code() -> None:
    rows = [(date(2021, 4, 10), "lower back", 7), (date(2021, 4, 12), "lower back", 6),
            (date(2021, 4, 17), "lower back", 3), (date(2021, 4, 25), "lower back", 1),
            (date(2022, 3, 19), "lower back", 4), (date(2022, 3, 20), None, None), (None, None, None)]
    summary = compare.build_summary(rows)
    assert "1. lower back, 2021-04-10 to 2021-04-25, 4 notes, worst 7, average 4.25." in summary
    assert "2. lower back, 2022-03-19 to 2022-03-19, 1 note, worst 4, average 4." in summary
    assert "Notes per year: 2021: 4, 2022: 2" in summary
    assert "Notes per month: 2021-04: 4, 2022-03: 2" in summary
    assert "Average pain in 2021, over the 4 notes that give one: 4.25" in summary
    assert "Notes without a date: 1" in summary


def test_summary_strategy_sends_the_summary_and_every_note() -> None:
    sent: list[list[dict[str, str]]] = []

    def call(messages: list[dict[str, str]]) -> str:
        sent.append(messages)
        return "3 times"

    outcome = compare.run_summary("How many times?", ["first note", "second note"], "1. lower back", call)
    system = sent[0][0]["content"]
    assert outcome.answer == "3 times"
    assert outcome.calls == 1
    assert system.index("1. lower back") < system.index("Note 1:\nfirst note") < system.index("Note 2:\nsecond note")


def passage(number: int) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=number, note_id=number, position=0, start=0, end=1, text=f"passage {number}",
                          score=0.01, body_part=None, severity=None, note_date=None)


def test_rag_best_sends_the_top_5_with_no_cutoff() -> None:
    sent: list[str] = []
    asked: list[int] = []

    class FakeSearch:
        def search(self, question: str, top_k: int) -> list[RetrievedChunk]:
            asked.append(top_k)
            return [passage(n) for n in range(1, top_k + 1)]

    def call(messages: list[dict[str, str]]) -> str:
        sent.append(messages[0]["content"])
        return "ok"

    outcome = compare.run_rag_best("Where?", call, FakeSearch())
    assert asked == [compare.TOP_K]
    assert outcome.answer == "ok"
    assert "passage 1" in sent[0] and f"passage {compare.TOP_K}" in sent[0]  # low scores still go in


def test_rag_best_with_nothing_found_makes_no_model_call() -> None:
    class EmptySearch:
        def search(self, question: str, top_k: int) -> list[RetrievedChunk]:
            return []

    def call(messages: list[dict[str, str]]) -> str:
        raise AssertionError("no call expected")

    assert compare.run_rag_best("Where?", call, EmptySearch()).answer == "I could not find that in your notes."


@pytest.mark.parametrize(("reply", "route"), [
    ("read_all", "cag"), ("Read all.", "cag"), ("search", "rag-best"), ("I am not sure", "rag-best"),
])
def test_pick_route(reply: str, route: str) -> None:
    assert compare.pick_route(reply) == route


class OnePassage:
    def search(self, question: str, top_k: int) -> list[RetrievedChunk]:
        return [passage(1)]


def test_combo_routes_to_cag_and_counts_both_calls() -> None:
    replies = iter(["read_all", "Ines said rest."])
    sent: list[str] = []

    def call(messages: list[dict[str, str]]) -> str:
        sent.append(messages[0]["content"])
        return next(replies)

    outcome = compare.run_combo("What did Ines say?", call, OnePassage(), ["note one"])
    assert (outcome.route, outcome.calls, outcome.answer) == ("cag", 2, "Ines said rest.")
    assert "Note 1:\nnote one" in sent[1]


def test_combo_routes_to_search() -> None:
    replies = iter(["search", "Twice."])

    def call(messages: list[dict[str, str]]) -> str:
        return next(replies)

    outcome = compare.run_combo("How many times?", call, OnePassage(), ["note one"])
    assert (outcome.route, outcome.calls, outcome.answer) == ("rag-best", 2, "Twice.")


def test_report_counts_the_routes() -> None:
    def result(route: str) -> compare.CaseResult:
        return compare.CaseResult("q01", "count", "combo", True, 1.0, 2, 10, "a", None, [], route)

    lines = compare.report([result("cag"), result("rag-best"), result("rag-best")])
    assert lines[-1] == "  routes: cag 1, rag-best 2"
