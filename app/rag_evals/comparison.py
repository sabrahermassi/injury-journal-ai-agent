"""The logic behind the comparison UI, in plain Python so it can be tested without Streamlit.

A "configuration" is one search mode in one saved results file, for example "baselines: bm25".
Comparing two configurations shows, question by question, which ones one fixed and the other broke.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, TypeAdapter, ValidationError

from app.rag_evals.results import CaseNumbers, ModeResult, Results, load_results

ROOT = Path(__file__).resolve().parents[2]  # the repository, wherever the app is started from
RESULTS_DIR = ROOT / "eval" / "rag_evals" / "results"
GOLDEN_PATH = ROOT / "eval" / "rag_evals" / "golden.json"
CHART_PATH = ROOT / "docs" / "rag-evals" / "results.png"  # drawn by chart.py

Change = Literal["fixed", "broke", "ranked higher", "ranked lower", "same"]


class Question(BaseModel):
    """The three fields of a golden case the page shows. (golden.py has the full model, but it pulls in
    the database and model code, which the online page doesn't have.)"""

    id: str
    kind: str
    question: str


def load_questions(path: Path = GOLDEN_PATH) -> list[Question]:
    return TypeAdapter(list[Question]).validate_json(path.read_text(encoding="utf-8"))


def load_configs(results_dir: Path = RESULTS_DIR) -> dict[str, ModeResult]:
    """Every mode in every saved results file, labelled "file: mode". Unreadable files are skipped."""
    configs: dict[str, ModeResult] = {}
    for path in sorted(results_dir.glob("*.json")):
        if path.name.startswith("judge-"):
            continue  # judge verdicts, not retrieval results
        try:
            results: Results = load_results(path)
        except (ValidationError, ValueError):
            continue
        for mode, result in results.modes.items():
            configs[f"{path.stem}: {mode}"] = result
    return configs


def change(a: CaseNumbers | None, b: CaseNumbers | None) -> Change:
    """What going from configuration A to B did to one question."""
    if a is None or b is None:
        return "same"
    if b.hit and not a.hit:
        return "fixed"
    if a.hit and not b.hit:
        return "broke"
    if b.reciprocal_rank > a.reciprocal_rank:
        return "ranked higher"
    if b.reciprocal_rank < a.reciprocal_rank:
        return "ranked lower"
    return "same"


@dataclass(frozen=True)
class Row:
    case_id: str
    kind: str
    question: str
    a_rank: int | None  # position of the first right chunk (None = not in the top k)
    b_rank: int | None
    a_ms: float | None
    b_ms: float | None
    change: Change


def rank(numbers: CaseNumbers | None) -> int | None:
    """1 / reciprocal rank, back to a position: 0.5 -> 2nd. None when it missed."""
    if numbers is None or numbers.reciprocal_rank == 0:
        return None
    return round(1 / numbers.reciprocal_rank)


def per_question(a: ModeResult, b: ModeResult, cases: list[Question]) -> list[Row]:
    """One row per golden question that either configuration ran."""
    rows = []
    for case in cases:
        na, nb = a.cases.get(case.id), b.cases.get(case.id)
        if na is None and nb is None:
            continue
        rows.append(Row(
            case_id=case.id, kind=case.kind, question=case.question, a_rank=rank(na), b_rank=rank(nb),
            a_ms=na.ms if na else None, b_ms=nb.ms if nb else None, change=change(na, nb),
        ))
    return rows


def count_changes(rows: list[Row]) -> dict[Change, int]:
    counts: dict[Change, int] = {"fixed": 0, "broke": 0, "ranked higher": 0, "ranked lower": 0, "same": 0}
    for row in rows:
        counts[row.change] += 1
    return counts
