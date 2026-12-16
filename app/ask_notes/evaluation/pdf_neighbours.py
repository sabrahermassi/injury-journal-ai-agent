"""Do neighbour chunks make the answers more faithful? The 16 PDF questions with an answer, with and without neighbours.

The model answers a little differently each time, so each arm runs RUNS times and the runs are pooled (16 questions x RUNS answers).
Each answer is graded by the existing judge (app/rag_evals/judge.py): faithful = every claim is supported by the passages the model
was given. Faithfulness = faithful answers / answered questions (a refusal makes no claim). Rule, fixed before the run: neighbours
stay only if faithfulness is higher with them; if it is equal or lower, the code is deleted.

Needs: DATABASE_URL on a database that ends in _eval, Ollama (the answer model and the judge).
Run: uv run --env-file .env python -m app.ask_notes.evaluation.pdf_neighbours
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import partial
from unittest.mock import patch

from app.ask_notes import answer
from app.ask_notes.evaluation.chunk_size import answerable_questions, caching
from app.ask_notes.evaluation.pdf_search import MODEL, delete_documents, load_documents, require_eval_database
from app.ask_notes.evaluation.table_chunks import DOCUMENTS, RESULTS, TOP, DocumentQuestion
from app.core.embed import embed_documents
from app.core.env import require_env
from app.rag_evals.judge import judge
from app.rag_evals.retrievers import EVAL_USER


RUNS = 3


@dataclass(frozen=True)
class Case:
    question: str
    answered: bool
    faithful: bool | None  # None: refused, or the judge's reply was invalid
    cited_right: bool  # a citation points at the expected document
    chars: int  # characters of passages sent to the model


@dataclass(frozen=True)
class Arm:
    name: str
    questions: int
    answered: int
    judged: int
    faithful: int
    faithfulness: float
    cited_right: int
    chars: float  # per question, averaged


def summarize(name: str, cases: list[Case]) -> Arm:
    answered = [c for c in cases if c.answered]
    judged = [c for c in answered if c.faithful is not None]
    faithful = sum(bool(c.faithful) for c in judged)
    return Arm(name, len(cases), len(answered), len(judged), faithful, faithful / len(judged) if judged else 0.0,
               sum(c.cited_right for c in cases), sum(c.chars for c in cases) / len(cases) if cases else 0.0)


def faithful_per_question(runs: list[list[Case]]) -> list[int]:
    """For each question, in how many runs its answer was judged faithful."""
    return [sum(bool(case.faithful) for case in answers) for answers in zip(*runs, strict=True)]


def keep_neighbours(without: Arm, with_: Arm) -> bool:
    """The rule: only if faithfulness goes up."""
    return with_.faithfulness > without.faithfulness


def run_case(question: DocumentQuestion) -> Case:
    chunks = answer.search_chunks(question.question, MODEL, None, TOP, EVAL_USER)
    result = answer.answer_from_chunks(question.question, chunks) if chunks else answer.AskResult(answer="", citations=[], refused=True)
    verdict = None if result.refused else judge(question.question, chunks, result.answer)
    cited = any(c.title == question.expected_document for c in result.citations)
    return Case(question.question, not result.refused, verdict.faithful if verdict else None, cited, sum(len(c.text) for c in chunks))


def main() -> None:
    require_eval_database()
    if require_env("EMBED_MODEL") != MODEL:
        raise SystemExit(f"EMBED_MODEL must be {MODEL}: the PDFs are saved with it.")
    raw = json.loads((DOCUMENTS / "questions.json").read_text(encoding="utf-8"))["questions"]
    questions = answerable_questions(raw)
    delete_documents(EVAL_USER)
    try:
        load_documents(EVAL_USER, caching(partial(embed_documents, model=MODEL)))
        with patch.object(answer, "with_neighbours", lambda chunks, embed_model, user_id: chunks):  # the arm without neighbours
            without_runs = [[run_case(q) for q in questions] for _ in range(RUNS)]
        with_runs = [[run_case(q) for q in questions] for _ in range(RUNS)]
    finally:
        delete_documents(EVAL_USER)
    arms = [summarize("without neighbours", [c for run in without_runs for c in run]),
            summarize("with neighbours", [c for run in with_runs for c in run])]
    print(f"{'':<20} {'answered':>8} {'faithful':>9} {'faithfulness':>13} {'right doc':>10} {'chars/question':>15}")
    for arm in arms:
        print(f"{arm.name:<20} {arm.answered:>5}/{arm.questions:<2} {arm.faithful:>6}/{arm.judged:<2} {arm.faithfulness:>13.2f} {arm.cited_right:>10} {arm.chars:>15.0f}")
    keep = keep_neighbours(arms[0], arms[1])
    print("keep neighbours:", keep)
    for question, a, b in zip(questions, faithful_per_question(without_runs), faithful_per_question(with_runs), strict=True):
        if a != b:
            print(f"  faithful in {a}/{RUNS} runs without, {b}/{RUNS} with: {question.question[:70]}")
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"pdf-neighbours-{datetime.now():%Y%m%d-%H%M}.json"
    path.write_text(json.dumps({"keep": keep, "arms": [asdict(a) for a in arms], "runs": RUNS,
               "without": [[asdict(c) for c in run] for run in without_runs], "with": [[asdict(c) for c in run] for run in with_runs]}, indent=2), encoding="utf-8")
    print(f"written to {path}")


if __name__ == "__main__":
    main()
