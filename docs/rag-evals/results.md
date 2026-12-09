# Results

Every number on the 80 golden questions, k = 5. Each step adds its row. "Run on your machine" means the number needs Ollama (`nomic-embed-text`, `qwen2.5:3b`): fill it in from the command shown.

## Baselines (step 4)

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector --save baselines
```

| Mode   | Hit@5   | Recall@5 | MRR      | Avg ms | Keyword | Paraphrase | Multi | Filtered |
| ------ | ------- | -------- | -------- | ------ | ------- | ---------- | ----- | -------- |
| BM25   | 78%     | 77%      | 0.64     | 16     | 93%     | 71%        | 75%   | 25%      |
| Vector | **90%** | **89%**  | **0.76** | 47     | 87%     | **90%**    | 100%  | 100%     |

- **BM25 numbers are real**: BM25 needs no model, only the text and the chunker, so they are the same on your machine (milliseconds will differ).
- Filtered questions are vague on purpose ("How bad was the knee pinch?"); without their date filter, BM25 finds the right note only 1 time in 4. Step 5 adds the filters.
- BM25 missed 18: g011, g019, g031, g032, g037, g038, g041, g048, g051, g052, g053, g059, g063, g064, g074, g078, g079, g080. Most are paraphrases ("sewn up" vs "stitches", "crash my bicycle" vs "fall on my bike").
