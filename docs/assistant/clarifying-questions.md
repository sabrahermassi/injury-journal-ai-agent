# Clarifying questions (Project 4, step 10)

## The problem

Some requests miss a detail no tool can find. "How bad was it?" with no injury named, or "Save a note"
with nothing to save. Before this step the 3B model guessed: it picked an injury, or invented note text.

## What the agent does now

A new tool, `askUser`, takes one short question. It never runs code. When the model calls it:

1. The run stops with `stop_reason = "needs_clarification"`. The answer shown is the question.
2. The run is kept as a `PausedRun`: its messages so far, every user message of the run, and how many
   questions it has asked.
3. The user's next message is the answer. `run_agent(reply, resume=paused)` goes on with the same
   messages, with the reply as the askUser tool result. Nothing the run did before is lost or redone.

Rules, in code, not only in the prompt:

- At most 2 questions per run (`MAX_CLARIFICATIONS`). A third askUser call gets a tool error:
  "Do not ask again: answer with what you have."
- Bad askUser arguments (empty question, over 300 characters) go back to the model as a tool error.
- The write check (`ASKS_TO_WRITE`) reads every user message of the run. "Save a note" → "What should it
  say?" → "knee sore" can still propose addNote, and the Confirm step is unchanged.
- The prompt says: ask only when no tool can find the answer. Questions about the notes still go to the
  search tools first.

## Where it lives

- CLI (`python -m app.assistant.chat`): the agent's question is printed; the next line you type answers it.
- Web (localhost:5173, Assistant page): the question is the answer bubble, with status
  "waiting for your answer: type it below". The server keeps the paused run per conversation
  (`Conversation.paused`). Only the very next message resumes it.
- Memory gets both turns: the question you asked and the agent's question, then your reply and the
  final answer.

## Measured

Three new tool-choice cases (41 total), group `clarify`: "How bad was it?", "Save a note",
"Is it getting better?". A clarifying question counts as using askUser.
Run `uv run --env-file .env python -m app.assistant.tool_choice --save eval/assistant/results/baseline.json`.
