"""Project 4.2, Medical PDFs: the upload route, `POST /documents`.

Today it does the text check only (app/ask_notes/pdf_check.py): exactly one PDF, 10 MB, 50 pages, a text layer.
A PDF that passes gets its page count and its blank pages back; nothing is read by a model or saved yet. The
extract, chunk, embed and save steps come in later sub-steps, and the success body then becomes the one in
docs/redesign/api-reference.md. The file's name and text are never logged or put in an error.
"""

import anyio
import anyio.to_thread
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.datastructures import UploadFile

from app.ask_notes.pdf_check import MAX_BYTES, MAX_CHILDREN, REFUSALS, PdfRefused, check_pdf_isolated

router = APIRouter(tags=["documents"])

# The body is the file plus the multipart envelope (boundaries and headers), so its limit is a little over 10 MB.
# A body over it is refused before it is read, with the same coded refusal as a file over 10 MB.
UPLOAD_BODY_BYTES = MAX_BYTES + 100_000
UPLOAD_LIMIT = (UPLOAD_BODY_BYTES, {"code": "too_large", "message": REFUSALS["too_large"][1]})


# At most MAX_CHILDREN PDFs are read at once; the others wait here, in the event loop. A wait inside the server's shared
# thread pool would use up its threads (40) and stop other routes, such as the agent's, from starting their own work.
PDF_READS = anyio.CapacityLimiter(MAX_CHILDREN)


class TextCheckResult(BaseModel):
    page_count: int
    blank_pages: list[int]  # pages with no text layer: not searchable, so the user is told


def refusal(code: str) -> HTTPException:
    """The refusal in the spec's shape: {"detail": {"code": ..., "message": ...}}, with the code's status."""
    status, message = REFUSALS[code]
    return HTTPException(status_code=status, detail={"code": code, "message": message})


async def read_one_file(request: Request) -> bytes:
    """The bytes of the one file in the field `file`. No file, a second file or any other field is refused."""
    try:
        form = await request.form(max_files=10, max_fields=10)
    except StarletteHTTPException as error:  # the form reader raises Starlette's base class; FastAPI's is a subclass
        if error.status_code == 413:  # BodySizeLimit stopped a body sent in chunks: keep its coded refusal
            raise
        raise refusal("bad_upload") from error  # the form reader can't read the body, or it has too many parts
    try:
        parts = form.multi_items()
        if len(parts) != 1 or parts[0][0] != "file" or not isinstance(parts[0][1], UploadFile):
            raise refusal("bad_upload")
        return await parts[0][1].read()
    finally:
        await form.close()


@router.post("/documents")
async def upload_document(request: Request) -> TextCheckResult:
    data = await read_one_file(request)
    try:
        result = await anyio.to_thread.run_sync(check_pdf_isolated, data, limiter=PDF_READS)  # waits for a child process: not on the event loop
    except PdfRefused as error:
        raise refusal(error.code) from error
    return TextCheckResult(page_count=len(result.pages), blank_pages=result.blank_pages)
