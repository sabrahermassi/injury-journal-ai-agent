"""Project 4.1: the Journal tab. This user's notes from Postgres, filtered exactly by their saved fields.

No language model: the filters are plain SQL, so "knee, severity 6+, in March" returns exactly those notes.
Without text, the newest notes come first. With text, notes are ranked by meaning: the embedding model
turns the text into a vector, and each note scores by its closest chunk. There is no score cutoff, so a
filtered note is never hidden for scoring low.

The timeline is the same saved fields over time: severity by date, per body part. Plain SQL again.
"""

from datetime import date

from pydantic import BaseModel

from app.ask_notes.ingest import Note
from app.ask_notes.retrieve import like_pattern
from app.core.db import connect
from app.core.embed import embed_query
from app.semantic_search.search import SearchFilters

MAX_NOTES = 50  # one page of the Journal

# The same filters as retrieve() (askNotes): body part as "contains", the rest exact. A note without a
# date never matches a date filter.
WHERE = """
    n.user_id = %(user_id)s
    AND (%(body_part)s::text IS NULL OR n.body_part ILIKE %(body_part)s)
    AND (%(min_severity)s::int IS NULL OR n.severity >= %(min_severity)s)
    AND (%(date_from)s::date IS NULL OR n.note_date >= %(date_from)s)
    AND (%(date_to)s::date IS NULL OR n.note_date <= %(date_to)s)
"""

NEWEST_FIRST = f"""
SELECT n.id, n.text, n.body_part, n.severity, n.note_date, NULL::float AS score
FROM notes n
WHERE {WHERE}
ORDER BY n.note_date DESC NULLS LAST, n.id DESC
LIMIT %(limit)s
"""

# Each note scores by its closest chunk. Every eligible chunk is compared (no index shortcut), so the
# filters never cut the list short.
BY_MEANING = f"""
SELECT n.id, n.text, n.body_part, n.severity, n.note_date,
       max(1 - (c.embedding <=> %(query)s::vector)) AS score
FROM notes n
JOIN chunks c ON c.note_id = n.id AND c.embed_model = %(embed_model)s
WHERE {WHERE}
GROUP BY n.id
ORDER BY score DESC, n.id DESC
LIMIT %(limit)s
"""

BODY_PARTS = """
SELECT DISTINCT lower(body_part) FROM notes
WHERE user_id = %s AND body_part IS NOT NULL AND body_part <> ''
ORDER BY 1
"""

MAX_POINTS = 1_000  # the timeline's cap: years of daily notes

# Only notes with all three fields can go on the chart. Body parts in lower case, like the dropdown.
# Over the cap, the newest notes are kept: pick them newest first, then put them back in date order.
TIMELINE = """
SELECT id, note_date, body_part, severity FROM (
    SELECT id, note_date, lower(body_part) AS body_part, severity FROM notes
    WHERE user_id = %s AND note_date IS NOT NULL AND severity IS NOT NULL
      AND body_part IS NOT NULL AND body_part <> ''
    ORDER BY note_date DESC, id DESC
    LIMIT %s
) newest
ORDER BY note_date, id
"""


class JournalNote(Note):
    score: float | None  # closeness to the text typed, 1 = same meaning; None when nothing was typed


def journal_notes(
    filters: SearchFilters | None = None,
    query: str | None = None,
    embed_model: str | None = None,
    user_id: str = "demo",
    limit: int = MAX_NOTES,
) -> list[JournalNote]:
    """This user's notes that pass every filter set: newest first, or by meaning when there is text."""
    filters = filters or SearchFilters()
    params: dict[str, object] = {
        "user_id": user_id,
        "body_part": like_pattern(filters.body_part) if filters.body_part else None,
        "min_severity": filters.min_severity,
        "date_from": filters.date_from,
        "date_to": filters.date_to,
        "limit": limit,
    }
    sql = NEWEST_FIRST
    if query:
        if embed_model is None:
            raise ValueError("ranking by meaning needs an embed_model")
        params["query"] = str(embed_query(query, embed_model))
        params["embed_model"] = embed_model
        sql = BY_MEANING
    with connect(read_limits=True) as conn:  # a locked or slow table fails in seconds, never hangs
        rows = conn.execute(sql, params).fetchall()
    return [
        JournalNote(id=r[0], text=r[1], body_part=r[2], severity=r[3], note_date=r[4],
                    score=None if r[5] is None else float(r[5]))
        for r in rows
    ]


def body_parts(user_id: str = "demo") -> list[str]:
    """Every body part in this user's notes, lower case, once each: the Journal's dropdown."""
    with connect(read_limits=True) as conn:
        return [row[0] for row in conn.execute(BODY_PARTS, (user_id,)).fetchall()]


class TimelinePoint(BaseModel):
    """One note on the injury timeline. IDs and fields only: no note text."""
    note_id: int
    note_date: date
    body_part: str
    severity: int


def timeline(user_id: str = "demo", limit: int = MAX_POINTS) -> list[TimelinePoint]:
    """Severity over time, oldest first, for every note with a date, a severity and a body part.
    Over the limit, the newest notes are the ones kept."""
    with connect(read_limits=True) as conn:
        rows = conn.execute(TIMELINE, (user_id, limit)).fetchall()
    return [TimelinePoint(note_id=r[0], note_date=r[1], body_part=r[2], severity=r[3]) for r in rows]
