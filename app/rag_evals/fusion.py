"""Hybrid search: run BM25 and vector search, then merge the two ranked lists into one.

Reciprocal rank fusion (RRF) merges by position, not by score. BM25 scores (0 to ~20) and cosine
scores (0 to 1) can't be compared, but "3rd in one list" means the same in both lists.

    RRF score of a chunk = sum over the lists it appears in of 1 / (K + its rank in that list)

With K = 60 (the value from the original paper), being near the top of both lists beats being
first in only one. A chunk missing from a list gets nothing from it.
"""

from app.ask_notes.retrieve import RetrievedChunk
from app.rag_evals.retrievers import Retriever
from app.semantic_search.search import SearchFilters

RRF_K = 60
CANDIDATES = 20  # each search returns this many; fusion picks the final top k from them


def rrf(ranked_lists: list[list[RetrievedChunk]], k: int = RRF_K) -> list[RetrievedChunk]:
    """Merge ranked lists into one, best first. Each chunk appears once; its score becomes its RRF score."""
    scores: dict[int, float] = {}
    chunks: dict[int, RetrievedChunk] = {}
    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1 / (k + rank)
            chunks.setdefault(chunk.chunk_id, chunk)
    order = sorted(scores, key=lambda chunk_id: -scores[chunk_id])  # stable: ties keep first-seen order
    return [chunks[chunk_id].model_copy(update={"score": scores[chunk_id]}) for chunk_id in order]


class HybridRetriever:
    """BM25 + vector, each fetching CANDIDATES chunks, merged with RRF."""

    name = "hybrid"

    def __init__(self, retrievers: list[Retriever], candidates: int = CANDIDATES, k: int = RRF_K) -> None:
        self.retrievers = retrievers
        self.candidates = candidates
        self.k = k

    def search(self, question: str, top_k: int, filters: SearchFilters | None = None) -> list[RetrievedChunk]:
        lists = [r.search(question, max(self.candidates, top_k), filters) for r in self.retrievers]
        return rrf(lists, self.k)[:top_k]
