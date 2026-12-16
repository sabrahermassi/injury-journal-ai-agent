"""The chunk size experiment, with a fake embedder: no Ollama, no real notes."""

import math
import re
from types import SimpleNamespace

import pytest

from app.ask_notes.evaluation import chunk_size
from app.ask_notes.evaluation.chunk_size import NO_LIMIT, Row, Setting, answerable_questions, best_of, caching, measure, ranking_key, winner
from app.ask_notes.evaluation.table_chunks import DocumentQuestion
from app.ask_notes.pdf_layout import Item, Line

SENTENCES = [f"Fact {n:02d} is fine." for n in range(1, 9)]  # eight sentences of 19 characters


def layouts() -> dict[str, list[Item]]:
    body = Line(page=1, text=" ".join(SENTENCES), size=10.0, bold=False, top=100, bottom=111, in_margin=False)
    other = Line(page=1, text="Nothing about the topic is written here at all.", size=10.0, bold=False, top=100, bottom=111, in_margin=False)
    return {"a.pdf": [body], "b.pdf": [other]}


def question(id: str, quote: str, document: str = "a.pdf") -> DocumentQuestion:
    return DocumentQuestion(id=id, question=quote, expected_document=document, expected_pages=[1], expected_quote=quote)


def fake_embed(texts: list[str]) -> list[list[float]]:
    """A text becomes a vector of letter counts: a question that is a quote ranks the chunk holding that quote first."""
    return [[float(text.lower().count(letter)) for letter in "abcdefghijklmnopqrstuvwxyz0123456789"] for text in texts]


def run(setting: Setting, questions: list[DocumentQuestion], limit: int = 1000, tokens: int = 5) -> Row:
    return measure("m", setting, layouts(), questions, fake_embed, lambda text: fake_embed([text])[0], lambda text: tokens, limit)


def test_the_experiment_covers_the_sizes_and_overlaps_the_hub_names() -> None:
    assert chunk_size.SIZES == (800, 1600, 2400) and chunk_size.OVERLAPS == (0.0, 0.1, 0.2)
    assert len(chunk_size.SETTINGS) == 9 and chunk_size.MODELS[0] == "nomic-embed-text"
    assert Setting(1600, 0.1).label == "1600 / 10%" and Setting(NO_LIMIT, 0.0).label == "no limit / 0%"


def test_only_questions_with_an_answer_are_used() -> None:
    raw = [
        {"id": "q1", "question": "?", "answerable": True, "expected_document": "a.pdf", "expected_pages": [1], "expected_quote": "x"},
        {"id": "q2", "question": "?", "answerable": False, "why": "no document says it"},
    ]
    assert [q.id for q in answerable_questions(raw)] == ["q1"]


def test_a_question_whose_quote_is_in_the_top_chunk_scores_a_hit_with_reciprocal_rank_one() -> None:
    row = run(Setting(NO_LIMIT, 0.0), [question("q1", SENTENCES[0])])
    assert (row.hit, row.recall, row.mrr, row.ranks) == (1.0, 1.0, 1.0, {"q1": 1})
    assert row.chunks == 2 and row.longest_chars == len(" ".join(SENTENCES))


def test_a_question_without_an_expected_quote_is_refused() -> None:
    with pytest.raises(ValueError):
        run(Setting(NO_LIMIT, 0.0), [DocumentQuestion(id="q1", question="?", expected_document="a.pdf", expected_pages=[1])])


def test_a_quote_in_the_wrong_document_does_not_count() -> None:
    row = run(Setting(NO_LIMIT, 0.0), [question("q1", SENTENCES[0], document="b.pdf")])
    assert (row.hit, row.recall, row.mrr, row.ranks) == (0.0, 0.0, 0.0, {"q1": None})


def ordered_embed(texts: list[str]) -> list[list[float]]:
    """"Fact 0N" gets an angle that grows with N, the question "Fact 00" points at angle 0: chunk 1 is closest, then 2, ... Other text is far."""
    vectors = []
    for text in texts:
        number = re.search(r"Fact 0(\d)", text)
        vectors.append([math.cos(int(number.group(1)) * 0.2), math.sin(int(number.group(1)) * 0.2)] if number else [-1.0, 0.0])
    return vectors


