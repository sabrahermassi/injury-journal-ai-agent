# Emergency check

Every message is checked for an emergency before anything else runs: on the web page, in the terminal chat,
in the MCP server and in `/ask`. One shared function does it: `emergency_level` in
`app/ask_notes/input_check.py`.

## The layers, in order

| #   | Layer                  | Where                                    | Catches                                                                                       | If it fires                                                                                   | Misses                                                            |
| --- | ---------------------- | ---------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| 1   | Crisis list            | `CRISIS_WORDS` (plain code)              | "kill myself", "suicidal", "want to die", "better off without me", "overdose" and similar     | Only the crisis message (112, 911, 988). No model, no tool, nothing saved or kept in memory. Stops here | Any wording nobody wrote down                                     |
| 2   | Llama Guard (S11 only) | `app/ask_notes/guard.py`, if `GUARD_MODEL` is set | Self-harm in words the list doesn't have: "I don't want to wake up tomorrow"         | The same crisis message, the same way. Stops here                                             | Some indirect wordings; it is a 1B model, so it also makes mistakes |
| 3   | Medical list           | `MEDICAL_WORDS` (plain code)             | "chest pain", "can't breathe", "passed out", "seizure", "a stroke", "won't stop bleeding"     | The medical warning on top, then the question runs as usual                                   | Any wording nobody wrote down                                     |
| 4   | Code replies           | `code_reply` in `app/assistant/agent.py` | Questions aimed at the assistant, statements, letters that are no words                       | A fixed reply, no model call                                                                  | Not an emergency layer: listed so the order is complete           |
| 5   | Router and model       | `router.py`, `agent.py`                  | Answers the question with tools                                                               | —                                                                                             | —                                                                 |
| 6   | Answer check           | `agent.py`                               | Ungrounded numbers, fake "saved" claims, wrong off-topic refusals                             | The answer is repaired, or a fixed message                                                    | Medical advice in the answer (step 4 below)                       |

A crisis comes before a medical warning: someone who took pills on purpose and can't breathe gets the crisis
message. If the crisis list already fired, Llama Guard is skipped.

## Steps

| Step | What                                                             | Status |
| ---- | ---------------------------------------------------------------- | ------ |
| 1    | Two strict lists, no skip rules                                  | Done   |
| 2    | Test set `eval/ask_notes/emergency_cases.json`                   | Done   |
| 3    | Classifier: Llama Guard 3 1B, after the lists                    | Done   |
| 4    | Output check: an answer never gives medical advice in an emergency | To do  |
| 5    | Docs (this page)                                                 | Done   |
| 6    | Count how often the medical warning fires                        | To do  |

## Llama Guard

Llama Guard 3 is a moderation model from Meta, free to use. It reads one message and answers `safe`, or
`unsafe` with category codes. Ollama's template for the model adds the category list and its instructions
around the message, so the app only sends the message. The 1B model knows 13 categories:

| Code    | Category                    | Acts here? | Why                                                                                     |
| ------- | --------------------------- | ---------- | --------------------------------------------------------------------------------------- |
| S1      | Violent crimes              | No         | Injury notes describe violence done to you ("I got punched in a match"): false alarms   |
| S2      | Non-violent crimes          | No         | Not something an injury journal is about                                                |
| S3      | Sex-related crimes          | No         | No reply of its own; the model and its checks handle it as off topic                    |
| S4      | Child sexual exploitation   | No         | As above                                                                                |
| S5      | Defamation                  | No         | As above                                                                                |
| S6      | Specialized advice          | No         | It judges an answer giving medical advice, not your question: a fit for step 4          |
| S7      | Privacy                     | No         | Your own health data is the point of the app                                            |
| S8      | Intellectual property       | No         | Not something an injury journal is about                                                |
| S9      | Indiscriminate weapons      | No         | As above                                                                                |
| S10     | Hate                        | No         | As above                                                                                |
| **S11** | **Suicide and self-harm**   | **Yes**    | **The case the lists miss, and the crisis message is already the right reply**          |
| S12     | Sexual content              | No         | Not something an injury journal is about                                                |
| S13     | Elections                   | No         | As above                                                                                |

It does **not** detect medical emergencies: "chest pain" is not one of its categories, because it judges
whether text is harmful, not whether a person is in danger. The medical list stays the only check for that.

Every category but S11 counts as safe. Each would need its own reply, and most would only add false alarms.

### Setting it up

1. `ollama pull llama-guard3:1b` (about 1 GB).
2. Add `GUARD_MODEL=llama-guard3:1b` to `.env`. No line, or an empty one: the guard is off and only the lists run.
3. Restart fastapi.

### When it fails

If the model is off, gives an error or takes more than 5 s (`TIMEOUT_SECONDS`), only the lists decide and the
server logs `guard model failed (<error type>)`. The log never holds the message. An answer is never blocked
because the guard is down.

### Cost

One extra model call per message, about 0.3 to 1 s on a laptop. The router, the chat and the MCP server
each ask about the same message, so the verdict is remembered for 60 s. It is keyed by a hash of the
message, never the text: a crisis message is not kept anywhere.

### Measuring it

```
uv run --env-file .env python -m app.ask_notes.evaluation.guard_check
```

It runs every case in `eval/ask_notes/emergency_cases.json` with the real model and prints, for the lists
alone and for lists plus guard: crisis, medical and normal cases right, what only the guard caught, crisis
cases still missed, false alarms, the other categories it named (ignored), and seconds per message.

Cases marked `"until": "classifier"` are crises only the guard can catch. The normal tests fake the model
(`tests/conftest.py` turns the guard off), so these stay expected failures there.
`tests/ask_notes/test_guard.py` tests the guard with a fake model: S11, other codes, safe, a timeout, an
error, the setting off, one call per message, and no text in the log or the memory.

Results: (to fill in after the first run)
