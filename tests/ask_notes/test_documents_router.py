"""POST /documents, the text check only for now. The fake PDFs are invented; no model, no database."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.ask_notes.documents_router import PDF_READS, UPLOAD_BODY_BYTES
from app.ask_notes.pdf_check import MAX_BYTES, MAX_CHILDREN, REFUSALS

client = TestClient(app)
FAKE_PDFS = Path(__file__).parents[2] / "eval" / "redesign" / "documents"


def pdf(name: str) -> bytes:
    return (FAKE_PDFS / name).read_bytes()


class Reply(Protocol):  # what the test client returns, whichever HTTP library Starlette uses under it
    status_code: int

    def json(self) -> Any: ...


def assert_refused(response: Reply, code: str) -> None:
    status, message = REFUSALS[code]
    assert response.status_code == status
    assert response.json() == {"detail": {"code": code, "message": message}}  # the spec's shape, nothing from the file


def test_a_text_pdf_passes_with_its_page_count() -> None:
    response = client.post("/documents", files={"file": ("any-name.pdf", pdf("11-knee-long-report.pdf"), "application/pdf")})
    assert response.status_code == 200
    assert response.json() == {"page_count": 39, "blank_pages": []}


def test_a_partly_scanned_pdf_passes_and_lists_the_blank_page() -> None:
    response = client.post("/documents", files={"file": ("a.pdf", pdf("13-partly-scanned.pdf"), "application/pdf")})
    assert response.json() == {"page_count": 2, "blank_pages": [2]}


@pytest.mark.parametrize("name, code", [
    ("12-scanned.pdf", "no_text"),
    ("14-password-protected.pdf", "unreadable"),
    ("15-over-page-limit.pdf", "too_many_pages"),
])
def test_a_refused_pdf_gets_its_coded_refusal(name: str, code: str) -> None:
    assert_refused(client.post("/documents", files={"file": (name, pdf(name), "application/pdf")}), code)


def test_the_file_name_and_type_do_not_decide_what_it_is() -> None:
    response = client.post("/documents", files={"file": ("report.pdf", b"PK\x03\x04 a zip", "application/pdf")})
    assert_refused(response, "not_pdf")


def test_an_empty_file_is_refused() -> None:
    assert_refused(client.post("/documents", files={"file": ("a.pdf", b"", "application/pdf")}), "empty")


def test_a_file_just_over_10_mb_is_refused_by_the_check() -> None:
    data = b"%PDF-1.4\n" + b"0" * MAX_BYTES  # the whole body still fits the upload limit
    assert_refused(client.post("/documents", files={"file": ("a.pdf", data, "application/pdf")}), "too_large")


def test_a_body_over_the_upload_limit_is_refused_before_it_is_read() -> None:
    data = b"%PDF-1.4\n" + b"0" * UPLOAD_BODY_BYTES
    assert_refused(client.post("/documents", files={"file": ("a.pdf", data, "application/pdf")}), "too_large")


def test_a_body_sent_in_chunks_over_the_limit_is_still_too_large() -> None:
    """No Content-Length, so the bytes are counted as they arrive: the answer must be 413, not bad_upload."""
    boundary = "upload-boundary"

    def chunks() -> Iterator[bytes]:
        yield f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n%PDF-1.4\n'.encode()
        for _ in range(UPLOAD_BODY_BYTES // 100_000 + 2):
            yield b"0" * 100_000
        yield f"\r\n--{boundary}--\r\n".encode()

    response = client.post("/documents", content=chunks(), headers={"content-type": f"multipart/form-data; boundary={boundary}"})
    assert_refused(response, "too_large")


def test_a_multipart_body_with_no_boundary_is_refused() -> None:
    response = client.post("/documents", content=b"x", headers={"content-type": "multipart/form-data"})
    assert_refused(response, "bad_upload")


def test_eleven_files_are_refused_as_a_bad_upload() -> None:
    files = [("file", (f"{number}.pdf", b"%PDF-1.4", "application/pdf")) for number in range(11)]
    assert_refused(client.post("/documents", files=files), "bad_upload")


def test_two_files_are_refused() -> None:
    files = [("file", ("a.pdf", pdf("01-knee-consultation.pdf"), "application/pdf")),
             ("file", ("b.pdf", pdf("02-shoulder-letter.pdf"), "application/pdf"))]
    assert_refused(client.post("/documents", files=files), "bad_upload")


def test_no_file_is_refused() -> None:
    assert_refused(client.post("/documents", data={"note": "hello"}), "bad_upload")


def test_a_file_in_the_wrong_field_is_refused() -> None:
    response = client.post("/documents", files={"upload": ("a.pdf", pdf("01-knee-consultation.pdf"), "application/pdf")})
    assert_refused(response, "bad_upload")


def test_a_file_with_an_extra_field_is_refused() -> None:
    response = client.post(
        "/documents", data={"user_id": "someone-else"},
        files={"file": ("a.pdf", pdf("01-knee-consultation.pdf"), "application/pdf")},
    )
    assert_refused(response, "bad_upload")


def test_a_json_body_is_refused() -> None:
    assert_refused(client.post("/documents", json={"file": "x"}), "bad_upload")


def test_other_routes_keep_the_1_mb_limit() -> None:
    body = b'{"text": "' + b"x" * 1_000_000 + b'"}'
    response = client.post("/notes", content=body, headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert "larger than" in response.json()["detail"]


def test_the_wait_for_a_free_child_is_a_limiter_of_two_not_a_thread_of_the_shared_pool() -> None:
    assert PDF_READS.total_tokens == MAX_CHILDREN == 2


def test_more_uploads_than_places_all_get_their_answer() -> None:
    data = pdf("01-knee-consultation.pdf")
    with TestClient(app) as one_server:  # one event loop for all five, like the real server (the limiter belongs to it)
        with ThreadPoolExecutor(max_workers=5) as pool:
            replies = list(pool.map(lambda _: one_server.post("/documents", files={"file": ("a.pdf", data, "application/pdf")}), range(5)))
    assert [reply.status_code for reply in replies] == [200] * 5