@pytest.mark.parametrize(("quote", "place", "hit", "mrr"), [(SENTENCES[0], 1, 1.0, 1.0), (SENTENCES[4], 5, 1.0, 0.2), (SENTENCES[5], 6, 0.0, 0.0), (SENTENCES[7], 8, 0.0, 0.0)])
def test_only_a_relevant_chunk_in_the_top_five_is_a_hit_and_its_place_is_recorded_anyway(quote: str, place: int, hit: float, mrr: float) -> None:
    asked = DocumentQuestion(id="q1", question="Fact 00 is fine.", expected_document="a.pdf", expected_pages=[1], expected_quote=quote)
    row = measure("m", Setting(19, 0.0), layouts(), [asked], ordered_embed, lambda text: ordered_embed([text])[0], lambda text: 5, 1000)
    assert row.ranks == {"q1": place} and (row.hit, row.mrr) == (hit, mrr)


def test_recall_counts_the_quotes_found_and_the_reciprocal_rank_the_first_relevant_chunk() -> None:
    two = DocumentQuestion(id="q8", question=SENTENCES[0], expected_document="a.pdf", expected_pages=[1], expected_quotes=[{"page": 1, "quote": SENTENCES[0]}, {"page": 2, "quote": "Not in the text at all."}])  # type: ignore[list-item]
    row = run(Setting(NO_LIMIT, 0.0), [two])
    assert (row.hit, row.recall, row.mrr) == (1.0, 0.5, 1.0)


def test_overlap_adds_characters_and_none_adds_nothing() -> None:
    plain = run(Setting(60, 0.0), [question("q1", SENTENCES[0])])
    overlapped = run(Setting(60, 0.4), [question("q1", SENTENCES[0])])
    assert plain.extra_chars == 0.0
    assert overlapped.extra_chars > 0 and overlapped.chunks > plain.chunks


def test_a_chunk_that_reaches_the_input_limit_marks_the_row_truncated() -> None:
    """Ollama counts after cutting, so a count equal to the limit means the text was cut."""
    assert run(Setting(NO_LIMIT, 0.0), [question("q1", SENTENCES[0])], limit=512, tokens=512).truncated
    assert not run(Setting(NO_LIMIT, 0.0), [question("q1", SENTENCES[0])], limit=512, tokens=511).truncated


def row(model: str = "nomic-embed-text", max_chars: int = 800, overlap: float = 0.0, hit: float = 1.0, mrr: float = 1.0, shown: float = 100.0, chunks: int = 10, truncated: bool = False) -> Row:
    return Row(model, Setting(max_chars, overlap).label, max_chars, overlap, chunks, 50.0, 100, 0.0, 20, truncated, hit, hit, mrr, shown, {})


def test_more_hits_beat_a_higher_mrr_and_a_higher_mrr_beats_fewer_characters() -> None:
    assert ranking_key(row(hit=0.9, mrr=0.5)) < ranking_key(row(hit=0.8, mrr=0.9))
    assert ranking_key(row(hit=0.8, mrr=0.6)) < ranking_key(row(hit=0.8, mrr=0.5, shown=1.0))
    assert ranking_key(row(shown=50.0)) < ranking_key(row(shown=60.0))
    assert ranking_key(row(chunks=9)) < ranking_key(row(chunks=10))


def test_a_truncated_row_and_the_reference_row_never_win() -> None:
    best = row(max_chars=1600, hit=0.7)
    rows = [row(max_chars=800, hit=1.0, truncated=True), row(max_chars=NO_LIMIT, hit=1.0), best]
    assert best_of(rows) is best
    assert best_of([rows[0], rows[1]]) is None


