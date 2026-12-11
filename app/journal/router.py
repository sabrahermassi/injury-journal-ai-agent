"""Project 4.1: the Journal tab's endpoints. app/api.py plugs this router into the one FastAPI app.

POST /journal              this user's notes, filtered exactly; optional text finds the matching ones
GET  /journal/body-parts   the body parts in this user's notes, for the dropdown
GET  /journal/timeline     severity over time per body part, from the saved fields (no note text)

They replace Project 1's /search and /body-parts, which read the old JSON file, not the Postgres notes
the assistant uses. Note text goes to the user's own page only, never to the logs.
"""

from fastapi import APIRouter
from pydantic import Field, field_validator

from app.ask_notes.router import reject_nul
from app.core.env import require_env
from app.core.request_limits import StrictRequest
from app.journal.notes import (
    JournalNote,
    TimelinePoint,
    body_parts,
    journal_notes,
    timeline,
)
from app.semantic_search.search import SearchFilters

router = APIRouter(tags=["journal"])


class JournalRequest(StrictRequest):
    query: str | None = Field(default=None, max_length=1_000)  # empty or only spaces = no text
    filters: SearchFilters | None = None

    @field_validator("query")
    @classmethod
    def blank_is_none(cls, query: str | None) -> str | None:
        if query is None:
            return None
        reject_nul(query)
        return query.strip() or None

    @field_validator("filters")
    @classmethod
    def no_nul_in_body_part(cls, filters: SearchFilters | None) -> SearchFilters | None:
        if filters is not None and filters.body_part is not None:
            reject_nul(filters.body_part)
        return filters


@router.post("/journal")
def journal_endpoint(request: JournalRequest) -> list[JournalNote]:
    """Newest first without text; with text, the matching notes, best first (best_search, no chat model)."""
    embed_model = require_env("EMBED_MODEL") if request.query else None
    return journal_notes(request.filters, request.query, embed_model)


@router.get("/journal/body-parts")
def body_parts_endpoint() -> list[str]:
    return body_parts()


@router.get("/journal/timeline")
def timeline_endpoint() -> list[TimelinePoint]:
    return timeline()
