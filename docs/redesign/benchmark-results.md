# Benchmark results (generated)

Written by `uv run python -m app.redesign.benchmark` from the files in `eval/redesign/results/`. Don't edit by hand: run it again after a new compare run. What the runs mean: [benchmark.md](benchmark.md).

| # | Run at | Option | Model | Fields | Right | % | Avg time | Model calls | Tokens per question |
| - | ------ | ------ | ----- | ------ | ----- | - | -------- | ----------- | ------------------- |
| 1 | 2026-12-10 23:00 | rag | qwen2.5-3b | extracted | 41/66 | 62% | 1.1 s | 0.8 | 267 |
| 2 | 2026-12-10 23:00 | cag | qwen2.5-3b | extracted | 46/66 | 70% | 1.4 s | 1.0 | 5,866 |
| 3 | 2026-12-10 23:00 | sql | qwen2.5-3b | extracted | 10/66 | 15% | 2.2 s | 2.0 | 264 |
| 4 | 2026-12-10 23:12 | cag | qwen2.5-7b | extracted | 51/66 | 77% | 1.8 s | 1.0 | 5,866 |
| 5 | 2026-12-10 23:27 | sql | qwen2.5-3b | extracted | 17/66 | 26% | 2.3 s | 2.0 | 305 |
| 6 | 2026-12-10 23:30 | sql | qwen2.5-3b | true | 18/66 | 27% | 2.3 s | 2.0 | 303 |
| 7 | 2026-12-10 23:40 | summary | qwen2.5-3b | extracted | 42/66 | 64% | 5.5 s | 1.0 | 7,541 |
| 8 | 2026-12-10 23:45 | summary | qwen2.5-3b | true | 41/66 | 62% | 5.2 s | 1.0 | 6,833 |
| 9 | 2026-12-10 23:51 | rag-best | qwen2.5-3b | extracted | 47/66 | 71% | 1.7 s | 1.0 | 392 |
| 10 | 2026-12-10 23:58 | combo | qwen2.5-3b | extracted | 49/66 | 74% | 3.3 s | 2.0 | 1,167 |

By kind of question (right / asked):

| # | Option | count | date | value | advice | trend | quote | none | aggregate |
| - | ------ | ----- | ---- | ----- | ------ | ----- | ----- | ---- | --------- |
| 1 | rag | 4/10 | 10/10 | 10/18 | 8/13 | 3/5 | 2/2 | 4/5 | 0/3 |
| 2 | cag | 2/10 | 7/10 | 15/18 | 12/13 | 4/5 | 2/2 | 4/5 | 0/3 |
| 3 | sql | 1/10 | 0/10 | 1/18 | 1/13 | 2/5 | 0/2 | 5/5 | 0/3 |
| 4 | cag | 6/10 | 8/10 | 15/18 | 13/13 | 3/5 | 2/2 | 4/5 | 0/3 |
| 5 | sql | 3/10 | 3/10 | 4/18 | 2/13 | 0/5 | 0/2 | 4/5 | 1/3 |
| 6 | sql | 3/10 | 3/10 | 5/18 | 2/13 | 0/5 | 0/2 | 4/5 | 1/3 |
| 7 | summary | 2/10 | 5/10 | 13/18 | 11/13 | 4/5 | 2/2 | 4/5 | 1/3 |
| 8 | summary | 4/10 | 5/10 | 12/18 | 10/13 | 3/5 | 2/2 | 4/5 | 1/3 |
| 9 | rag-best | 5/10 | 8/10 | 13/18 | 9/13 | 5/5 | 2/2 | 5/5 | 0/3 |
| 10 | combo | 5/10 | 8/10 | 13/18 | 11/13 | 5/5 | 2/2 | 5/5 | 0/3 |

Where the combination sent each question:

- Run 10: cag 8, rag-best 58
