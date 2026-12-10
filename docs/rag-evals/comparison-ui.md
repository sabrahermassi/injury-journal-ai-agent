# Comparison UI

|                  |                                                                                    |
| ---------------- | ---------------------------------------------------------------------------------- |
| **Code**         | `app/rag_evals/ui.py` (the Streamlit page), `app/rag_evals/comparison.py` (its logic) |
| **What it does** | Pick two configurations, see per question what got fixed, broke or moved          |
| **Reads**        | `eval/rag_evals/results/*.json` (ids and numbers) and the golden questions only    |

## What you see

- **Two pickers**: configuration A and B. A configuration is one mode in one saved file, for example `baselines: bm25` or `rerank: hybrid+rerank`.
- **Headline numbers**: hit@5, recall@5, MRR and average ms for each; B shows its difference from A.
- **One line of changes**: from A to B, how many questions were fixed, broke, ranked higher, ranked lower, or stayed the same.
- **The table**: one row per question: its kind, the question, the position of the first right chunk in A and in B (`miss` = not in the top 5), the change, and the time.
- **Filters**: only questions that changed (on by default), and by kind (keyword, paraphrase, multi, filtered).

| Change        | Meaning                                    |
| ------------- | ------------------------------------------ |
| ✅ fixed      | Missed in A, found in B                    |
| ❌ broke      | Found in A, missed in B                    |
| ⬆ higher      | Found in both, ranked higher in B          |
| ⬇ lower       | Found in both, ranked lower in B           |

The "broke" rows matter most: a technique that wins on average can still break questions that worked.

## Why it reads saved files

The page uses no database, no model and no notes. That makes it fast, testable, and safe to put online as the live demo (step 13). The files are written by `compare --save NAME`.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector --save baselines   # at least two modes
uv run streamlit run app/rag_evals/ui.py
```

Open http://localhost:8501.
