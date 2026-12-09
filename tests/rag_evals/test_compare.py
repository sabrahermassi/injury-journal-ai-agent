from pathlib import Path

import pytest

from app.core.query_log import QueryTrace
from app.rag_evals import compare as compare_module
from app.rag_evals.compare import compare, format_table, load_results, save
from app.rag_evals.golden import load_golden, load_notes
from app.rag_evals.harness import resolve_note_ids


def test_compare_runs_each_mode_and_saves_numbers_only(
    eval_user: str, saved_traces: list[QueryTrace], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = load_golden()[:10]
    results = compare(["bm25", "vector"], cases, resolve_note_ids(load_notes(), eval_user), "nomic-embed-text",
                      k=5, filters=False, user_id=eval_user)
    assert list(results.modes) == ["bm25", "vector"]
    assert len(saved_traces) == 20  # 10 questions x 2 modes, one log row each
    assert {t.search_mode for t in saved_traces} == {"bm25", "vector"}
    assert set(results.modes["bm25"].cases) == {c.id for c in cases}
    assert "bm25" in format_table(results)

    monkeypatch.setattr(compare_module, "RESULTS_DIR", tmp_path)
    path = save(results, "test")
    assert load_results(path) == results
    saved = path.read_text(encoding="utf-8")
    assert all(c.question not in saved for c in cases)  # no question or note text in the file
