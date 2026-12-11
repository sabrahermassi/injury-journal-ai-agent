# Streaming with a check at the end

> **Removed in Project 4.1.** The Ask tab and `/ask/stream` are gone: questions go through the assistant. The code is in the [p2-ask-notes tag](https://github.com/sabrahermassi/injury-journal-ai-agent/tree/p2-ask-notes).

|                  |                                                                                  |
| ---------------- | -------------------------------------------------------------------------------- |
| **Code**         | `app/ask_notes/stream.py`, endpoint `POST /ask/stream`                           |
| **What it does** | Shows the answer as the model writes it, then checks every quote at the end     |
| **Status**       | A deliberate design, not a shortcut                                              |

## The design

```mermaid
flowchart LR
    I["Input check"]
    R["Retrieve"]
    W["Stream text"]
    C["Check quotes"]
    D["Done"]
    X["Reset, retry"]

    I --> R
    R --> W
    W --> C
    C --> D
    C --> X
    X --> W
```

- **Input check** runs before streaming starts: urgent and out-of-scope questions never reach the model.
- **Stream text**: the answer appears as it is written, labelled **not checked yet**.
- **Check quotes**: when the full reply is in, plain code checks every quote word for word.
- **Reset, retry**: if a quote fails, the page gets `reset` (the shown text is cleared) and the model tries once more. If it fails again, the answer is a refusal.
- **Done**: the final, checked answer with its citations replaces what was shown.

## Why

| Choice                               | Instead of                       | Why                                                                                   |
| ------------------------------------ | -------------------------------- | ------------------------------------------------------------------------------------- |
| Stream first, check at the end       | Wait for the checked answer      | Text appears at once instead of after several seconds                                 |
| Label the text "not checked yet"     | Show it as final                 | The user knows it can still be replaced                                               |
| Check the full reply, not each piece | Check while streaming            | A quote can only be checked once it is complete                                       |
| Reset, retry once, then refuse       | Show a failed answer             | An invented quote is never left on screen as if it were true                          |

Each streamed question writes one query log row when the stream ends ([query log](../rag-evals/query-log.md)).
