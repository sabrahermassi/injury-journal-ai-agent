"""The search header in front of a PDF chunk: built from the fields and the section title, never saved with the chunk."""

import pytest

from app.ask_notes.evaluation.table_chunks import readable_documents
from app.ask_notes.pdf_check import check_pdf
from app.ask_notes.pdf_chunker import PdfChunk, chunk_pdf
from app.ask_notes.pdf_fields import DocumentFields
from app.ask_notes.pdf_prefix import search_header, texts_to_embed


def fields(**changes: str | None) -> DocumentFields:
    base: dict[str, str | None] = {
        "doc_date": "2024-03-12", "doctor": "Dr. X", "clinic": "Riverbend Clinic", "diagnosis": None,
        "medications": None, "follow_ups": None, "body_part": "left knee", "doc_type": "report",
    }  # fmt: skip
    return DocumentFields.model_validate({**base, **changes})


def chunk(position: int, text: str, title: str | None = "Findings") -> PdfChunk:
    return PdfChunk(position, 1, title, "text", text)


def test_the_header_is_the_example_in_the_spec() -> None:
    assert search_header(fields(), "Findings") == "Report 2024-03-12 | Dr. X | Findings"


@pytest.mark.parametrize(
    ("changes", "section", "expected"),
    [
        ({"doc_type": None}, "Findings", "2024-03-12 | Dr. X | Findings"),
        ({"doc_date": None}, "Findings", "Report | Dr. X | Findings"),
        ({"doctor": None}, "Findings", "Report 2024-03-12 | Findings"),
        ({}, None, "Report 2024-03-12 | Dr. X"),
        ({"doc_type": None, "doc_date": None, "doctor": None}, None, ""),
    ],
)
def test_a_part_the_document_does_not_say_is_left_out_with_no_empty_slot(changes: dict[str, str | None], section: str | None, expected: str) -> None:
    assert search_header(fields(**changes), section) == expected


def test_the_type_words_read_like_a_title() -> None:
    assert [search_header(fields(doc_type=kind, doc_date=None, doctor=None), None) for kind in ("report", "letter", "lab_result")] == ["Report", "Letter", "Lab result"]


def test_the_body_part_is_added_only_when_asked_and_only_when_the_document_has_one() -> None:
    assert search_header(fields(), "Findings") == "Report 2024-03-12 | Dr. X | Findings"
    assert search_header(fields(), "Findings", with_body_part=True) == "Report 2024-03-12 | Dr. X | left knee | Findings"
    assert search_header(fields(body_part=None), "Findings", with_body_part=True) == "Report 2024-03-12 | Dr. X | Findings"


def test_the_clinic_and_the_diagnosis_are_not_in_the_header() -> None:
    """Only the parts the spec names: the clinic and the diagnosis are not in it."""
    header = search_header(fields(diagnosis="Meniscus strain"), "Findings", with_body_part=True)
    assert "Riverbend" not in header and "Meniscus" not in header


def test_each_text_gets_its_own_header_above_the_chunk_text_in_the_same_order() -> None:
    chunks = [chunk(0, "Suspected strain.", "Diagnosis"), chunk(1, "Return in four weeks.", "Plan"), chunk(2, "No heading here.", None)]
    assert texts_to_embed(fields(), chunks) == [
        "Report 2024-03-12 | Dr. X | Diagnosis\nSuspected strain.",
        "Report 2024-03-12 | Dr. X | Plan\nReturn in four weeks.",
        "Report 2024-03-12 | Dr. X\nNo heading here.",
    ]


def test_a_document_with_nothing_to_say_embeds_the_chunk_text_alone() -> None:
    empty = fields(doc_type=None, doc_date=None, doctor=None)
    assert texts_to_embed(empty, [chunk(0, "Text.", None)]) == ["Text."]


def test_the_chunks_are_not_changed_so_the_header_is_never_saved_or_quoted() -> None:
    chunks = [chunk(0, "Suspected strain.")]
    texts_to_embed(fields(), chunks)
    assert chunks == [chunk(0, "Suspected strain.")]  # the text a quote is checked against has no header


def test_the_patient_name_cannot_get_into_the_header() -> None:
    """The fields have no place for it: a "patient" key from a model is ignored."""
    with_name = DocumentFields.model_validate({**fields().model_dump(), "patient": "Alex Sample"})
    assert "Alex" not in search_header(with_name, "Findings", with_body_part=True)


@pytest.mark.parametrize("title", ["Patient: Alex Sample", "PATIENT NAME: May Smith", "Patient: Alex Sample Date: 12 March 2024"])
def test_a_section_title_that_holds_the_patients_name_is_left_out_of_the_header(title: str) -> None:
    header = search_header(fields(), title, with_body_part=True)
    assert header == "Report 2024-03-12 | Dr. X | left knee" and "Alex" not in header and "Smith" not in header


@pytest.mark.parametrize("title", ["Findings", "Patient: Left knee pain", "Patient history"])
def test_an_ordinary_section_title_stays_in_the_header(title: str) -> None:
    assert search_header(fields(), title).endswith(f"| {title}")


def test_the_name_in_a_title_cannot_reach_the_text_to_embed() -> None:
    texts = texts_to_embed(fields(), [chunk(0, "Pain on the left.", "Patient: Alex Sample")])
    assert texts == ["Report 2024-03-12 | Dr. X\nPain on the left."]


def test_positions_run_from_0_with_no_gap_so_a_neighbour_is_position_minus_or_plus_one() -> None:
    """No neighbour columns exist: the next chunk of a document is position + 1 (see data-model.md, chunks)."""
    documents = readable_documents()
    assert documents  # the 15 fake PDFs
    for name, data in documents.items():
        chunks = chunk_pdf(check_pdf(data).layout)
        assert [c.position for c in chunks] == list(range(len(chunks))), name
        assert all(c.page >= 1 and c.kind in ("text", "table") for c in chunks), name
