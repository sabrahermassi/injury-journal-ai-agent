from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import Field, ValidationError

from app.core.env import require_env
from app.core.request_limits import StrictRequest
from app.semantic_search.extraction.extract import extract
from app.semantic_search.extraction.schema import Injury
from app.semantic_search.index import IndexSummary, index_and_save

# Project 1 endpoints. app/api.py plugs this router into the one FastAPI app.
# /search and /body-parts are gone since Project 4.1: the Journal (app/journal/) reads the Postgres notes.
router = APIRouter(tags=["semantic search"])


Note = Annotated[str, Field(min_length=1, max_length=20_000)]  # the same limit as POST /notes


class ExtractRequest(StrictRequest):
    note: Note


class IndexRequest(StrictRequest):
    notes: list[Note] = Field(min_length=1, max_length=100)


@router.post("/extract")
def extract_endpoint(request: ExtractRequest) -> Injury:
    """One note in, the extracted fields out. Nothing is saved."""
    try:
        return extract(request.note)
    except ValidationError:
        raise HTTPException(status_code=502, detail="The model returned invalid fields twice.")


@router.post("/index")
def index_endpoint(request: IndexRequest) -> IndexSummary:
    """Embed, extract and save new notes. Notes already saved are skipped."""
    return index_and_save(request.notes, require_env("EMBED_MODEL"))
