"""Search methods behind one interface, so the harness can measure any of them the same way.

The strategy pattern: every retriever has a `name` and a `search` method with the same signature.
The harness only knows that interface; adding a search method never changes the harness.
"""

from typing import Protocol

from app.ask_notes.retrieve import RetrievedChunk, retrieve
from app.rag_evals.bm25 import BM25Retriever
from app.semantic_search.search import SearchFilters

EVAL_USER = "eval"  # the test notes are saved under this user, apart from your real notes


class Retriever(Protocol):
    name: str

    def search(self, question: str, top_k: int, filters: SearchFilters | None = None) -> list[RetrievedChunk]:
        """The top_k chunks for the question, best first."""
        ...


class VectorRetriever:
    """Project 2's search: pgvector cosine similarity, with the same field filters."""

    name = "vector"

    def __init__(self, embed_model: str, user_id: str = EVAL_USER) -> None:
        self.embed_model = embed_model
        self.user_id = user_id

    def search(self, question: str, top_k: int, filters: SearchFilters | None = None) -> list[RetrievedChunk]:
        return retrieve(question, self.embed_model, filters, top_k, self.user_id)


MODES = ["bm25", "vector", "hybrid"]


def make_retriever(mode: str, embed_model: str, user_id: str = EVAL_USER) -> Retriever:
    """The retriever for a mode name used on the command line."""
    if mode == "bm25":
        return BM25Retriever(embed_model, user_id)
    if mode == "vector":
        return VectorRetriever(embed_model, user_id)
    if mode == "hybrid":
        from app.rag_evals.fusion import HybridRetriever  # here, because fusion.py imports Retriever from this file

        return HybridRetriever([BM25Retriever(embed_model, user_id), VectorRetriever(embed_model, user_id)])
    raise ValueError(f"unknown mode {mode!r}, choose from {MODES}")
