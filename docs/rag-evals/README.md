# Project 3: RAG evals

Measure how well the app finds the right passages in your notes, with numbers, then improve retrieval one technique at a time and keep only what the numbers support.

**Live demo:** _add your Streamlit link here_ (see [deploy.md](deploy.md))

![Results chart: hit rate, MRR, faithfulness and answer relevance for each search mode](results.png)

The numbers behind the chart, and every step's numbers, are in [results.md](results.md).

## Files

| File                            | Job                                                                     |
| ------------------------------- | ----------------------------------------------------------------------- |
| `app/core/query_log.sql`        | The `query_log` table: one row per question, ids and numbers only       |
| `app/core/query_log.py`         | The trace: collects ids, scores, outcome, tokens and timings; saves the row |
| `app/core/query_log_report.py`  | Per-feature summary: latency, tokens, refusal and error rates           |
| `tests/core/test_query_log.py`  | Query log tests (the database ones need Postgres)                       |
| `tests/ask_notes/test_query_log_hooks.py` | `/ask` and `/ask/stream` write one row each; answers unchanged |
| `eval/rag_evals/golden.json`    | 80 golden questions, each with the exact passages that should be retrieved |
| `app/rag_evals/golden.py`       | Loads and checks the golden set (Pydantic)                              |
| `app/rag_evals/load_notes.py`   | Saves the 20 test notes under the user `eval`, apart from your real notes |
| `app/rag_evals/retrievers.py`   | The `Retriever` interface and every search mode behind it               |
| `app/rag_evals/metrics.py`      | Hit@k, recall@k and reciprocal rank for one question; averages          |
| `app/rag_evals/harness.py`      | Runs the golden set through one search mode, logs and prints the scores |
| `app/rag_evals/bm25.py`         | BM25 keyword search: Postgres stems the words, Python scores them       |
| `app/rag_evals/compare.py`      | Runs several modes, prints one table, saves the numbers to `eval/rag_evals/results/` |
| `app/rag_evals/threshold.py`    | Threshold sweep: recall and unanswerable questions kept, per minimum score |
| `app/rag_evals/fusion.py`       | Hybrid search: BM25 + vector merged with RRF, or with weighted scaled scores |
| `app/rag_evals/rerank.py`       | LLM reranker: retrieve 20, score each 0 to 10, keep the best 5          |
| `app/rag_evals/rewrite.py`      | Query rewriting: rewrite, multi-query and HyDE                          |
| `app/rag_evals/judge.py`        | LLM judge: faithfulness and answer relevance, plus a hand check         |
| `app/rag_evals/comparison.py`   | Per-question comparison of two configurations (plain Python)            |
| `app/rag_evals/ui.py`           | Streamlit page: pick two configurations, see what was fixed or broke    |
| `app/rag_evals/chart.py`        | The results chart: four scores per mode, saved to `docs/rag-evals/results.png` |
| `app/rag_evals/results.py`      | The saved results' format (Pydantic only, so the online page stays light) |
| `app/rag_evals/requirements.txt` | The three packages the online demo needs (streamlit, pandas, pydantic) |
| `tests/rag_evals/`              | This project's tests                                                    |

## Commands

| Command                                                         | What it does                                  |
| --------------------------------------------------------------- | --------------------------------------------- |
| `uv run --env-file .env python -m app.ask_notes.setup_db`       | Creates the tables, `query_log` included      |
| `uv run --env-file .env python -m app.core.query_log_report`    | Per-feature summary of the last 7 days        |
| `uv run python -m app.rag_evals.golden`                         | Checks the golden set against the test notes  |
| `uv run --env-file .env python -m app.rag_evals.load_notes`     | Saves the test notes for the evals (once)     |
| `uv run --env-file .env python -m app.rag_evals.harness --mode vector --k 5` | Scores one search mode           |
| `uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector --save baselines` | Compares modes, saves the numbers |
| `uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector --filters --save filters` | The same, with the golden date filters |
| `uv run --env-file .env python -m app.rag_evals.threshold --mode vector` | Threshold sweep from 0.2 to 0.8 |
| `uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector hybrid --save hybrid` | Hybrid against both baselines |
| `uv run --env-file .env python -m app.rag_evals.compare --modes hybrid weighted-0.3 weighted-0.5 weighted-0.7 --save fusion` | RRF vs weighted fusion |
| `uv run --env-file .env python -m app.rag_evals.compare --modes hybrid hybrid+rerank --save rerank` | With and without reranking |
| `uv run --env-file .env python -m app.rag_evals.compare --modes hybrid hybrid+rewrite hybrid+multi-query hybrid+hyde --save rewriting` | The three rewriting techniques (add `--cases g031 ...` for a few questions) |
| `uv run --env-file .env python -m app.rag_evals.judge --mode hybrid --limit 20 --hand-check 5` | Judges 20 answers, writes 5 for you to grade |
| `uv run python -m app.rag_evals.judge --agreement` | How often you and the judge agree |
| `uv run streamlit run app/rag_evals/ui.py` | The comparison UI on http://localhost:8501 |
| `uv run python -m app.rag_evals.chart --results final` | Draws the results chart and prints its table (see [chart.md](chart.md) for the inputs) |

## Docs

- [Query log](query-log.md): what each row holds, what is never logged, and how the evals reuse it.
- [Golden set](golden-set.md): the 80 questions, why passages and not chunk ids, and the checks.
- [Eval harness](eval-harness.md): the three numbers, the `Retriever` interface, and how to run it.
- [BM25](bm25.md): the formula in plain words, BM25 vs vector, and the trade-offs.
- [Filters and thresholds](filters-and-thresholds.md): top-k vs threshold vs filter, and the sweep.
- [Hybrid with RRF](hybrid-rrf.md): how RRF merges two lists, why ranks not scores, the keep rule.
- [Weighted fusion vs RRF](weighted-fusion.md): scaling, the weight, when each wins, and the decision.
- [Reranking](reranking.md): the LLM reranker, its safety rules, kinds of reranker, and the cost.
- [Query rewriting](query-rewriting.md): rewrite, multi-query and HyDE, with an example of each.
- [Faithfulness judge](judge.md): why a judge when quotes are checked, the two rates, the hand check.
- [Comparison UI](comparison-ui.md): what the page shows, what "fixed" and "broke" mean, how to run it.
- [Deploy the live demo](deploy.md): why it's safe online, what to commit, and the Streamlit Cloud steps.
- [Results chart](chart.md): what the four scores mean, the rules the chart follows, the commands.
- [Results](results.md): every number so far, step by step.
- [Streaming with a check at the end](../ask-notes/streaming.md): why answers stream before their quotes are checked.

## Status

- [x] Step 1: Observability: query log
- [x] Step 2: Golden dataset
- [x] Step 3: Eval harness
- [x] Step 4: Baselines: BM25 and vector
- [x] Step 5: Metadata filters and thresholds
- [x] Step 6: Hybrid with RRF
- [x] Step 7: Weighted fusion vs RRF
- [x] Step 8: Reranking
- [x] Step 9: Query rewriting
- [x] Step 10: Faithfulness judge
- [x] Step 11: Comparison UI
- [x] Step 12: Results chart
- [x] Step 13: Deploy and README
- [ ] Step 14: Write your notes
