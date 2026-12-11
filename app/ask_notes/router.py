from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator

from app.ask_notes.ingest import IngestResult, Note, get_note, ingest_note
from app.core.env import require_env
from app.core.request_limits import StrictRequest

# Project 2 endpoints. app/api.py plugs this router into the one FastAPI app.
# /retrieve, /ask and /ask/stream are gone since Project 4.1: every question goes through the assistant,
# whose askNotes tool runs the same ask() code.
router = APIRouter(tags=["ask notes"])


def reject_nul(text: str) -> str:
    """Postgres text can't store the NUL character: reject it with a 422 here, not a 500 later."""
    if "\x00" in text:
        raise ValueError("must not contain the NUL character")
    return text


class NoteRequest(StrictRequest):
    text: str = Field(min_length=1, max_length=20_000, pattern=r"\S")  # at least one non-space character

    @field_validator("text")
    @classmethod
    def no_nul_character(cls, text: str) -> str:
        return reject_nul(text)


@router.post("/notes")
def save_note_endpoint(request: NoteRequest) -> IngestResult:
    """Save a note: extract its fields, chunk it, embed the chunks. Saving it again changes nothing."""
    return ingest_note(request.text, require_env("EMBED_MODEL"))


@router.get("/notes/{note_id}")
def get_note_endpoint(note_id: int) -> Note:
    """One full note, so the page can show a citation in context and highlight the quote."""
    note = get_note(note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found.")
    return note
