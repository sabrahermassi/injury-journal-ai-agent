# Reranking

|                  |                                                                                 |
| ---------------- | ------------------------------------------------------------------------------- |
| **Code**         | `app/rag_evals/rerank.py` (`rerank()`, `RerankRetriever`, mode `hybrid+rerank`) |
| **What it does** | Retrieve 20, let the LLM score each against the question, keep the best 5       |
| **Question**     | Is the gain in hit rate and MRR worth the extra time and tokens?                |

## How it works

```mermaid
flowchart LR
    Q["Question"]
    H["Hybrid top 20"]
    L["LLM scores"]
    S["Sort"]
    T["Top 5"]

    Q --> H
    H --> L
    L --> S
    S --> T
```

- **Hybrid top 20**: fast and rough. BM25 and vectors score the question and each chunk separately.
- **LLM scores**: one call to your local model with the question and all 20 numbered passages. It returns a score from 0 to 10 for each: 10 = answers the question, 5 = same topic but doesn't answer, 0 = unrelated. Reading question and passage together is what makes it more accurate.
- **Sort**: by the model's score; ties keep the hybrid order.

The same reranker also runs on top of weighted fusion (mode `weighted-0.7+rerank`), the method chosen in step 7, so the gain is measured against your real first stage, not only against RRF.

## Safety rules

- The reply is validated with Pydantic (scores must be 0 to 10). An invalid reply keeps the hybrid order: reranking can only help, never break a search.
- A passage the model forgot to score gets 0.
- The model's tokens go into the query log row (`input_tokens`, `output_tokens`), so the cost of reranking is measured, not guessed.

## Kinds of reranker

| Reranker                         | Speed        | Needs                         | This project       |
| -------------------------------- | ------------ | ----------------------------- | ------------------ |
| LLM as reranker                  | Slowest      | The LLM you already run       | ✅ first version   |
| Cross-encoder (e.g. `bge-reranker`) | Fast      | A new Python model dependency | not yet            |
| Hosted rerank API (e.g. Cohere)  | Fast         | An API key; notes leave your machine | not for health notes |

## Is it worth it?

Fill in from your numbers (`results.md`): the gain in hit@5 and MRR, against the extra milliseconds and tokens per question.

```sql
SELECT search_mode, avg(input_tokens) AS input_tokens, avg(output_tokens) AS output_tokens,
       avg(retrieval_ms) AS avg_ms
FROM query_log WHERE feature = 'eval' AND search_mode IN ('hybrid', 'hybrid+rerank', 'weighted-0.7', 'weighted-0.7+rerank')
GROUP BY search_mode;
```

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes hybrid hybrid+rerank weighted-0.7 weighted-0.7+rerank --save rerank
```
