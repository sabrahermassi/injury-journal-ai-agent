# Metadata filters and thresholds

|                  |                                                                                   |
| ---------------- | --------------------------------------------------------------------------------- |
| **Filters**      | `--filters` on the harness and compare: filtered questions use their golden date filter |
| **Threshold**    | `app/rag_evals/threshold.py`: `ThresholdRetriever` and the threshold sweep         |
| **Why**          | Both shrink what reaches the model; each has a cost                               |

## Three ways to limit results

| Method        | What it does                                         | Cost                                                    |
| ------------- | ---------------------------------------------------- | ------------------------------------------------------- |
| Top-k         | Always returns k chunks                              | Returns k even when none is any good                    |
| Threshold     | Drops chunks scoring below a minimum                 | Too strict drops right chunks: recall falls             |
| Metadata filter | Shrinks the search space before similarity runs (body part, severity, dates) | Wrong or missing fields hide the right note |

## Filters

```mermaid
flowchart LR
    Q["Question"]
    F["Date filter"]
    S["Search"]
    T["Top 5"]

    Q --> F
    F --> S
    S --> T
```

- The 4 `filtered` golden questions are vague on purpose: "How bad was the knee pinch?" matches five notes. With the filter "October 2026", only one is left.
- Filters use the fields extracted when a note is saved (Project 1 extraction). If the model extracted a wrong date, the filter hides the right note: filters are only as good as extraction.
- BM25 and vector take the same filters, in the same SQL `WHERE`.

## Threshold sweep

Each question is searched once; then every threshold from 0.2 to 0.8 is applied to the same list:

- **recall@5** on the 80 golden questions: should stay high.
- **unanswerable kept**: of the 8 questions the notes can't answer (`eval/ask_notes/unanswerable.json`), how many still get a chunk. Those chunks reach the model and invite a made-up answer, so this should go down.

```
min score  recall@5  hit@5  unanswerable kept  recall
     0.20       ..%    ..%                ./8  ##########################
     ...
     0.65       ..%    ..%                ./8  ####################
```

Pick the threshold where recall starts to drop: the knee of the bars. Project 2 uses 0.65, chosen on 16 questions; this checks it on 80.

- Only vector scores (cosine, 0 to 1) suit a fixed threshold. BM25 scores have no upper limit and change with the question, so there is no threshold for BM25.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector --filters --save filters
uv run --env-file .env python -m app.rag_evals.threshold --mode vector
```
