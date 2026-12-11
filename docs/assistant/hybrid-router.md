# Hybrid router (Project 4, step 14)

The agent spends at least 2 LLM calls on every question: one to pick a tool, one to write the answer.
Many questions don't need that. "Show my knee notes" is always `searchNotes`. "What did the physio say?"
is always `askNotes`. The hybrid router answers those directly, with no LLM call to choose, and sends
everything else to the agent, unchanged.

Code: `app/assistant/hybrid.py`. Tests: `tests/assistant/test_hybrid.py`.

## How it decides

```mermaid
flowchart TB
    Q["Question"] --> R["Code rules"]
    R -->|"a rule matches"| A["Agent"]
    R -->|"none match"| E["Embeddings"]
    E -->|"not sure"| A
    E -->|"sure"| T["Run the tool"]
    T -->|"tool failed"| A
```

Before the router, the urgent check runs ([assistant README](README.md#how-it-works)): a possible
emergency gets the fixed emergency message and never reaches the router. "A rule matches" means a write,
arithmetic, counting, several requests or a follow-up; "Run the tool" means searchNotes or askNotes,
run directly; the agent runs as before.

1. **Code rules, first.** A write ("save", "remember", "log"...), arithmetic, counting ("how many",
   "average", "most", "first"...), several requests in one message, or a follow-up ("is it...",
   "what about...") goes to the agent. Only the agent can propose a write (with Confirm), call the
   calculator, write SQL, combine tools or use the conversation.
2. **Embeddings.** Body parts are replaced by "body part" first, in the question and in the examples.
   An embedding mostly captures the topic, so "Show my knee notes" and "How many knee notes do I have?"
   look alike, and "Show my wrist notes" (a searchNotes example) and "What did the doctor say about my
   wrist?" (an askNotes example) look alike. "Show my body part notes" compares only what is asked.
   Then the question is compared with cosine to the example questions of each route (`EXAMPLES`),
   with the same embedding model as search. A direct route needs:
   - the best match to be a `searchNotes` or `askNotes` example,
   - a score of at least `MIN_SCORE`,
   - to beat the best example of any other route by `MIN_MARGIN`.
3. **Otherwise, the agent.** When unsure, the router does nothing: the agent handles it as before.

`askDatabase` is never a direct route: it needs SQL, and only a model can write it. The counting rule
sends most database questions to the agent; its examples catch the rest ("Which injury did I log...").

For `searchNotes`, code sets the arguments: the question as the query, a saved body part named in the
question ("knee" from "right knee") and "severity 7 or more" as `min_severity`.

## Why it's safe

- **A wrong guess costs little.** The rules and the margin send anything unclear to the agent.
- **No write is ever routed.** Writes go to the agent, which proposes them for Confirm (step 7).
- **Nothing to inject or make up.** On a direct route no model reads the tool result: it is the answer.
  Note text can't steer the router (step 12), and the answer can't hold numbers that aren't in the notes
  (step 11). `askNotes` still checks its own quotes.
- **Failures fall back.** If the embedding model or the tool fails, the agent answers.
- **No test-set leak.** No example is a test question; a test fails if one is added.

## Set the thresholds

The values in the code (`MIN_SCORE = 0.65`, `MIN_MARGIN = 0.03`) come from this calibration with
nomic-embed-text. Calibrate again if you change the embedding model, on the examples only (leave-one-out: each example is routed with itself removed):

```
uv run --env-file .env python -m app.assistant.hybrid --calibrate
```

It prints, per setting, how many examples are routed right and how many wrong, suggests the setting
with the most right and **0 wrong**, and lists the wrong ones at the loosest setting. Set both values in
`app/assistant/hybrid.py`. A wrong direct route skips the agent, so it costs more than a missed one.

The first run, before body parts were hidden, had no setting with 0 wrong: examples about the same body
part from different routes were each other's nearest match.

## Compare with the agent alone

The same 41 tool-choice cases, against the step 8 baseline (`eval/assistant/results/baseline.json`):

```
uv run --env-file .env python -m app.assistant.tool_choice --hybrid \
    --save eval/assistant/results/hybrid.json --compare eval/assistant/results/baseline.json
```

It prints right tools %, average seconds, average LLM calls and the number of direct routes for both
runs, then every case whose result changed. LLM calls count the agent's calls only, in both runs:
`askNotes` makes its own model call to write the answer either way.

## Results

The 41 tool-choice cases, agent alone and hybrid, 3 runs each, back to back on the same Mac
(qwen2.5:3b, nomic-embed-text, `MIN_SCORE = 0.65`, `MIN_MARGIN = 0.03`):

| 3 runs each       | Agent alone      | Hybrid           | Change         |
| ----------------- | ---------------- | ---------------- | -------------- |
| Right tools       | 32/41 every run  | 32/41 every run  | same           |
| Average seconds   | 2.50 (2.49–2.50) | 1.76 (1.74–1.78) | 30% faster     |
| Average LLM calls | 1.83             | 1.20             | 34% fewer      |
| Direct routes     | –                | 12 of 41         | all 12 right   |

- No case changed between runs, in either mode, and no case went from right to wrong with the router.
- A direct searchNotes takes about 0.1 s instead of about 2 s. A direct askNotes still takes 1–4 s:
  askNotes makes its own model call to write the answer with quotes.
- The 9 misses are the agent's, the same in both modes (several tools, clarifying questions, two
  write cases): the router sends those questions to the agent.
- Calibration: before body parts were hidden, no setting had 0 wrong direct routes (6 wrong at best).
  After, every setting had 0 wrong; 0.65 / 0.03 routes 12 of the 16 direct examples, with a margin so
  near-ties go to the agent.

## In the Trace UI

Set `ASSISTANT_ROUTER=hybrid` in `.env` and restart the Python service. Each question then shows a
**router** step first: "ran searchNotes directly, no LLM call (searchNotes 0.86)" or "sent to the agent
(write)". The default (`agent`, or unset) is the agent alone. An answer to a clarifying question always
goes back to the paused run, never through the router.
