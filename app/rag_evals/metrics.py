"""Retrieval metrics for one golden question: hit@k, recall@k and reciprocal rank. Plain code, no AI.

- hit@k: was at least one relevant chunk in the top k? (yes/no)
- recall@k: what share of the relevant passages was found in the top k? (0 to 1; differs from hit only
  when a question has several relevant passages)
- reciprocal rank: 1 / position of the first relevant chunk in the top k (1st = 1, 2nd = 0.5, ...;
  0 if none). Its average over all questions is MRR: how high the right chunk is ranked.
"""

from dataclasses import dataclass

from app.ask_notes.retrieve import RetrievedChunk
from app.rag_evals.golden import RelevantPassage, normalize


@dataclass(frozen=True)
class CaseScore:
    hit: bool
    recall: float
    reciprocal_rank: float


def is_relevant(chunk: RetrievedChunk, passage: RelevantPassage, note_ids: dict[str, int]) -> bool:
    """The chunk belongs to the passage's note and contains the passage (spaces and line breaks ignored)."""
    return chunk.note_id == note_ids[passage.note] and normalize(passage.passage) in normalize(chunk.text)


def score_case(
    chunks: list[RetrievedChunk], relevant: list[RelevantPassage], note_ids: dict[str, int], k: int
) -> CaseScore:
    """Score the top k of one ranked list against the golden passages."""
    if k < 1:
        raise ValueError(f"k must be 1 or more, got {k}")
    top = chunks[:k]
    found = [p for p in relevant if any(is_relevant(c, p, note_ids) for c in top)]
    first = next(
        (rank for rank, c in enumerate(top, start=1) if any(is_relevant(c, p, note_ids) for p in relevant)), None
    )
    return CaseScore(
        hit=first is not None,
        recall=len(found) / len(relevant),
        reciprocal_rank=0.0 if first is None else 1 / first,
    )


@dataclass(frozen=True)
class Summary:
    questions: int
    hit_rate: float
    recall: float
    mrr: float


def summarize(scores: list[CaseScore]) -> Summary:
    """Averages over all questions: hit rate@k, recall@k and MRR."""
    if not scores:
        return Summary(questions=0, hit_rate=0.0, recall=0.0, mrr=0.0)
    n = len(scores)
    return Summary(
        questions=n,
        hit_rate=sum(s.hit for s in scores) / n,
        recall=sum(s.recall for s in scores) / n,
        mrr=sum(s.reciprocal_rank for s in scores) / n,
    )
