import json
from pathlib import Path

import pytest

from app.redesign import benchmark


def row(strategy: str, kind: str, correct: object, route: str | None = None, case_id: str = "") -> dict[str, object]:
    out: dict[str, object] = {"case_id": case_id or f"q-{kind}", "kind": kind, "strategy": strategy, "correct": correct,
                              "seconds": 2.0, "calls": 1, "context_tokens": 100, "answer": "a", "error": None, "sql": []}
    if route:
        out["route"] = route
    return out


class FakeCase:
    id = "q-count"


def save(folder: Path, name: str, rows: list[dict[str, object]]) -> None:
    (folder / name).write_text(json.dumps(rows), encoding="utf-8")


def test_reads_all_three_name_formats_and_skips_short_runs(tmp_path: Path) -> None:
    save(tmp_path, "compare-80-notes-20261210-2100.json",
         [row("rag", "count", True), row("rag", "date", False), row("cag", "count", True), row("cag", "date", True)])
    save(tmp_path, "compare-80-notes-qwen2.5-7b-20261210-2200.json", [row("cag", "count", True), row("cag", "date", True)])
    save(tmp_path, "compare-synthetic-truth-80-notes-qwen2.5-3b-20261210-2300.json",
         [row("sql", "count", False), row("sql", "date", False)])
    save(tmp_path, "compare-synthetic-80-notes-qwen2.5-3b-20261210-2000.json", [row("rag", "count", True)])  # a --limit try
    save(tmp_path, "notes.json", [])

    runs = benchmark.load_runs(tmp_path, questions=["q-count", "q-date"])

    assert [(r.stamp, r.strategy, r.model, r.fields) for r in runs] == [
        ("20261210-2100", "rag", "qwen2.5-3b", "extracted"),
        ("20261210-2100", "cag", "qwen2.5-3b", "extracted"),
        ("20261210-2200", "cag", "qwen2.5-7b", "extracted"),
        ("20261210-2300", "sql", "qwen2.5-3b", "true"),
    ]


def test_tables_show_totals_kinds_and_routes(tmp_path: Path) -> None:
    save(tmp_path, "compare-synthetic-80-notes-qwen2.5-3b-20261210-2358.json",
         [row("combo", "count", True, "rag-best"), row("combo", "advice", False, "cag")])
    lines = benchmark.tables(benchmark.load_runs(tmp_path, questions=["q-count", "q-advice"]))
    text = "\n".join(lines)

    assert "| 1 | 2026-12-10 23:58 | combo | qwen2.5-3b | extracted | 1/2 | 50% | 2.0 s | 1.0 | 100 |" in text
    assert "| 1 | combo | 1/1 | - | - | 0/1 | - | - | - | - |" in text
    assert "- Run 1: cag 1, rag-best 1" in text


def test_main_writes_the_doc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    save(tmp_path, "compare-synthetic-80-notes-qwen2.5-3b-20261210-2358.json", [row("cag", "count", True)])
    monkeypatch.setattr(benchmark, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(benchmark, "OUT", tmp_path / "out" / "benchmark-results.md")
    monkeypatch.setattr(benchmark, "load_golden", lambda: [FakeCase()])

    benchmark.main()

    assert "| 1 | cag | 1/1 |" in (tmp_path / "out" / "benchmark-results.md").read_text(encoding="utf-8")


def test_main_with_no_runs_says_what_to_do(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(benchmark, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(benchmark, "load_golden", lambda: [FakeCase()])
    with pytest.raises(SystemExit, match="run app.redesign.compare first"):
        benchmark.main()


def test_a_question_asked_twice_is_not_a_full_run(tmp_path: Path) -> None:
    save(tmp_path, "compare-synthetic-80-notes-qwen2.5-3b-20261210-2100.json",
         [row("cag", "count", True, case_id="q1"), row("cag", "count", True, case_id="q1")])
    assert benchmark.load_runs(tmp_path, questions=["q1", "q2"]) == []


@pytest.mark.parametrize("bad", [
    {"correct": "false"}, {"correct": 1}, {"seconds": -1}, {"calls": -1}, {"context_tokens": None}, {"seconds": "nan"},
])
def test_a_bad_row_stops_the_report(tmp_path: Path, bad: dict[str, object]) -> None:
    broken = {**row("cag", "count", True), **bad}
    save(tmp_path, "compare-synthetic-80-notes-qwen2.5-3b-20261210-2100.json", [broken])
    with pytest.raises(SystemExit, match="not a valid results file"):
        benchmark.load_runs(tmp_path, questions=["q-count"])


def test_reads_the_new_name_with_seconds_and_a_random_part(tmp_path: Path) -> None:
    save(tmp_path, "compare-synthetic-80-notes-qwen2.5-3b-20261210-235107-a1b2c3.json", [row("cag", "count", True)])
    runs = benchmark.load_runs(tmp_path, questions=["q-count"])
    assert [(r.stamp, r.model) for r in runs] == [("20261210-235107-a1b2c3", "qwen2.5-3b")]
    assert benchmark.when(runs[0].stamp) == "2026-12-10 23:51"
