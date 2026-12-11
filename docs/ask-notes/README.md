# Project 2: Ask my notes

Ask questions about your own long injury notes, and get answers that quote the exact passages.

## Files

| File                                              | Job                                                                                               |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `docker-compose.yml`                              | Runs Postgres 17 with pgvector                                                                    |
| `app/core/db.py`                                  | Opens a database connection (shared)                                                              |
| `app/ask_notes/schema.sql`                        | The `notes` and `chunks` tables, their rules and indexes                                          |
| `app/ask_notes/setup_db.py`                       | Creates the tables; safe to run again                                                             |
| `tests/ask_notes/`                                | Its tests (the database tests need Postgres running)                                              |
| `app/ask_notes/chunker.py`                        | Splits a note into overlapping sentence chunks with offsets                                       |
| `app/ask_notes/ingest.py`                         | Saves a note: fields, chunks and vectors in one transaction; same note twice = no change          |
| `app/ask_notes/router.py`                         | Endpoints `POST /notes`, `GET /notes/{id}` and `PUT /notes/{id}/fields` (fix a note's fields)      |
| `app/core/model_call.py`                          | Every Ollama call: 60 s timeout, one retry after 1 s, then a clear 503 (shared)                   |
| `app/ask_notes/retrieve.py`                       | Question in, top-k closest chunks out: pgvector cosine plus field filters, one SQL query          |
| `app/ask_notes/best_search.py`                    | The search answers use since Project 4.1: Project 3's BM25 + vector, then MiniLM keeps the best 5 |
| `app/ask_notes/evaluation/chunking_experiment.py` | Compares whole notes vs chunk sizes on the test questions                                         |
| `eval/ask_notes/questions.json`                   | 16 test questions, each with the note that answers it                                             |
| `app/ask_notes/evaluation/not_found.py`           | Checks unanswerable questions are refused and answerable ones answered; picks the threshold       |
| `eval/ask_notes/unanswerable.json`                | 8 questions the test notes can't answer                                                           |
| `api/src/ask-notes/`                              | TS API: `POST /api/notes`, `GET /api/notes/:id`, `PUT /api/notes/:id/fields`                       |
| `app/ask_notes/input_check.py`                    | Sorts each question first: in scope, out of scope or urgent (word list and skip rules, then the model); see [The input check](#the-input-check) |
| `app/ask_notes/evaluation/input_check.py`         | Measures the sorting on 24 labelled questions (`eval/ask_notes/input_check.json`)                |

## How it works

Like every RAG app, it has two flows: **saving** notes and **asking** questions.

### Saving a note

```mermaid
flowchart LR
    N["Long note"]
    X["Extract fields"]
    C["Chunks"]
    E["Embed chunks"]
    D["Postgres"]

    N --> X
    N --> C
    C --> E
    X --> D
    E --> D
```

- **Extract fields**: the LLM pulls out injury, body part, severity, cause and date (Project 1 code). They go in the `notes` table.
- **Chunks**: the long note is split into small overlapping pieces, so search can find the exact passage.
- **Embed chunks**: each piece becomes a vector. Pieces and vectors go in the `chunks` table.

### Asking a question

```mermaid
flowchart LR
    Q["Question"]
    R["Top chunks"]
    P["Prompt"]
    L["LLM answer"]
    V["Check quotes"]

    Q --> R
    R --> P
    P --> L
    L --> V
```

- **Top chunks**: Project 3's search (BM25 and vector search fused, then the MiniLM reranker) keeps the 5 best chunks, with the same filters as Project 1. Until Project 4.1 this was pgvector alone with a 0.65 cutoff (see below).
- **Prompt**: the numbered chunks and the question go to the LLM, with the rule "answer only from these".
- **Check quotes**: plain code checks that every quote really appears in its chunk. If not, the app refuses.
- If the notes don't contain the answer, the model says so (`found: false`) and the app says "I could not find that in your notes".

## The input check

Every question is sorted before any search runs (`app/ask_notes/input_check.py`): in scope, out of
scope, or urgent. The assistant runs the urgent part too, before its router and the agent.

1. **Urgent words, in plain code** (`URGENT_WORDS`): "chest pain", "can't breathe", "passed out",
   "won't stop bleeding", "overdose", "suicidal", "kill myself", "a stroke", "signs of stroke",
   "seizure", "throat closing" and similar. Whole words only ("backstroke" is not an emergency), and a
   curly apostrophe from a phone counts like a straight one.
2. **A match gets the fixed emergency message**: call your local emergency number (112 in Europe, 911 in
   the US) or go to the nearest emergency room. No model call, no search.
3. **Skip rules** (`is_urgent`): a clear note request ("Add a note: passed out after the 10k") or a clear
   question about your history ("When did I last have a seizure?") is not an emergency, unless it also
   says the problem is still going on ("right now", "still", "since", "started", "getting", "can't",
   "I'm having"). Time words alone never skip it: "chest pain since yesterday" and "an overdose last
   night" stay urgent. When unsure, it is urgent.
4. **No urgent word: the model sorts the rest** into in scope or out of scope. Out of scope gets "I can
   only answer questions about your injury notes", unless a note is close in meaning (see Trade-offs).

The word list can't be complete: a wording that isn't on it is missed. Measured on the labelled
questions in `eval/ask_notes/input_check.json` with `app/ask_notes/evaluation/input_check.py`.

## Chunk size choice

`app/ask_notes/evaluation/chunking_experiment.py` searched 16 test questions (`eval/ask_notes/questions.json`) against the 20 test notes with each setting. Top-1: the right note came first. Top-3: it was in the first 3.

| Setting                  | Pieces | Top-1     | Top-3     |
| ------------------------ | ------ | --------- | --------- |
| Whole note               | 20     | 12/16     | 15/16     |
| **Small 300, overlap 1** | **74** | **13/16** | **16/16** |
| Medium 600, overlap 1    | 40     | 11/16     | 15/16     |
| Medium 600, overlap 0    | 40     | 11/16     | 15/16     |
| Large 1000, overlap 1    | 20     | 12/16     | 15/16     |

Chose **300 characters with 1 sentence of overlap**: best on both scores, and the only setting with every right note in the top 3. The gap is 1–2 questions, so it's a lean, not proof; to be rerun with real notes. Large 1000 equals the whole note because the test notes are shorter than 1,000 characters.

```bash
uv run --env-file .env python -m app.ask_notes.evaluation.chunking_experiment
```

## Results

`app/ask_notes/evaluation/answers.py` asks 20 test questions (`eval/ask_notes/answers.json`), each with its expected note and passage. Correct = answered, citing the right note, with a checked quote covering the expected passage.

| Correct with verified quotes | Wrong | Refused |
| ---------------------------- | ----- | ------- |
| **14/20**                    | 3/20  | 3/20    |

Refusals are safe failures (the quote check failed twice, or nothing close enough was found). The 3 wrong answers are small-model mistakes (it quoted the wrong sentence of the right note, or the wrong note): the next step is a reranker or a bigger model (Project 3).

```bash
uv run --env-file .env python -m app.ask_notes.evaluation.answers
```

## Trade-offs

| Choice                                              | Instead of                           | Why                                                                                                                                                             |
| --------------------------------------------------- | ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Postgres + pgvector                                 | A vector database (Pinecone, Qdrant) | One system, filters and vectors in one query; less tuned for huge scale                                                                                         |
| HNSW index                                          | Exact search                         | Much faster at scale; can miss a few true matches. Filtered search ranks exactly, which is fine for one person's notes                                          |
| psycopg + plain SQL                                 | An ORM (SQLAlchemy)                  | You see and learn the real SQL; more code by hand                                                                                                               |
| Sentence chunks, 300 characters, 1 sentence overlap | Whole notes, or bigger chunks        | Won the chunking experiment (13/16 top-1, 16/16 top-3); more embeddings to store                                                                                |
| Quote check in plain code, retry once, then refuse  | Trust the model's answer             | An invented quote is always caught; it can't prove the answer agrees with its quotes (LLM judge in Project 3)                                                   |
| Timeout + one retry on model calls                  | No timeout, or many retries          | A stuck model can't hang a request; a real outage fails fast with a clear 503                                                                                   |
| Local Docker Postgres                               | A managed cloud database             | Free and easy now; backups are on you                                                                                                                           |
| Threshold 0.65 plus "found: false" in the prompt    | Threshold only                       | Scores overlap (answerable 0.69–0.83, unanswerable 0.51–0.70), so the threshold blocks most cheaply and the model catches the rest; 8/8 refused, 15/16 answered |
| Stream the answer, check quotes at the end          | Wait for the checked answer          | Text appears at once; it's labelled "not checked" and is replaced or cleared if its quotes fail. Removed with the Ask tab in 4.1. The assistant streams its own answers too, but its answer check is not a quote check: it checks numbers, links and save claims ([assistant](../assistant/README.md#how-it-works)). Only the quotes askNotes returns are checked against the notes, so a quote the model writes itself in its final answer is not |
| Urgent word list first, then the model              | Model only                           | Emergencies are caught instantly and can't be argued away; costs one extra model call per question. Skip rules for notes and history questions cut false alarms, but can let a real emergency through |
| Notes overrule the model's "out of scope"           | Trust the input check                | The small model blocked 9 real questions (6/20 → 14/20 after the fix); out-of-scope questions now cost one search                                               |

**Since Project 4.1:** answers come from Project 3's search (weighted 0.7 + MiniLM, [best_search.py](../../app/ask_notes/best_search.py)) with no 0.65 cutoff: MiniLM's scores aren't cosine, and on 80 synthetic notes it got 47 of 66 answers right against 41 with the cutoff ([benchmark](../redesign/benchmark.md)). "Not in the notes" now comes from the model's `found: false` and the quote check. The 0.65 cosine check stays for overruling "out of scope", and for the agent's searchNotes list.

**Ask tab removed in Project 4.1:** questions go through the assistant, whose askNotes tool runs the same `ask()`: input check, search, answer, quote check. The Ask page, `/retrieve`, `/ask`, `/ask/stream` and the streaming code are gone; they stay in the [p2-ask-notes tag](https://github.com/sabrahermassi/injury-journal-ai-agent/tree/p2-ask-notes).

## Run locally

Set up the whole app first (root README): it starts Postgres and creates the tables. Look inside the database:

```bash
docker compose exec db psql -U injury -d injury_ai -c "\dt" -c "\d chunks"
```

## Commands

| Command                                                   | What it does                               |
| --------------------------------------------------------- | ------------------------------------------ |
| `uv run --env-file .env python -m app.ask_notes.setup_db` | Creates the tables (safe to repeat)        |
| `uv run --env-file .env pytest -q tests/ask_notes`        | This project's tests, on the real database |

## Docs

- [Postgres and pgvector](postgres-pgvector.md): the tables, keys, indexes, how HNSW search works, and the trade-offs.
- [Streaming with a check at the end](streaming.md): why answers streamed before their quotes were checked (removed in Project 4.1).

## Status

- [x] Milestone 1: Postgres + pgvector
- [x] Milestone 2: Test notes
- [x] Milestone 3: Chunker with tests
- [x] Milestone 4: Ingest endpoint
- [x] Milestone 5: Resilient model calls
- [x] Milestone 6: Retrieval function
- [x] Milestone 7: Chunking experiment
- [x] Milestone 8: Grounded answer
- [x] Milestone 9: Not-found behavior
- [x] Milestone 10: Chat UI
- [x] Milestone 11: Input check
- [x] Milestone 12: 20 test questions