def test_a_tie_keeps_the_first_setting_and_the_first_model() -> None:
    small, large = row(max_chars=800), row(max_chars=1600)
    assert best_of([small, large]) is small
    nomic, other = row("nomic-embed-text"), row("mxbai-embed-large")
    assert winner([nomic, other]) is nomic
    assert winner([other, nomic]) is other  # the rows come in the order of MODELS, so the order is the tie-break


def test_another_model_wins_only_if_it_scores_better() -> None:
    nomic, better = row("nomic-embed-text", hit=0.8), row("mxbai-embed-large", hit=0.9)
    assert winner([nomic, better]) is better
    assert winner([row(truncated=True)]) is None


def test_each_distinct_text_is_embedded_once_and_the_order_is_kept() -> None:
    calls: list[list[str]] = []

    def embed(texts: list[str]) -> list[list[float]]:
        calls.append(texts)
        return [[float(len(text))] for text in texts]

    cached = caching(embed)
    assert cached(["aa", "b", "aa"]) == [[2.0], [1.0], [2.0]]
    assert cached(["b", "ccc"]) == [[1.0], [3.0]]
    assert calls == [["aa", "b"], ["ccc"]]


@pytest.mark.parametrize("setting", chunk_size.SETTINGS)
def test_every_setting_is_accepted_by_the_chunker(setting: Setting) -> None:
    assert chunk_size.chunks_of(layouts(), setting)


def test_a_shorter_chunk_with_more_tokens_than_the_limit_marks_the_row_truncated() -> None:
    """The longest chunk by characters is not always the one with the most tokens."""
    longest = max((chunk.text for _, chunk in chunk_size.chunks_of(layouts(), Setting(60, 0.0))), key=len)
    asked = [question("q1", SENTENCES[0])]
    count = lambda text: 10 if text == longest else 600  # noqa: E731
    row = measure("m", Setting(60, 0.0), layouts(), asked, fake_embed, lambda text: fake_embed([text])[0], count, 512)
    assert row.longest_tokens == 10 and row.truncated


class FakeOllama:
    """Stands in for ollama.Client: records the texts it was asked to count, and cuts every text at `keeps` tokens."""

    def __init__(self, context: int | None, keeps: int | None) -> None:
        self.context, self.keeps, self.inputs = context, keeps, []  # type: ignore[var-annotated]

    def show(self, model: str) -> SimpleNamespace:
        return SimpleNamespace(modelinfo={"general.architecture": "x", "x.context_length": self.context})

    def embed(self, model: str, input: str) -> SimpleNamespace:  # noqa: A002
        self.inputs.append(input)
        return SimpleNamespace(prompt_eval_count=None if self.keeps is None else min(self.keeps, len(input)))


def fake_client(monkeypatch: pytest.MonkeyPatch, context: int, keeps: int | None) -> FakeOllama:
    client = FakeOllama(context, keeps)
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.test")
    monkeypatch.setattr(chunk_size, "Client", lambda **_: client)
    return client


def test_the_input_limit_is_the_smaller_of_the_context_length_and_what_a_very_long_text_keeps(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_client(monkeypatch, context=512, keeps=256)
    assert chunk_size.ollama_limits("all-minilm")[0] == 256  # the context length says more than the model keeps
    fake_client(monkeypatch, context=2048, keeps=5000)
    assert chunk_size.ollama_limits("nomic-embed-text")[0] == 2048


def test_the_token_count_uses_the_document_prefix_of_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    client = fake_client(monkeypatch, context=2048, keeps=5000)
    _, count = chunk_size.ollama_limits("nomic-embed-text")
    client.inputs.clear()
    assert count("A short chunk.") == len("search_document: A short chunk.")
    assert client.inputs == ["search_document: A short chunk."]
    _, count = chunk_size.ollama_limits("all-minilm")  # no prefix for this model
    client.inputs.clear()
    count("A short chunk.")
    assert client.inputs == ["A short chunk."]


def test_a_missing_token_count_is_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_client(monkeypatch, context=2048, keeps=None)
    limit, count = chunk_size.ollama_limits("nomic-embed-text")
    assert (limit, count("A chunk.")) == (0, 0)
