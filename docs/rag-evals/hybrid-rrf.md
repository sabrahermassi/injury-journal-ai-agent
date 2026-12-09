# Hybrid search with RRF

|                  |                                                                              |
| ---------------- | ---------------------------------------------------------------------------- |
| **Code**         | `app/rag_evals/fusion.py` (`rrf()`, `HybridRetriever`, mode `hybrid`)        |
| **What it does** | Runs BM25 and vector search, merges the two lists by rank                    |
| **Rule**         | Keep hybrid only if it beats **both** BM25 and vector on hit rate@5 and MRR  |

## How it works

```mermaid
flowchart LR
    Q["Question"]
    B["BM25 top 20"]
    V["Vector top 20"]
    F["RRF merge"]
    T["Top 5"]

    Q --> B
    Q --> V
    B --> F
    V --> F
    F --> T
```

- Each search fetches 20 candidates, so a chunk ranked 8th by one search can still win if the other ranks it high.
- **RRF merge**: every chunk gets `1 / (60 + rank)` from each list it is in, added up.

| Chunk | BM25 rank | Vector rank | RRF score                       |
| ----- | --------- | ----------- | ------------------------------- |
| A     | 1         | not in list | 1/61 = 0.0164                   |
| B     | 2         | 2           | 1/62 + 1/62 = **0.0323**        |
| C     | not in list | 1         | 1/61 = 0.0164                   |

B wins: both searches agree it is good, even though neither ranked it first.

## Why ranks, not scores

BM25 scores run from 0 to about 20 and change with each question; cosine scores run from 0 to 1. Adding them would let BM25 drown out vector search. Ranks mean the same in both lists, so RRF needs no tuning. K = 60 comes from the original RRF paper: it keeps one first place from beating two good places.

The alternative, weighted fusion of scaled scores, is step 7.

## Decision

Keep hybrid only if it beats both baselines on hit rate@5 and MRR (`results.md`). If one search is much better than the other, RRF can pull the good one down, and then hybrid loses.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector hybrid --save hybrid
```
