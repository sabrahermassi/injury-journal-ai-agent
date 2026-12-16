"""The document questions (eval/redesign/documents/questions.json) match the fake PDFs they were written for."""

import json
from pathlib import Path

import pytest

from app.ask_notes.evaluation.table_chunks import DocumentQuestion, normalised, quotes_of
from app.ask_notes.pdf_check import check_pdf
from app.ask_notes.pdf_chunker import chunk_pdf

DOCUMENTS = Path(__file__).parents[2] / "eval" / "redesign" / "documents"
RAW = json.loads((DOCUMENTS / "questions.json").read_text(encoding="utf-8"))["questions"]
ANSWERABLE = [DocumentQuestion.model_validate(item) for item in RAW if item["answerable"] and item["type"] != "notes_and_documents"]
LONG_PDFS = ("16-lumbar-rehabilitation.pdf", "17-shoulder-operation.pdf", "18-hip-letter-long.pdf")


def test_there_are_21_questions_and_the_answerable_ones_name_a_document_page_and_quote() -> None:
    assert len(RAW) == 21 and len({item["id"] for item in RAW}) == 21
    assert len(ANSWERABLE) == 15  # q10 is checked with the notes, not here
    assert all(question.expected_pages and quotes_of(question) for question in ANSWERABLE)


@pytest.mark.parametrize("question", ANSWERABLE, ids=lambda question: question.id)
def test_every_expected_quote_is_in_the_cleaned_text_of_an_expected_page(question: DocumentQuestion) -> None:
    layout = check_pdf((DOCUMENTS / question.expected_document).read_bytes()).layout
    on_pages = [normalised(chunk.text) for page in question.expected_pages for chunk in chunk_pdf([item for item in layout if item.page == page], max_chars=10**9)]
    whole = [normalised(chunk.text) for chunk in chunk_pdf(layout, max_chars=10**9)]
    for quote in quotes_of(question):
        wanted = normalised(quote)
        assert any(wanted in text for text in on_pages), f"{question.id}: not on an expected page"
        assert any(wanted in text for text in whole), f"{question.id}: not in any chunk of the document"


def test_the_three_long_pdfs_have_sections_that_the_chunk_sizes_cut_differently() -> None:
    lengths = []
    for name in LONG_PDFS:
        chunks = chunk_pdf(check_pdf((DOCUMENTS / name).read_bytes()).layout, max_chars=10**9)
        lengths += [len(chunk.text) for chunk in chunks]
    assert sum(length > 2400 for length in lengths) >= 4  # cut at 800, 1600 and 2400 characters
    assert sum(800 < length <= 1600 for length in lengths) >= 2  # cut at 800 characters only
