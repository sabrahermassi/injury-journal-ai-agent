# Eval harness

|                  |                                                                                      |
| ---------------- | ------------------------------------------------------------------------------------ |
| **Code**         | `app/rag_evals/harness.py`, `metrics.py`, `retrievers.py`                            |
| **What it does** | One command scores any search mode on the 80 golden questions                       |
| **Output**       | Hit rate@k, recall@k and MRR, overall and per kind of question, plus the misses      |

## How it works

```mermaid
flowchart LR
    G["Golden set"]
    R["Retriever"]
    S["Score top k"]
    L["Query log"]
    P["Report"]

    G --> R
    R --> S
    S --> L
    S --> P
```

- **Retriever**: any search mode with the same interface: a `name` and `search(question, top_k, filters)`. This is the strategy pattern: the harness never changes when a new mode is added.
- **Score top k**: plain code compares the top k chunks with the golden passages.
- **Query log**: one row per question, with `feature = 'eval'`, the run id, the case id and the search mode.
- **Report**: the averages, then the averages per kind, then the question ids it missed.

## The three numbers

| Metric       | Question it answers                                         | One question                                                  |
| ------------ | ----------------------------------------------------------- | ------------------------------------------------------------- |
| **Hit rate@k** | Is a right chunk in the top k?                           | 1 or 0                                                        |
| **Recall@k** | What share of the right passages is in the top k?           | 0 to 1; differs from hit only when 2+ passages are needed     |
| **MRR**      | How high is the first right chunk?                          | 1st = 1, 2nd = 0.5, 3rd = 0.33, not in the top k = 0         |

All three are averaged over the questions. MRR here only looks inside the top k (MRR@k).

## The eval notes live apart

The 20 test notes are saved under the user **`eval`** (`python -m app.rag_evals.load_notes`), so your real notes never mix into the numbers, and eval questions never search your real notes.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.load_notes                 # once: save the test notes
uv run --env-file .env python -m app.rag_evals.harness --mode vector --k 5             # no date filters
uv run --env-file .env python -m app.rag_evals.harness --mode vector --k 5 --filters   # with the golden date filters
```

- **Without `--filters`** (the default), the 4 filtered questions are searched with no date range, so their row only shows how a vague question does on its own. It does not measure filtering.
- **With `--filters`**, those 4 questions use their golden date range. The run id ends in `vector+filters-…`, so the two kinds of run never mix in the query log.

```
             questions   hit@5  recall@5    MRR  avg ms
vector              80     ..%       ..%   0.xx     ..
  keyword           30     ..%       ..%   0.xx     ..
  paraphrase        42     ..%       ..%   0.xx     ..
  multi              4     ..%       ..%   0.xx     ..
  filtered           4     ..%       ..%   0.xx     ..
Missed (n): g010, g027, ...
```

The same numbers from the query log, for any run. Check that `questions` is 80: a lower count means some rows failed to save, and the averages then cover fewer questions than the printed report.

```sql
SELECT run_id, search_mode, count(*) AS questions, avg(hit::int) AS hit_rate, avg(recall) AS recall,
       avg(reciprocal_rank) AS mrr, avg(retrieval_ms) AS avg_ms
FROM query_log WHERE feature = 'eval' GROUP BY run_id, search_mode ORDER BY run_id;
```
