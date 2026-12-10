from pathlib import Path

import pytest
from matplotlib.figure import Figure

from app.rag_evals.chart import (
    ModeScores,
    collect,
    draw,
    footnote,
    format_table,
    judge_path,
)
from app.rag_evals.judge import JudgedCase, JudgeSummary
from app.rag_evals.results import ModeResult, Results

VALID = JudgedCase(case_id="g001", answered=True, faithful=True, relevant=True)


def mode(hit_rate: float, mrr: float) -> ModeResult:
    return ModeResult(run_id="r", hit_rate=hit_rate, recall=hit_rate, mrr=mrr, avg_ms=10.0, hit_rate_by_kind={}, cases={})


def write_inputs(directory: Path) -> None:
    results = Results(
        created="2026-12-07T00:00:00+00:00", k=5, filters=False,
        modes={"bm25": mode(0.78, 0.63), "hybrid": mode(0.8, 0.66), "weighted-0.5": mode(0.7, 0.5)},
    )
    (directory / "final.json").write_text(results.model_dump_json(), encoding="utf-8")
    judged = JudgeSummary(mode="hybrid", judge_model="qwen2.5:3b", run_id="j", questions=80, answered=60,
                          faithfulness=0.9, answer_relevance=0.7, cases=[VALID])
    (directory / "judge-hybrid-qwen2.5-3b.json").write_text(judged.model_dump_json(), encoding="utf-8")


def test_collect_joins_retrieval_and_judge_scores(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    rows = collect("final", tmp_path)
    assert rows == [
        ModeScores("bm25", 0.78, 0.63, None, None),  # not judged yet: no faithfulness bars
        ModeScores("hybrid", 0.8, 0.66, 0.9, 0.7, judged=80),
    ]  # vector and weighted-0.7+minilm weren't run; weighted-0.5 isn't one of the chart's modes


def test_collect_reads_only_the_chosen_judge_models_files(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    rows = collect("final", tmp_path, judge_model="qwen2.5:7b")  # no files from this judge
    assert [(r.mode, r.faithfulness) for r in rows] == [("bm25", None), ("hybrid", None)]


def test_judge_path_matches_the_judges_file_name(tmp_path: Path) -> None:
    assert judge_path("weighted-0.7+minilm", "qwen2.5:3b", tmp_path).name == "judge-weighted-0.7+minilm-qwen2.5-3b.json"


def test_draw_and_save(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    fig = draw(collect("final", tmp_path))
    assert isinstance(fig, Figure)
    legend = fig.axes[0].get_legend()
    assert legend is not None
    labels = [t.get_text() for t in legend.get_texts()]
    assert labels == ["BM25", "Hybrid (RRF)"]  # one legend entry per mode, even with missing bars
    fig.savefig(tmp_path / "chart.png")
    assert (tmp_path / "chart.png").stat().st_size > 1000


def test_format_table_shows_a_dash_for_missing_scores() -> None:
    table = format_table([ModeScores("bm25", 0.78, 0.63, None, None)])
    assert table.splitlines()[-1] == "| BM25 | 0.78 | 0.63 | – | – |"


def test_footnote_says_how_many_were_judged_and_what_is_missing() -> None:
    rows = [ModeScores("bm25", 0.78, 0.63, None, None), ModeScores("hybrid", 0.8, 0.66, 0.9, 0.7, judged=20)]
    assert footnote(rows) == (
        "Faithfulness and answer relevance: 20 questions judged.  No bar = not measured yet: BM25."
    )


def test_collect_rejects_results_saved_with_another_k(tmp_path: Path) -> None:
    results = Results(created="2026-12-07T00:00:00+00:00", k=10, filters=False, modes={"bm25": mode(0.9, 0.7)})
    (tmp_path / "ten.json").write_text(results.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="k=10"):
        collect("ten", tmp_path)


@pytest.mark.parametrize(
    ("cases", "expected"),
    [
        ([JudgedCase(case_id="g001", answered=True, faithful=None, relevant=True)], None),  # no valid verdict
        ([JudgedCase(case_id="g001", answered=False, faithful=None, relevant=False)], None),  # all refused
        ([JudgedCase(case_id="g001", answered=True, faithful=False, relevant=True)], 0.0),  # measured 0%: kept
    ],
)
def test_faithfulness_is_missing_unless_some_answer_was_judged(
    tmp_path: Path, cases: list[JudgedCase], expected: float | None
) -> None:
    write_inputs(tmp_path)
    judged = JudgeSummary(mode="hybrid", judge_model="qwen2.5:3b", run_id="j", questions=1, answered=1,
                          faithfulness=0.0, answer_relevance=1.0, cases=cases)
    (tmp_path / "judge-hybrid-qwen2.5-3b.json").write_text(judged.model_dump_json(), encoding="utf-8")
    hybrid = next(r for r in collect("final", tmp_path) if r.mode == "hybrid")
    assert hybrid.faithfulness == expected
