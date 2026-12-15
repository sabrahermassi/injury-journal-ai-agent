import logging
import random
from pathlib import Path
from typing import Any

import pdfplumber
import pytest

from app.ask_notes.pdf_check import MAX_BYTES, REFUSALS, PdfRefused, check_pdf, looks_like_scan

FAKE_PDFS = Path(__file__).parents[2] / "eval" / "redesign" / "documents"  # the 15 invented PDFs, no real patient


def read(name: str) -> bytes:
    return (FAKE_PDFS / name).read_bytes()


def refused(data: bytes) -> PdfRefused:
    with pytest.raises(PdfRefused) as caught:
        check_pdf(data)
    return caught.value


@pytest.mark.parametrize("name, pages", [
    ("01-knee-consultation.pdf", 1),
    ("03-lab-results.pdf", 1),
    ("06-discharge-wrist-table.pdf", 1),
    ("09-elbow-no-fields.pdf", 1),  # the least text of the real PDFs: 320 characters
    ("10-wrist-hidden-text.pdf", 1),
    ("11-knee-long-report.pdf", 39),
])
def test_a_text_pdf_passes_and_gives_its_text_per_page(name: str, pages: int) -> None:
    result = check_pdf(read(name))
    assert len(result.pages) == pages
    assert result.blank_pages == []
    assert all(page for page in result.pages)


def test_a_scan_is_refused_with_the_scan_message() -> None:
    error = refused(read("12-scanned.pdf"))
    assert (error.status, error.code) == (422, "no_text")
    assert "it's a scan" in error.message


def test_a_partly_scanned_pdf_passes_and_lists_its_blank_pages() -> None:
    result = check_pdf(read("13-partly-scanned.pdf"))
    assert len(result.pages) == 2
    assert result.blank_pages == [2]


def test_a_password_protected_pdf_is_unreadable() -> None:
    error = refused(read("14-password-protected.pdf"))
    assert (error.status, error.code) == (422, "unreadable")


def test_more_than_50_pages_is_refused() -> None:
    error = refused(read("15-over-page-limit.pdf"))
    assert (error.status, error.code) == (422, "too_many_pages")


def test_an_empty_file_is_refused() -> None:
    error = refused(b"")
    assert (error.status, error.code) == (422, "empty")


def test_a_file_that_is_not_a_pdf_is_refused_by_its_content() -> None:
    error = refused(b"PK\x03\x04 this is a zip that someone named report.pdf")
    assert (error.status, error.code) == (415, "not_pdf")


def test_a_file_over_10_mb_is_refused_before_it_is_read() -> None:
    error = refused(b"%PDF-1.4\n" + b"0" * MAX_BYTES)
    assert (error.status, error.code) == (413, "too_large")


@pytest.mark.parametrize("data", [b"%PDF-1.4\nnot really a pdf", read("01-knee-consultation.pdf")[:3000]])
def test_a_damaged_or_cut_off_pdf_is_unreadable(data: bytes) -> None:
    error = refused(data)
    assert (error.status, error.code) == (422, "unreadable")


@pytest.mark.parametrize("pages, scan", [
    (["x" * 199], True),  # under 200 in total
    (["x" * 200], False),
    (["x" * 20] * 10, True),  # 200 in total but 20 a page
    (["x" * 25] * 10, False),  # 25 a page
    ([" " * 500], True),  # spaces are not text
    (["x" * 500, "", ""], False),  # one page with text carries a partly scanned file
])
def test_the_scan_rule_edges(pages: list[str], scan: bool) -> None:
    assert looks_like_scan(pages) is scan


def test_every_refusal_has_a_message_that_says_what_to_do_and_no_file_content() -> None:
    assert set(REFUSALS) == {"not_pdf", "too_large", "too_many_pages", "no_text", "empty", "unreadable", "bad_upload"}
    statuses = {code: status for code, (status, _) in REFUSALS.items()}
    assert statuses == {
        "not_pdf": 415, "too_large": 413, "too_many_pages": 422, "no_text": 422, "empty": 422, "unreadable": 422, "bad_upload": 400,
    }
    for _, message in REFUSALS.values():
        assert message.endswith(".") and len(message) < 120


def damaged(name: str, seed: int) -> bytes:
    """The same PDF with 30 bytes changed at places chosen by the seed: a damaged file."""
    generator = random.Random(seed)
    data = bytearray(read(name))
    for _ in range(30):
        data[generator.randrange(200, len(data) - 200)] = generator.randrange(256)
    return bytes(data)


@pytest.mark.parametrize("seed", [0, 10])  # these two make pdfminer raise MalformedPDFException, not PdfminerException
def test_a_damaged_page_is_unreadable_not_a_crash(seed: int) -> None:
    error = refused(damaged("11-knee-long-report.pdf", seed))
    assert (error.status, error.code) == (422, "unreadable")


@pytest.mark.parametrize("failure", [TypeError("bad operand"), ValueError("bad value"), RecursionError()])
def test_any_error_inside_the_parser_is_unreadable(monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise failure

    monkeypatch.setattr(pdfplumber, "open", broken)
    assert refused(read("01-knee-consultation.pdf")).code == "unreadable"


def test_a_damaged_pdf_writes_no_pieces_of_the_file_to_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    refused(damaged("11-knee-long-report.pdf", 0))
    assert not [record for record in caplog.records if record.name.startswith(("pdfminer", "pdfplumber"))]
    ours = [record.getMessage() for record in caplog.records if record.name == "app.ask_notes.pdf_check"]
    assert ours == ["PDF could not be read: MalformedPDFException"]  # the class name only, never the message
