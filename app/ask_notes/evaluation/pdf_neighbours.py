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
from app.core.model_call import ModelUnavailableError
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
    timed_out: bool = False  # the model did not answer in time (or the judge did not): no answer, counted in its own column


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
    timed_out: int


def summarize(name: str, cases: list[Case]) -> Arm:
    answered = [c for c in cases if c.answered]
    judged = [c for c in answered if c.faithful is not None]
    faithful = sum(bool(c.faithful) for c in judged)
    return Arm(name, len(cases), len(answered), len(judged), faithful, faithful / len(judged) if judged else 0.0,
               sum(c.cited_right for c in cases), sum(c.chars for c in cases) / len(cases) if cases else 0.0,
               sum(c.timed_out for c in cases))


def faithful_per_question(runs: list[list[Case]]) -> list[int]:
    """For each question, in how many runs its answer was judged faithful."""
    return [sum(bool(case.faithful) for case in answers) for answers in zip(*runs, strict=True)]


def keep_neighbours(without: Arm, with_: Arm) -> bool:
    """The rule: only if faithfulness goes up, and not by answering fewer questions: no more timeouts than without."""
    return with_.faithfulness > without.faithfulness and with_.timed_out <= without.timed_out


def check_models_answered(arms: list[Arm]) -> None:
    """Stop when every answer of an arm timed out: the model is down, and a table of nothing would look like a result."""
    for arm in arms:
        if arm.questions and arm.timed_out == arm.questions:
            raise SystemExit(f"Every answer timed out ({arm.name}): is Ollama running? No result written.")


def run_case(question: DocumentQuestion) -> Case:
    chunks = answer.search_chunks(question.question, MODEL, None, TOP, EVAL_USER)
    chars = sum(len(c.text) for c in chunks)
    try:
        result = answer.answer_from_chunks(question.question, chunks) if chunks else answer.AskResult(answer="", citations=[], refused=True)
        verdict = None if result.refused else judge(question.question, chunks, result.answer)
    except ModelUnavailableError:  # a prompt too long for the 60 s limit is a result of this test, not a crash
        return Case(question.question, False, None, False, chars, timed_out=True)
    cited = any(c.title == question.expected_document for c in result.citations)
    return Case(question.question, not result.refused, verdict.faithful if verdict else None, cited, chars)


def run_all(questions: list[DocumentQuestion], label: str) -> list[list[Case]]:
    runs = []
    for number in range(1, RUNS + 1):
        run = []
        for q in questions:
            run.append(run_case(q))
            print(f"{label} run {number}: {len(run)}/{len(questions)}" + (" (timed out)" if run[-1].timed_out else ""), flush=True)
        runs.append(run)
    return runs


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
            without_runs = run_all(questions, "without")
        with_runs = run_all(questions, "with")
    finally:
        delete_documents(EVAL_USER)
    arms = [summarize("without neighbours", [c for run in without_runs for c in run]),
            summarize("with neighbours", [c for run in with_runs for c in run])]
    print(f"{'':<20} {'answered':>8} {'faithful':>9} {'faithfulness':>13} {'right doc':>10} {'timed out':>10} {'chars/question':>15}")
    for arm in arms:
        print(f"{arm.name:<20} {arm.answered:>5}/{arm.questions:<2} {arm.faithful:>6}/{arm.judged:<2} {arm.faithfulness:>13.2f} {arm.cited_right:>10} {arm.timed_out:>10} {arm.chars:>15.0f}")
    check_models_answered(arms)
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
