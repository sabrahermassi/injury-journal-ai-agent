# Query rewriting

|                  |                                                                                  |
| ---------------- | -------------------------------------------------------------------------------- |
| **Code**         | `app/rag_evals/rewrite.py`                                                       |
| **Modes**        | `hybrid+rewrite`, `hybrid+multi-query`, `hybrid+hyde`                            |
| **Rule**         | Each can help or hurt: keep one only if the numbers say so                       |

## The three techniques

```mermaid
flowchart LR
    Q["Question"]
    L["LLM changes it"]
    S["Hybrid search"]
    T["Top 5"]

    Q --> L
    L --> S
    S --> T
```

| Technique   | What the LLM writes                                   | Example for "Did my finger need to be sewn up?"                     |
| ----------- | ----------------------------------------------------- | ------------------------------------------------------------------- |
| Rewrite     | One clearer search query                              | "finger cut stitches"                                               |
| Multi-query | 3 more phrasings; all 4 are searched, merged with RRF | "stitches finger", "deep cut finger closed", "finger wound treatment" |
| HyDE        | A made-up note passage that would answer it           | "The cut was deep but closed by itself, so no stitches."           |

- **HyDE** (hypothetical document embeddings): a fake answer often looks more like the real note than the question does. Its made-up details are only used for searching, never shown.
- **Multi-query** costs the most: one model call plus four searches per question.

## Safety rules

- Every reply is validated with Pydantic. An invalid reply falls back to searching with the original question.
- Multi-query always keeps the original question, and drops empty or repeated phrasings.
- The model's tokens go into the query log, so each technique's cost is measured.

## On the chosen pipeline

The modes above wrap hybrid (RRF), the course's original setup. The pipeline chosen in steps 7 and 8 is weighted 0.7 + MiniLM, so each technique is also tested there:

```mermaid
flowchart LR
    Q["Question"] --> T["LLM changes it"]
    T --> S["Weighted 0.7"]
    S --> R["MiniLM rerank"]
    R --> K["Top 5"]
```

- **LLM changes it**: rewrite, multi-query or HyDE.
- **Weighted 0.7**: the step 7 search, top 20 candidates.
- The changed question is only used for searching. MiniLM judges the 20 passages against what the user actually asked: a rewrite can drift from the meaning, and HyDE's passage is made up.
- Modes: `weighted-0.7+rewrite+minilm`, `weighted-0.7+multi-query+minilm`, `weighted-0.7+hyde+minilm`. The baseline is `weighted-0.7+minilm` (step 8: 79 of 80).
- With only 1 miss left, hit@5 can gain at most 1 question here. The point is to practise the techniques and measure their cost; they matter more on long documents, where questions and text differ more.

## The exercise: your 10 worst questions

Take the questions hybrid missed (the "Missed" line of the harness), and run only those:

```bash
uv run --env-file .env python -m app.rag_evals.harness --mode hybrid      # note the missed ids
uv run --env-file .env python -m app.rag_evals.compare --modes hybrid hybrid+rewrite hybrid+multi-query hybrid+hyde \
    --cases g031 g032 g037 ...
```

Then run all 80, because a rewrite that fixes bad questions can break good ones:

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes hybrid hybrid+rewrite hybrid+multi-query hybrid+hyde --save rewriting
```
