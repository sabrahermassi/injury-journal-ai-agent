from datetime import date

import pytest

from app.ask_notes.retrieve import RetrievedChunk
from app.rag_evals.fusion import WeightedRetriever, min_max, rrf, weighted
from app.rag_evals.retrievers import make_retriever


def chunk(chunk_id: int, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id, note_id=1, position=0, start=0, end=1, text="", score=score,
        body_part=None, severity=None, note_date=date(2026, 3, 3),
    )


def ids(chunks: list[RetrievedChunk]) -> list[int]:
    return [c.chunk_id for c in chunks]


def test_min_max_scales_to_zero_one() -> None:
    assert min_max([chunk(1, 12.0), chunk(2, 7.0), chunk(3, 2.0)]) == {1: 1.0, 2: 0.5, 3: 0.0}
    assert min_max([chunk(1, 0.4), chunk(2, 0.4)]) == {1: 1.0, 2: 1.0}
    assert min_max([]) == {}


def test_the_weight_decides_which_search_wins() -> None:
    keyword = [chunk(1, 15.0), chunk(2, 1.0)]
    meaning = [chunk(2, 0.9), chunk(1, 0.2)]
    assert ids(weighted(keyword, meaning, vector_weight=0.3))[0] == 1  # mostly BM25
    assert ids(weighted(keyword, meaning, vector_weight=0.7))[0] == 2  # mostly vector


def test_unlike_rrf_a_big_lead_survives() -> None:
    """Chunk 1 is far ahead in BM25 and missing from vector. Leaning on BM25 (0.3 vector), weighted
    keeps it first; RRF puts chunk 2 first because both lists have it."""
    keyword = [chunk(1, 20.0), chunk(2, 2.0), chunk(3, 1.0)]
    meaning = [chunk(2, 0.80), chunk(3, 0.79)]
    assert ids(weighted(keyword, meaning, vector_weight=0.3))[0] == 1
    assert ids(rrf([keyword, meaning]))[0] == 2


def test_weight_must_be_between_zero_and_one() -> None:
    with pytest.raises(ValueError):
        weighted([], [], vector_weight=1.5)


def test_weighted_modes_exist() -> None:
    retriever = make_retriever("weighted-0.7", "nomic-embed-text")
    assert isinstance(retriever, WeightedRetriever)
    assert retriever.vector_weight == 0.7 and retriever.name == "weighted-0.7"
