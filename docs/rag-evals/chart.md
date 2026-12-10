# Results chart

One picture of the whole project: four scores for each search mode, side by side.

![Results chart](results.png)

(The image appears once you run the commands below on your machine. Nothing fake is committed.)

## What it shows

| Score            | Where it comes from                         | What it means                                        |
| ---------------- | ------------------------------------------- | ---------------------------------------------------- |
| Hit rate@5       | `compare --save final`                      | How often a right passage is in the top 5            |
| MRR              | `compare --save final`                      | How high the first right passage is (1 = always first) |
| Faithfulness     | `judge --mode <mode> --limit 20`            | Of the answers given, how many only say what the passages say |
| Answer relevance | `judge --mode <mode> --limit 20`            | Of all questions, how many got an answer that addresses them |

Modes: BM25 and vector (the baselines), hybrid (RRF), and the chosen pipeline, weighted 0.7 + MiniLM (steps 7 and 8).
The point of the chart: **hybrid only stays if it beats both baselines.**

## Rules it follows

- **One color per mode, always the same.** BM25 is blue, vector orange, hybrid green, weighted 0.7 + MiniLM yellow. The colors were checked for colorblind readers.
- **Every bar has its number on top**, and the command also prints the same numbers as a table. So nobody has to judge heights or tell colors apart.
- **It never pretends.** A score that hasn't been measured has no bar, and the footnote names the mode. The footnote also says how many questions the judge saw (the judge can run on only 20).
- **One scale, 0 to 1.** All four scores are rates, so they share one axis.

## Run it

```bash
uv run --env-file .env python -m app.rag_evals.compare --modes bm25 vector hybrid weighted-0.7+minilm --save final
uv run --env-file .env python -m app.rag_evals.judge --mode bm25 --judge-model qwen2.5:3b --limit 20
uv run --env-file .env python -m app.rag_evals.judge --mode vector --judge-model qwen2.5:3b --limit 20
uv run --env-file .env python -m app.rag_evals.judge --mode hybrid --judge-model qwen2.5:3b --limit 20
uv run --env-file .env python -m app.rag_evals.judge --mode weighted-0.7+minilm --judge-model qwen2.5:3b --limit 20   # already done in step 10
uv run python -m app.rag_evals.chart --results final
```

The last command saves `docs/rag-evals/results.png` and prints the table. Paste the table into [results.md](results.md).

- `--limit 20` judges the first 20 questions per mode, the same 20 as step 10, so all four modes are judged on the same questions. The footnote says "20 questions judged".
- Each `judge` run overwrites `eval/rag_evals/results/judge-<mode>-<judge model>.json`, so the chart uses the latest run for each mode. It reads the qwen2.5:3b judge's files; pass the same `--judge-model` to `judge` and `chart` to use another judge.
- The chart refuses a results file saved with a `--k` other than 5, because its labels say "top 5".
- A mode whose answers got no valid verdict from the judge has no faithfulness bar (not a 0% bar).
- The chart only reads saved files: no database, no model.
