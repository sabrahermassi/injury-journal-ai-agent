from datetime import date

import pytest

from app.ask_notes.retrieve import RetrievedChunk
from app.rag_evals.cross_encoder import MODELS, CrossEncoderRetriever, cross_rerank
from app.rag_evals.retrievers import make_retriever
from app.semantic_search.search import SearchFilters


def chunk(chunk_id: int, text: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id, note_id=1, position=0, start=0, end=len(text), text=text, score=0.5,
        body_part=None, severity=None, note_date=date(2026, 4, 6),
    )


CHUNKS = [chunk(1, "The ankle is swollen."), chunk(2, "She said no X-ray was needed."), chunk(3, "I went cycling.")]


class Fixed:
    name = "weighted-0.7"

    def __init__(self) -> None:
        self.asked: list[int] = []

    def search(self, question: str, top_k: int, filters: SearchFilters | None = None) -> list[RetrievedChunk]:
        self.asked.append(top_k)
        return CHUNKS


def test_reorders_by_the_cross_encoder_score() -> None:
    calls: list[list[tuple[str, str]]] = []

    def score(pairs: list[tuple[str, str]]) -> list[float]:
        calls.append(pairs)
        return [0.1, 0.9, 0.4]

    reranked = cross_rerank("Did I need an X-ray?", CHUNKS, score)
    assert [c.chunk_id for c in reranked] == [2, 3, 1]
    assert [c.score for c in reranked] == [0.9, 0.4, 0.1]
    assert calls == [[("Did I need an X-ray?", c.text) for c in CHUNKS]]  # question paired with every passage


def test_ties_keep_the_first_stage_order() -> None:
    assert [c.chunk_id for c in cross_rerank("q", CHUNKS, lambda pairs: [0.5, 0.5, 0.5])] == [1, 2, 3]


def test_no_candidates_means_no_model_call() -> None:
    assert cross_rerank("q", [], lambda pairs: pytest.fail("model should not be called")) == []


def test_retrieve_20_rerank_keep_k() -> None:
    inner = Fixed()
    retriever = CrossEncoderRetriever(inner, "minilm", scorer=lambda pairs: [0.1, 0.9, 0.4])
    assert retriever.name == "weighted-0.7+minilm"
    assert [c.chunk_id for c in retriever.search("q", top_k=2)] == [2, 3]
    assert inner.asked == [20]


def test_unknown_model_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown cross-encoder"):
        CrossEncoderRetriever(Fixed(), "nope")


def test_modes_build_without_loading_a_model() -> None:
    assert MODELS["minilm"] == "cross-encoder/ms-marco-MiniLM-L-6-v2"
    assert MODELS["bge"] == "BAAI/bge-reranker-base"
    assert make_retriever("weighted-0.7+minilm", "nomic-embed-text").name == "weighted-0.7+minilm"
    assert make_retriever("weighted-0.7+bge", "nomic-embed-text").name == "weighted-0.7+bge"
