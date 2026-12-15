"""The text check for an uploaded PDF: the cheap checks that run before any model.

Order, cheapest first: empty, type (by content), size, can it be opened, page count, then the text layer.
A scan has no text layer, so it is refused: there is no OCR. Every refusal has the status, code and message
written in docs/redesign/pdf-ingestion-spec.md ("Refusals"). Nothing here logs or returns the file's name or text
in an error: the message is fixed text.
"""

import io
import logging
from dataclasses import dataclass

import pdfplumber

logger = logging.getLogger(__name__)
# On a damaged file, pdfminer logs warnings that print pieces of the file's content. Notes and PDFs are health
# data and the logs hold ids and numbers only, so only errors are kept.
for noisy in ("pdfminer", "pdfplumber"):
    logging.getLogger(noisy).setLevel(logging.ERROR)

MAX_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PAGES = 50
# The scan rule. Starting guess from the spec, kept after trying it on the 15 fake PDFs: the real text PDFs have at
# least 320 characters in total (264 per page for the partly scanned one), the scan has 0, so nothing sits near the line.
MIN_TOTAL_CHARS = 200
MIN_CHARS_PER_PAGE = 25

# code: (status, message). The same table as "Refusals" in the spec; the model and disk refusals come with later steps.
REFUSALS: dict[str, tuple[int, str]] = {
    "not_pdf": (415, "This file is not a PDF. Upload a PDF."),
    "too_large": (413, "This PDF is larger than 10 MB."),
    "too_many_pages": (422, "This PDF has more than 50 pages."),
    "no_text": (422, "This PDF has no readable text (it's a scan). Upload a PDF with selectable text."),
    "empty": (422, "This file is empty."),
    "unreadable": (422, "This PDF can't be read. It may be damaged or password protected."),
    "bad_upload": (400, "Upload exactly one PDF file."),  # no file, or more than one: made by the upload route
}


class PdfRefused(Exception):
    """The upload is refused. `status`, `code` and `message` go to the user; nothing else does."""

    def __init__(self, code: str) -> None:
        self.code = code
        self.status, self.message = REFUSALS[code]
        super().__init__(self.message)


@dataclass(frozen=True)
class PdfText:
    pages: list[str]  # the text of each page, in order; "" for a page with no text layer
    blank_pages: list[int]  # page numbers (from 1) with no text: not searchable, and the user is told


def looks_like_scan(pages: list[str]) -> bool:
    """True when the whole file has almost no text: under 200 characters in total, or under 25 per page on average."""
    total = sum(len(page.strip()) for page in pages)
    return total < MIN_TOTAL_CHARS or total / len(pages) < MIN_CHARS_PER_PAGE


def check_pdf(data: bytes) -> PdfText:
    """Check an uploaded file and read its text layer. Returns the text, or raises PdfRefused."""
    if not data:
        raise PdfRefused("empty")
    if not data.startswith(b"%PDF-"):  # by content, not by the file name or the type the browser sends
        raise PdfRefused("not_pdf")
    if len(data) > MAX_BYTES:
        raise PdfRefused("too_large")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:  # before reading any text
                raise PdfRefused("too_many_pages")
            pages = [(page.extract_text() or "").strip() for page in pdf.pages]
    except PdfRefused:  # our own refusal from inside the block: not a damaged file
        raise
    except Exception as error:
        # The file is untrusted. A damaged, truncated or password protected one fails inside the parser in many
        # ways (PdfminerException, MalformedPDFException, TypeError, ...), and every one means "can't be read".
        # Only library calls sit in this block. The class name is logged, never the message: it can hold file content.
        logger.warning("PDF could not be read: %s", type(error).__name__)
        raise PdfRefused("unreadable") from error
    if not pages:  # a PDF with no pages has no text either
        raise PdfRefused("unreadable")
    if looks_like_scan(pages):
        raise PdfRefused("no_text")
    return PdfText(pages=pages, blank_pages=[number for number, text in enumerate(pages, start=1) if not text])
