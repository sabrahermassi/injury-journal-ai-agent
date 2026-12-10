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
- The write check (`ASKS_TO_WRITE`) reads every user message of the run, but only when the reply really
  answers the question. "Save a note" → "What should it say?" → "knee sore" can still propose addNote,
  and the Confirm step is unchanged.
- A reply is not an answer when it ends with "?" or starts with "never mind", "cancel", "forget it",
  "stop", "skip" or "no thanks". Then the old question is dropped and the reply starts a fresh run.
  This is the way out of a question you don't want to answer.
- An unanswered question expires after 10 minutes (`PAUSE_SECONDS`).
- If the resumed run fails (Ollama down), the question is kept, so retrying your answer still works. The
  terminal chat keeps running too. On the web, only the newest message of a conversation may keep or
  bring back a question, so two overlapping requests can't revive a question you already dropped.
- A note or fact must use at least one real word you typed in this run, or a word a tool returned
  ("Add 6 and 2, then save it" → "8 push-ups"), also from before a question. Words in any script count
  ("膝が痛い"). Words like save, note, add, my don't count. Seen on the
  page: "Save a note." made the 3B model propose "I hurt my ankle while playing basketball." Now that is
  refused, and the code itself asks "What should the note say?" (or "What should I remember?").
  The model was told to call askUser but wrote "I will ask the user what note to save next." instead,
  so code asks: no extra model call. Your reply goes on with the same run as a normal user message.
- askUser must be the only tool call in its reply. Mixed with other calls, it gets a tool error and the
  other calls run, so every call has a result.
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
"Is it getting better?". The model calling askUser counts as using askUser. A question our code asked
after refusing a made-up note does not: that run counts the refused addNote.
Run `uv run --env-file .env python -m app.assistant.tool_choice --save eval/assistant/results/baseline.json`.
