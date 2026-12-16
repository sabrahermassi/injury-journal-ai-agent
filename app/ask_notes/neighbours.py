"""Neighbour chunks: after the rerank, each PDF chunk brings the chunk before and the chunk after it, when they are in the same section.

A chunk cut out of a long section can lose the sentence that explains it. No column stores neighbours: the chunks of a document run
0, 1, 2 with no gap, so they are `position - 1` and `position + 1` of the same document (docs/redesign/pdf-ingestion-spec.md).
A neighbour is its own passage with its own page and section, so a quote from it is checked, and cited, against its own text.
PDF chunks overlap, so a neighbour repeats a few words of the chunk beside it: the prompt grows a little more than the new text.
Notes have no sections and are left as they are.
"""

from app.ask_notes.retrieve import RetrievedChunk
from app.core.db import connect

# The wanted (document, position) pairs, read only for this user's documents (d.user_id, as in every query on documents).
NEIGHBOURS_SQL = """
SELECT c.id, c.document_id, c.position, c.text, c.page, c.section_title, d.doc_date, d.original_name, d.body_part
FROM chunks c
JOIN documents d ON d.id = c.document_id
JOIN unnest(%(documents)s::bigint[], %(positions)s::int[]) AS want(document_id, position)
  ON want.document_id = c.document_id AND want.position = c.position
WHERE d.user_id = %(user_id)s
  AND c.embed_model = %(embed_model)s
"""


def with_neighbours(chunks: list[RetrievedChunk], embed_model: str, user_id: str) -> list[RetrievedChunk]:
    """The chunks, each PDF chunk with its neighbours of the same section around it (before, itself, after), none twice.

    A neighbour takes the score of the chunk that brought it. A chunk that was found itself stays where the search put it."""
    wanted = sorted({(c.document_id, c.position + step) for c in chunks if c.document_id is not None for step in (-1, 1) if c.position + step >= 0})
    if not wanted:
        return chunks  # no PDF chunk: no query
    with connect(with_vectors=False, read_limits=True) as conn:
        rows = conn.execute(
            NEIGHBOURS_SQL,
            {"documents": [d for d, _ in wanted], "positions": [p for _, p in wanted], "user_id": user_id, "embed_model": embed_model},
        ).fetchall()
    by_place = {(row[1], row[2]): row for row in rows}
    found = {c.chunk_id for c in chunks}
    added: set[int] = set()

    def near(chunk: RetrievedChunk, step: int) -> RetrievedChunk | None:
        row = by_place.get((chunk.document_id, chunk.position + step))
        if row is None or row[5] != chunk.section_title or row[0] in found or row[0] in added:
            return None
        added.add(row[0])
        return RetrievedChunk(
            chunk_id=row[0], document_id=row[1], position=row[2], text=row[3], page=row[4], section_title=row[5],
            note_date=row[6], title=row[7], body_part=row[8], severity=None, score=chunk.score,
        )

    result: list[RetrievedChunk] = []
    for chunk in chunks:
        if chunk.document_id is None:
            result.append(chunk)
        else:
            result.extend(c for c in (near(chunk, -1), chunk, near(chunk, 1)) if c is not None)
    return result
