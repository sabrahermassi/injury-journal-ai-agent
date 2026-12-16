"""The prefix experiment, with a fake embedder: no Ollama, no real notes."""

from app.ask_notes.evaluation.pdf_prefix import VARIANTS, Row, Variant, load_fields, measure, ranking_key, winner
from app.ask_notes.evaluation.table_chunks import DocumentQuestion
from app.ask_notes.pdf_fields import DocumentFields
from app.ask_notes.pdf_layout import Item, Line

NO_FIELDS = dict.fromkeys(("doc_date", "doctor", "clinic", "diagnosis", "medications", "follow_ups", "body_part", "doc_type"))


def layouts() -> dict[str, list[Item]]:
    def line(text: str) -> Line:
        return Line(page=1, text=text, size=10.0, bold=False, top=100, bottom=111, in_margin=False)

    return {"a.pdf": [line("Suspected strain.")], "b.pdf": [line("Suspected strain.")]}  # the same text in two documents


def fields() -> dict[str, DocumentFields]:
    return {
        "a.pdf": DocumentFields.model_validate({**NO_FIELDS, "doctor": "Zed Zed Zed", "doc_type": "report"}),
        "b.pdf": DocumentFields.model_validate({**NO_FIELDS, "doctor": "Quincy", "doc_type": "letter"}),
    }


def fake_embed(texts: list[str]) -> list[list[float]]:
    """A text becomes a vector of letter counts, so a question that names a doctor ranks that document's chunk first."""
    return [[float(text.lower().count(letter)) for letter in "abcdefghijklmnopqrstuvwxyz"] for text in texts]


def question(document: str, text: str) -> DocumentQuestion:
    return DocumentQuestion(id="q1", question=text, expected_document=document, expected_pages=[1], expected_quote="Suspected strain.")


def run(variant: Variant, document: str, text: str) -> Row:
    return measure(variant, layouts(), fields(), [question(document, text)], fake_embed, lambda t: fake_embed([t])[0])


def row(variant: str, hit: float, mrr: float, shown: float) -> Row:
    return Row(variant, 10, hit, hit, mrr, shown, {})


def test_the_variants_start_with_no_header_so_a_header_has_to_earn_its_place() -> None:
    assert [variant.header for variant in VARIANTS] == [False, True, True]
    assert VARIANTS[2].with_body_part and not VARIANTS[1].with_body_part


def test_the_header_changes_which_document_the_search_finds_but_not_the_characters_shown() -> None:
    """Both documents hold the same sentence. Without a header the first one wins every tie; with one the doctor's name decides."""
    plain = run(VARIANTS[0], "b.pdf", "Quincy suspected strain")
    headed = run(VARIANTS[1], "b.pdf", "Quincy suspected strain")
    assert plain.ranks["q1"] == 2 and headed.ranks["q1"] == 1  # the header is what found it
    assert plain.chars_shown == headed.chars_shown == 2 * len("Suspected strain.")  # the model is shown the text, not the header


def test_a_quote_is_checked_on_the_chunk_text_not_on_the_header() -> None:
    """The doctor's name is in the header only: a question whose quote is that name finds nothing, though the header is embedded."""
    only_in_header = DocumentQuestion(id="q1", question="Zed", expected_document="a.pdf", expected_pages=[1], expected_quote="Zed Zed Zed")
    row = measure(VARIANTS[1], layouts(), fields(), [only_in_header], fake_embed, lambda t: fake_embed([t])[0])
    assert row.hit == 0.0 and row.ranks["q1"] is None
    assert run(VARIANTS[1], "a.pdf", "Zed").hit == 1.0  # the same search does find the quote that is in the text


def test_more_hits_beat_a_higher_mrr_which_beats_fewer_characters() -> None:
    assert winner([row("a", 0.5, 0.9, 100), row("b", 0.6, 0.1, 900)]).variant == "b"
    assert winner([row("a", 0.5, 0.2, 100), row("b", 0.5, 0.3, 900)]).variant == "b"
    assert winner([row("a", 0.5, 0.3, 900), row("b", 0.5, 0.3, 100)]).variant == "b"


def test_a_tie_keeps_the_first_variant_so_no_header_wins_unless_a_header_is_better() -> None:
    tied = [row("none", 0.5, 0.3, 100), row("spec", 0.5, 0.3, 100)]
    assert ranking_key(tied[0]) == ranking_key(tied[1])
    assert winner(tied).variant == "none"


def test_the_answer_file_gives_every_readable_pdf_valid_fields() -> None:
    from app.ask_notes.evaluation.table_chunks import readable_documents

    assert set(load_fields()) == set(readable_documents())
