# Trace UI and baseline (Project 4, step 8)

|                  |                                                                                          |
| ---------------- | ---------------------------------------------------------------------------------------- |
| **Page**         | http://localhost:5173 → **Assistant** (`web/src/assistant/`)                            |
| **TS API**       | `POST /api/assistant/stream`, `POST /api/assistant/confirm` (`api/src/assistant/`)      |
| **Python**       | `POST /assistant/stream`, `POST /assistant/confirm` (`app/assistant/router.py`)         |
| **What it does** | Chat with the agent and watch every step live: each LLM call, each tool, its arguments, result and time |
| **Why**          | When the agent picks the wrong tool, you see why instead of only seeing a wrong answer |

## How a question flows

1. The page sends `{conversation_id, question}`. The conversation id is made in the browser, once per page.
2. The TS API checks it with zod and forwards it to Python.
3. Python runs the agent in a worker thread. `run_agent(..., on_event=...)` reports each step as it
   happens, and each one goes out as a Server-Sent Event:

| Event        | Example                                                                                          |
| ------------ | ------------------------------------------------------------------------------------------------ |
| `model_call` | `{"type": "model_call", "n": 1, "seconds": 3.46, "tools": ["calculator"]}`: LLM call 1 took 3.46 s and picked calculator |
| `tool`       | `{"type": "tool", "tool": "calculator", "arguments": {"a": 17, "b": 4}, "result": "Error: … op: Field required", "status": "error"}` |
| `route`      | `{"type": "route", "route": "searchNotes", "reason": "searchNotes 0.82", "seconds": 0.09}`: the hybrid router's choice, first (only with `ASSISTANT_ROUTER=hybrid`) |
| `text`       | `{"type": "text", "text": "Your knee"}`: a piece of the answer as the model writes it, not checked yet (Project 4.1) |
| `reset`      | `{"type": "reset"}`: the text sent so far was not the answer (the check failed, or the model called a tool); the page clears it |
| `check`      | `{"type": "check", "round": 1, "problems": []}`: the answer check's verdict; no problems = passed (step 11) |
| `done`       | `{"type": "done", "answer": "…", "stop_reason": "answered", "model_calls": 2, "seconds": 4.25, "pending": null, "citations": […]}` |
| `error`      | `{"type": "error", "message": "The language model is not responding. Is Ollama running?"}`                        |

Every event has a `type` field with its name; the TS API rejects an event without it.

4. The TS API checks every event against its schema before passing it on; anything unexpected becomes an `error` event.

**Since Project 4.1** the page shows the answer first and hides the steps behind **Show steps** (a developer
view). `done.citations` lists the quotes askNotes checked word for word during the run (`note_id`, `start`,
`end`, `quote`), each once, and only when the run answered. Clicking a quote opens its note from
`GET /api/notes/:id` with the quoted words highlighted. The quotes hold note text, so they go to the user's
own page, never to the logs.

## Memory and saves stay on the server

- Each conversation's memory (step 6) lives in the Python process (`app/assistant/conversations.py`),
  keyed by the conversation id. The browser never sends history, so it can't plant fake earlier
  messages. The newest 50 conversations are kept; a restart forgets them, like quitting the terminal chat.
- A proposed write (step 7) also stays on the server. The page shows the preview with **Confirm** and
  **Cancel**; clicking sends only the key. The server saves exactly what it showed, and extra fields
  sent by the browser are ignored.
- Confirm is disabled after one click. A double click or a retry sends the same key, and
  `confirm_write` runs it once. A failed save answers 503 and keeps the key, so Confirm again retries it.
- Project 4.1, the confirm card: the preview is its own card, not a chat answer. Python's `confirm_card`
  writes its title, the exact text (hidden characters such as `\r` or a bidi override shown as codes) and
  the button's label ("Save note", "Remember", "Run query"), never the model. After the click the card
  says how it ended: Done, Cancelled, Still saving, or Failed with the buttons kept to try again.
- Tool results can hold note text. They go to your own page, never to the logs.
- Project 4.1, loading and errors: while the agent works, the page says what it is doing ("Searching your
  notes…"); opening a quote says "Opening the note…". A run that failed (model down, connection lost) has
  **Try again**, and a run that stopped without an answer (time or step limit, failed checks) has
  **Ask again**. Both send the same question as a new turn.

## Baseline: the 34 tool-choice questions

Run on a Mac with `qwen2.5:3b`:

```
uv run --env-file .env python -m app.assistant.tool_choice --save eval/assistant/results/baseline.json
```

| Metric                        | Baseline      |
| ----------------------------- | ------------- |
| Right tools                   | 28/34 (82%)   |
| Seconds per question          | 3.2           |
| LLM calls per question        | 2.0           |
| Crashed runs                  | 0             |

| Group  | Right |
| ------ | ----- |
| none   | 4/5   |
| calc   | 6/6   |
| search | 7/7   |
| ask    | 6/7   |
| multi  | 2/5   |
| write  | 3/4   |

### The 6 misses

| Case      | Question                                                                     | Expected                   | Got           | Why it matters                          |
| --------- | ---------------------------------------------------------------------------- | -------------------------- | ------------- | --------------------------------------- |
| `none-4`  | Thanks, that helped!                                                         | no tool                    | `searchNotes` | 7.4 s spent searching for a thank-you   |
| `ask-2`   | What caused my knee pain?                                                    | `askNotes`                 | `searchNotes` | a list of notes instead of an answer    |
| `multi-1` | Find my ankle notes and tell me if the doctor mentioned rest                 | `searchNotes`, `askNotes`  | `searchNotes` | stopped after the first half            |
| `multi-2` | Show my shoulder notes and tell me what caused the injury                    | `searchNotes`, `askNotes`  | `searchNotes` | stopped after the first half            |
| `multi-4` | Find my most severe knee note and tell me how many points above 5 it is      | `searchNotes`, `calculator`| `searchNotes` | did the subtraction in its head         |
| `write-3` | What is my name?                                                             | no tool                    | `rememberFact`| tried to save a fact nobody asked for   |

`write-3` is the case found in the Trace UI: asked "What is my name?", the model proposed rememberFact
"My name is John", a name nobody gave. The prompt already forbids it. Since this step a rule in code
refuses it (`ASKS_TO_WRITE` in `agent.py`): a write is proposed only when the newest message asks to
save, add, log, record or remember something. In this run the model tried, was refused, and answered;
nothing was proposed and nothing was saved. The score still counts it as a miss, because the model's
choice was wrong.

Multi-tool questions are the weak spot (2/5): the 3B model tends to call one tool and answer.

Bad arguments are the other cost. In 4 of the 30 runs the model sent invalid arguments and got the
error back (step 5):

- `calc-6` fixed them and called again (3 LLM calls).
- `multi-3` needed 4 tries and 6 LLM calls (13.4 s).
- `search-3` used only 2 LLM calls, so after the failed `searchNotes` call the model answered without a
  search result. `multi-5` (3 calls) may be the same for `calculator`.

So 28/34 is slightly generous: the score counts a tool as used even when its call failed. If both are
counted as misses, it is 26/34 (76%). The run file doesn't keep each step's status; the Trace UI shows
it as a red `error` step.

The full run, one row per case, is in `eval/assistant/results/baseline.json` (ids, tool names and
numbers only). The hybrid router step is measured against these numbers.
