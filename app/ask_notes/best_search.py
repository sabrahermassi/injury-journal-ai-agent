"""The search the app answers from: Project 3's chosen pipeline, weighted 0.7 + MiniLM.

BM25 and vector search each fetch 20 chunks, their scores are fused 0.3 / 0.7, then the MiniLM
cross-encoder reads the question with each chunk and keeps the best top_k. Project 3 measured it
(finds the right note for 99% of questions, against 91% for hybrid), and Project 4.1 step 1 measured
the answers: 47 of 66 right, against 41 for plain vector search with the 0.65 cutoff
(docs/redesign/benchmark.md).

MiniLM's scores are not cosine similarities, so no 0.65 cutoff applies to them. The first question
after a restart loads MiniLM (a few seconds; it downloads once if it isn't cached).
"""

from functools import lru_cache

from app.ask_notes.retrieve import RetrievedChunk
from app.rag_evals.retrievers import Retriever, make_retriever
from app.semantic_search.search import SearchFilters

BEST_MODE = "weighted-0.7+minilm"


@lru_cache
def retriever(embed_model: str, user_id: str) -> Retriever:
    """Built once per embedding model and user; MiniLM itself is loaded once per process."""
    return make_retriever(BEST_MODE, embed_model, user_id)


def best_search(
    question: str, embed_model: str, filters: SearchFilters | None, top_k: int, user_id: str
) -> list[RetrievedChunk]:
    """The top_k chunks for the question, best first, with the same field filters as retrieve()."""
    return retriever(embed_model, user_id).search(question, top_k, filters)
