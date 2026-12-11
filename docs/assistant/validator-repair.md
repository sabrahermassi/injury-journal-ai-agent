# Validator and repair loop (Project 4, step 11)

## The problem

Steps 7 to 10 check what goes into a tool. Nothing checked the final answer: whatever the 3B model
wrote last went straight to the user. A small model there can:

- invent a number no tool returned ("your knee was 7/10", "you have 3 notes"),
- say "I've saved your note" when nothing is saved (saving needs Confirm),
- print a raw tool call (`{"name": "searchNotes", ...}`) instead of an answer.

## The split

The model writes the answer. Plain code checks it (`check_answer` in `app/assistant/agent.py`):

| Check | Fails when |
|---|---|
| Numbers | A number in the answer is not in the user's messages, the memory, or a tool result of this run (before a clarifying question too). "8", "8.0" and "08" are the same number, so are "1,000" and "1000", and "1e-07" and "0.0000001". "-8" and "8" are not. "1." starting a list line is ignored. |
| No save claims | "I saved / I've added / has been logged / Saved your note" and similar, with a straight or curly apostrophe. |
| Not a raw tool call | The answer starts with `{"name": ...` (also inside a json code block) or holds `<tool_call>`. |
| No passed-on links | A link, image or email address the user didn't type in this run (step 12, [prompt injection](prompt-injection.md)). |
| No SQL that changes data | The answer shows an `INSERT`, `UPDATE`, `DELETE` or similar: nothing ran, and saves go through addNote or rememberFact. |
| A tool was used | No tool at all ran this turn, and the question looks like one about your notes: it starts like a question or request ("how", "what", "show"...), names notes, pain, an injury or a body part, and says "my" or "I" or counts or ranks; it isn't a save or an edit. The model is told to call searchNotes, askNotes or askDatabase, because memory may be out of date; a counting or ranking question is told to use askDatabase (`NO_TOOL`, `NO_TOOL_SQL`). Any tool counts, so a calculator call is enough to pass, and a question the patterns miss is not checked. |
| No made-up SQL | The answer shows SQL (`SELECT` followed by `FROM`), rows or not, but askDatabase didn't run this turn (`MADE_UP_SQL`). |

## The loop

1. The model gives a final answer. The validator runs.
2. Passed: the user gets the answer.
3. Failed: the model gets the exact problems as a message ("These numbers are not in the user's
   messages or any tool result: 7, 10. Remove them, or use a number from the tool results.") and writes the answer
   again, using only numbers from the tool results and messages it already has. The validator runs
   again. The message does not invite new tool calls: an earlier wording ("get it with a tool") sent
   the model into 18 failed askDatabase calls in the baseline (multi-5).
4. At most `MAX_REPAIRS = 2` repairs. Still failing: `stop_reason = "failed_check"` and the fixed
   answer "I couldn't give an answer that passed my checks, so I won't guess." The unchecked text is
   never shown.

Our own repair message quotes the bad numbers, so it is not counted as grounding. Otherwise the second
round would pass by reading its own error. Repair rounds have their own limit and don't use up
MAX_STEPS (calc-4 needed all 6 steps for its tools, then hit the limit on its repair). A run makes at
most MAX_STEPS + MAX_REPAIRS model calls, and the time budget still bounds it.

## Where it shows

- Web (localhost:5173, Assistant page): each check is a trace row, "check 1 passed" or "check 1 failed"
  with its problems. A run that never passes ends with "stopped: the answer failed the checks".
- CLI: the bracket line shows `failed_check` as the stop reason.
- Tool-choice baseline: a `failed_check` run still counts its tools (the tools were chosen; the
  answer text is what failed).

## Limits

- Only digits are checked: "three notes" is not.
- A number that appears anywhere in the grounding passes, even if the model attached it to the wrong
  thing ("6/10" from one note said about another).
- Counting is still the model's weak spot. A made-up count fails the check and, after the repairs,
  ends in the fixed answer: ask "how many ..." questions so the model picks askDatabase from the start.
