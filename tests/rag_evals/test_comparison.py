import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.rag_evals import comparison
from app.rag_evals.comparison import (
    change,
    count_changes,
    load_configs,
    load_questions,
    per_question,
    rank,
)
from app.rag_evals.results import CaseNumbers, ModeResult, Results

UI = Path(__file__).resolve().parents[2] / "app" / "rag_evals" / "ui.py"
HIT_1ST = CaseNumbers(hit=True, recall=1.0, reciprocal_rank=1.0, ms=10)
HIT_3RD = CaseNumbers(hit=True, recall=1.0, reciprocal_rank=1 / 3, ms=12)
PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
MISS = CaseNumbers(hit=False, recall=0.0, reciprocal_rank=0.0, ms=11)


def mode(cases: dict[str, CaseNumbers]) -> ModeResult:
    return ModeResult(run_id="r", hit_rate=0.5, recall=0.5, mrr=0.5, avg_ms=10.0, hit_rate_by_kind={}, cases=cases)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [(MISS, HIT_3RD, "fixed"), (HIT_1ST, MISS, "broke"), (HIT_3RD, HIT_1ST, "ranked higher"),
     (HIT_1ST, HIT_3RD, "ranked lower"), (MISS, MISS, "same"), (None, HIT_1ST, "same")],
)
def test_change(a: CaseNumbers | None, b: CaseNumbers | None, expected: str) -> None:
    assert change(a, b) == expected


def test_rank_turns_reciprocal_rank_back_into_a_position() -> None:
    assert (rank(HIT_1ST), rank(HIT_3RD), rank(MISS), rank(None)) == (1, 3, None, None)


def test_per_question_rows_and_counts() -> None:
    rows = per_question(mode({"g001": MISS, "g002": HIT_1ST}), mode({"g001": HIT_3RD, "g002": HIT_1ST}), load_questions())
    assert [(r.case_id, r.a_rank, r.b_rank, r.change) for r in rows] == [("g001", None, 3, "fixed"), ("g002", 1, 1, "same")]
    assert count_changes(rows)["fixed"] == 1


def write_results(directory: Path, name: str, modes: dict[str, ModeResult]) -> None:
    results = Results(created="2026-12-07T00:00:00+00:00", k=5, filters=False, modes=modes)
    (directory / f"{name}.json").write_text(results.model_dump_json(), encoding="utf-8")


def test_load_configs_labels_each_mode_and_skips_others(tmp_path: Path) -> None:
    write_results(tmp_path, "baselines", {"bm25": mode({}), "vector": mode({})})
    (tmp_path / "judge-hybrid.json").write_text("{}", encoding="utf-8")
    (tmp_path / "broken.json").write_text("not json", encoding="utf-8")
    assert list(load_configs(tmp_path)) == ["baselines: bm25", "baselines: vector"]


# --- the Streamlit page itself, run headless ---
# default_timeout=30: the first run imports Streamlit and pandas, which can take longer than the 3 s default.


def test_page_without_results_explains_what_to_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(comparison, "RESULTS_DIR", tmp_path)
    app = AppTest.from_file(str(UI), default_timeout=30).run()
    assert not app.exception
    assert "compare --modes bm25 vector --save baselines" in app.info[0].value


def test_page_compares_two_configurations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    golden = load_questions()
    a = {c.id: MISS for c in golden[:10]} | {c.id: HIT_1ST for c in golden[10:]}
    b = {c.id: HIT_3RD for c in golden}
    write_results(tmp_path, "baselines", {"bm25": mode(a), "vector": mode(b)})
    monkeypatch.setattr(comparison, "RESULTS_DIR", tmp_path)
    app = AppTest.from_file(str(UI), default_timeout=30).run()
    assert not app.exception
    assert [s.value for s in app.selectbox] == ["baselines: bm25", "baselines: vector"]
    assert "10 fixed" in app.markdown[0].value and "70 ranked lower" in app.markdown[0].value
    assert len(app.dataframe[0].value) == 80  # every question changed
    assert json.dumps(app.dataframe[0].value["change"].tolist(), ensure_ascii=False).count("fixed") == 10


def test_page_shows_the_chart_when_it_exists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_results(tmp_path, "baselines", {"bm25": mode({}), "vector": mode({})})
    chart = tmp_path / "results.png"
    chart.write_bytes(PNG_1PX)
    monkeypatch.setattr(comparison, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(comparison, "CHART_PATH", chart)
    app = AppTest.from_file(str(UI), default_timeout=30).run()
    assert not app.exception
    assert len(app.expander) == 1
    monkeypatch.setattr(comparison, "CHART_PATH", tmp_path / "missing.png")
    assert len(AppTest.from_file(str(UI), default_timeout=30).run().expander) == 0
