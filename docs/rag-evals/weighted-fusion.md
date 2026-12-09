# Weighted fusion vs RRF

|                  |                                                                                   |
| ---------------- | --------------------------------------------------------------------------------- |
| **Code**         | `app/rag_evals/fusion.py` (`min_max()`, `weighted()`, `WeightedRetriever`)        |
| **Modes**        | `weighted-0.3`, `weighted-0.5`, `weighted-0.7` (the number is the vector weight)  |
| **Decision**     | RRF or weighted, chosen by hit rate@5 and MRR in `results.md`                     |

## How it works

1. Each search fetches 20 candidates, like hybrid.
2. **Scale** each list's scores to 0..1 (min-max): its best chunk gets 1, its worst 0.
3. **Combine**: `w × vector + (1 − w) × BM25`. A chunk missing from one list gets 0 from it.

| Chunk | BM25 score → scaled | Vector score → scaled | w = 0.3              | w = 0.7              |
| ----- | ------------------- | --------------------- | -------------------- | -------------------- |
| A     | 15.0 → 1            | 0.20 → 0              | 0.7 × 1 = **0.70**   | 0.3 × 1 = 0.30       |
| B     | 1.0 → 0             | 0.90 → 1              | 0.3 × 1 = 0.30       | 0.7 × 1 = **0.70**   |

The weight decides which search wins a disagreement.

## RRF vs weighted

| Fusion method | How it merges                | Tuning               | Wins when                                        |
| ------------- | ---------------------------- | -------------------- | ------------------------------------------------ |
| RRF           | By rank: `1 / (60 + rank)`   | None                 | Both searches are about equally good             |
| Weighted      | By scaled score, with a weight | One weight to tune | One search is much better; a big lead should survive |

- **RRF ignores how far ahead a chunk is.** First by a mile and first by a hair count the same.
- **Weighted keeps the size of a lead**, but min-max scaling depends on the other chunks in the list, and the weight is tuned on your 80 questions, so it can overfit them.

## Decision

Fill in from your numbers (`results.md`):

- **Chosen fusion method:** weighted-0.7
- **Because:** it is the only mode that beats vector alone (step 4) on both hit@5 and MRR: 75 of 80 questions against 72, and MRR 0.80 against 0.76. Full table in `results.md`.

The rule: if weighted wins by only 1 or 2 questions, prefer the simpler option: no weight to tune and less risk of overfitting 80 questions. The simpler option is RRF only if RRF itself passed step 6. It did not (MRR 0.73, below vector's 0.76), so the fallback here is vector alone, not RRF. Weighted-0.7 beats vector by 3 questions and by 0.04 MRR, so the rule keeps weighted-0.7.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes hybrid weighted-0.3 weighted-0.5 weighted-0.7 --save fusion
```
