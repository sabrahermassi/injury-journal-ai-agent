"""Project 4.1 step 1: one table of every compare run, rebuilt from the saved results.

Each run of app.redesign.compare saves one JSON file in eval/redesign/results/. This reads them all,
keeps the full runs (every golden question; --limit tries are left out) and writes
docs/redesign/benchmark-results.md, so the numbers in the docs always come from the saved files.
Fake data only, so the table can go in git.

Run: uv run python -m app.redesign.benchmark
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.redesign.compare import RESULTS_DIR, load_golden

OUT = Path("docs/redesign/benchmark-results.md")
KINDS = ("count", "date", "value", "advice", "trend", "quote", "none", "aggregate")
UNNAMED_MODEL = "qwen2.5-3b"  # files saved before --model existed always used LLM_MODEL from .env, which was 3B

# Three name formats, oldest first: compare-80-notes-<time>, compare-80-notes-<model>-<time>,
# compare-<user>-80-notes-<model>-<time>. Files without a user were all on the extracted fields.
NAME = re.compile(
    r"compare-(?:(?P<user>synthetic(?:-truth)?)-)?(?P<notes>\d+)-notes-(?:(?P<model>.+)-)?(?P<stamp>\d{8}-\d{4})\.json"
)


@dataclass
class Run:
    stamp: str
    strategy: str
    model: str
    fields: str  # "extracted" or "true"
    notes: int
    rows: list[dict[str, Any]]


def load_runs(folder: Path | None = None, questions: int | None = None) -> list[Run]:
    """One Run per strategy per file, oldest first. Only runs that answered every golden question."""
    full = questions if questions is not None else len(load_golden())
    runs = []
    for path in sorted((folder or RESULTS_DIR).glob("compare-*.json")):
        name = NAME.fullmatch(path.name)
        if not name:
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        for strategy in dict.fromkeys(str(r["strategy"]) for r in rows):  # keeps the order they ran in
            mine = [r for r in rows if r["strategy"] == strategy]
            if len(mine) != full:
                continue
            runs.append(Run(
                stamp=name["stamp"], strategy=strategy, model=name["model"] or UNNAMED_MODEL,
                fields="true" if name["user"] == "synthetic-truth" else "extracted",
                notes=int(name["notes"]), rows=mine,
            ))
    return sorted(runs, key=lambda r: r.stamp)


def when(stamp: str) -> str:
    """'20261210-2351' -> '2026-12-10 23:51'."""
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:]}"


def kind_score(rows: list[dict[str, Any]], kind: str) -> str:
    mine = [r for r in rows if r["kind"] == kind]
    return f"{sum(bool(r['correct']) for r in mine)}/{len(mine)}" if mine else "-"


def tables(runs: list[Run]) -> list[str]:
    lines = [
        "| # | Run at | Option | Model | Fields | Right | % | Avg time | Model calls | Tokens per question |",
        "| - | ------ | ------ | ----- | ------ | ----- | - | -------- | ----------- | ------------------- |",
    ]
    for number, run in enumerate(runs, start=1):
        n = len(run.rows)
        right = sum(bool(r["correct"]) for r in run.rows)
        seconds = sum(float(r["seconds"]) for r in run.rows) / n
        calls = sum(int(r["calls"]) for r in run.rows) / n
        tokens = round(sum(int(r["context_tokens"]) for r in run.rows) / n)
        lines.append(f"| {number} | {when(run.stamp)} | {run.strategy} | {run.model} | {run.fields} | "
                     f"{right}/{n} | {round(100 * right / n)}% | {seconds:.1f} s | {calls:.1f} | {tokens:,} |")
    lines += ["", "By kind of question (right / asked):", ""]
    lines.append("| # | Option | " + " | ".join(KINDS) + " |")
    lines.append("| - | ------ | " + " | ".join("-" * len(k) for k in KINDS) + " |")
    for number, run in enumerate(runs, start=1):
        lines.append(f"| {number} | {run.strategy} | " + " | ".join(kind_score(run.rows, k) for k in KINDS) + " |")
    routed = [(number, run) for number, run in enumerate(runs, start=1) if any(r.get("route") for r in run.rows)]
    if routed:
        lines += ["", "Where the combination sent each question:", ""]
        for number, run in routed:
            routes = sorted({str(r["route"]) for r in run.rows if r.get("route")})
            counts = ", ".join(f"{route} {sum(r.get('route') == route for r in run.rows)}" for route in routes)
            lines.append(f"- Run {number}: {counts}")
    return lines


def main() -> None:
    runs = load_runs()
    if not runs:
        raise SystemExit(f"No full runs in {RESULTS_DIR}: run app.redesign.compare first.")
    text = "\n".join([
        "# Benchmark results (generated)",
        "",
        ("Written by `uv run python -m app.redesign.benchmark` from the files in `eval/redesign/results/`. "
         "Don't edit by hand: run it again after a new compare run. What the runs mean: [benchmark.md](benchmark.md)."),
        "",
        *tables(runs),
        "",
    ])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
