# Faithfulness judge

|                  |                                                                                     |
| ---------------- | ----------------------------------------------------------------------------------- |
| **Code**         | `app/rag_evals/judge.py`; `answer_from_chunks()` split out of `app/ask_notes/answer.py` |
| **What it does** | Grades generated answers: faithful to the passages? relevant to the question?       |
| **Check**        | A random sample graded by hand, to see how often you agree with the judge           |

## How it works

```mermaid
flowchart LR
    Q["Question"]
    S["Search mode"]
    A["P2 answer"]
    J["LLM judge"]
    H["Hand check"]

    Q --> S
    S --> A
    A --> J
    J --> H
```

- **Search mode**: any mode (hybrid by default) finds the top 5 chunks.
- **P2 answer**: Project 2 answers from those chunks, with its word-for-word quote check, retry and refusal.
- **LLM judge**: two yes/no questions about the answer, given the question and the passages:
  - **faithful**: is every claim supported by the passages? Any detail not in them means no.
  - **relevant**: does it address the question asked?
- **Hand check**: 5 random answers written to `data/rag_evals/hand_check.jsonl` (never committed: it holds answer text). You set `my_faithful` and `my_relevant`, then `--agreement` prints how often you and the judge agree.

## Why a judge when quotes are already checked

Project 2's quote check proves every quote is real. It can't prove the **answer agrees** with its quotes: "No X-ray was needed" quoted next to the answer "She ordered an X-ray" passes the quote check. The judge catches that.

## The two rates

| Rate                 | Formula                                  | A refusal counts as                    |
| -------------------- | ---------------------------------------- | -------------------------------------- |
| **Faithfulness**     | faithful answers / judged answers        | Left out: it makes no claim            |
| **Answer relevance** | relevant answers / all questions         | Not relevant: it doesn't answer        |

So refusing everything can't score well: faithfulness has nothing to count, and relevance drops to 0.

## Limits

- The judge is the same small model that wrote the answer. It can miss its own mistakes; that's why you check a sample by hand.
- An invalid verdict is left out of faithfulness (not counted as faithful).
- Ragas (a Python library for these scores) isn't used: it is a new dependency and calls an LLM per metric. The plan suggests trying it; add it only if you want to compare.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.judge --mode hybrid --limit 20 --hand-check 5
# grade data/rag_evals/hand_check.jsonl by hand, then:
uv run python -m app.rag_evals.judge --agreement
```

Verdicts are saved to `eval/rag_evals/results/judge-<mode>.json` (case ids and true/false only) and to the query log (`faithful`, `answer_relevant` columns).
