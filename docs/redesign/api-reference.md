# API reference

Every endpoint of the app, on both hops, with its request, its answer and its errors. Written by hand
from the route code (`api/src/*/routes.ts`, `api/src/*/schemas.ts`, `app/*/router.py`, `app/api.py`) and
the [system design](system-design.md). Endpoints marked **planned** are designed here and not built yet.

## Overview

```mermaid
flowchart LR
    W[Web page] --> T[TS API]
    T --> P[AI service]
    P --> D[(Postgres)]
    P --> O[Ollama]
```

- **Web page** (React, `:5173`): calls only the TS API. In development, Vite passes `/api` to `:3000`.
- **TS API** (Express + Zod, `:3000`): the only entry the page uses. It checks every request, and every answer from Python, against a Zod schema.
- **AI service** (FastAPI, `:8000`): does the work. It checks every request again with Pydantic.
- **All bodies are JSON**, except the agent stream, which is Server-Sent Events.
- **No login.** Every endpoint works on the user `demo`. Login comes in Project 4.2.
- **Same limits on both hops.** Text limits are written twice, in Zod and in Pydantic, and `api/tests/python-contract.test.ts` checks they match. The TS API rejects first, so Python's errors rarely reach the page.

## The TS API (what the page calls)

| Method and path | What it does | Calls in Python |
| --- | --- | --- |
| `POST /api/agent/stream` | Ask the agent a question; the steps stream back | `POST /agent/stream` |
| `POST /api/agent/confirm` | Confirm or cancel a write the agent proposed | `POST /agent/confirm` |
| `POST /api/notes` | Save a new note | `POST /notes` |
| `GET /api/notes/:id` | One full note, to show a citation | `GET /notes/{note_id}` |
| `PUT /api/notes/:id/fields` | Correct a note's extracted fields | `PUT /notes/{note_id}/fields` |
| `POST /api/journal` | The notes, filtered, or matching a text | `POST /journal` |
| `GET /api/journal/body-parts` | The body parts in the notes, for the dropdown | `GET /journal/body-parts` |
| `GET /api/journal/timeline` | Pain over time per body part | `GET /journal/timeline` |

### `POST /api/agent/stream`

**Request**

| Field | Type | Rules |
| --- | --- | --- |
| `conversation_id` | string | A UUID. The page makes one per conversation. |
| `question` | string | 1 to 2,000 characters after trimming, no NUL character. |

**Success:** `200`, `Content-Type: text/event-stream`. One `data: {json}` line per event, in this order:

| Event `type` | When | Fields |
| --- | --- | --- |
| `emergency` | First, if the question has a medical emergency word | `level` (`crisis` or `medical`), `message` |
| `route` | The router's choice, before anything runs | `route` (`searchNotes`, `askNotes`, `agent`, `code`), `reason`, `seconds` |
| `model_call` | Each call to the model | `n`, `seconds`, `tools`, optional `empty` |
| `tool` | Each tool run | `tool`, `arguments`, `result` (cut at a set length), `status` (`ran`, `repeated`, `timed_out`, `error`), `seconds` |
| `text` | The answer as it is written, not checked yet | `text` (append to what came before) |
| `reset` | The text sent so far was not the answer | none: clear it |
| `check` | The answer check's verdict | `round`, `problems` (empty = passed) |
| `done` | Last event of a run | see below |
| `error` | Last event when the run failed | `message` |

The `done` event:

- `answer`: the checked answer. It replaces any `text` shown before.
- `stop_reason`: `answered`, `max_steps`, `time_budget`, `empty_reply`, `needs_confirmation`, `needs_clarification` or `failed_check`.
- `model_calls`, `seconds`.
- `pending`: null, or the write waiting for the user: `key` (UUID), `tool`, `arguments`, and `card` (`title`, `text`, `action`, written by code from the checked arguments).
- `citations`: each `note_id`, `chunk_id`, `start`, `end` and `quote`. Empty unless the answer was `answered`.
- `emergency`: null, or the `level` and `message` shown above the answer.

**Errors**

| Status | Body | When |
| --- | --- | --- |
| `400` | `{"error": "Invalid question.", "issues": [...]}` | The request fails the schema. |
| `200`, then an `error` event | `"The AI service sent something unexpected."` | Python sent an event the schema does not know. The stream stops. |
| `200`, then an `error` event | `"Connection to the AI service was lost."` | Python can't be reached or the connection broke. |
| `200`, then an `error` event | Python's message | Ollama is down or too slow, or the run failed (`"The agent failed. Try again."`). |

- Once the stream has started, the status is already `200`, so errors arrive as an `error` event, never as a status code.
- If the page closes, the TS API stops reading. The Python run still finishes in the background, bounded by the agent's own limits.

### `POST /api/agent/confirm`

**Request**

| Field | Type | Rules |
| --- | --- | --- |
| `conversation_id` | string | A UUID. |
| `key` | string | A UUID: the `pending.key` from the `done` event. |
| `decision` | string | `confirm` or `cancel`. |

Only the key is sent, never the write's arguments: the server keeps the proposal, so what is saved is exactly what the card showed.

**Success:** `200`, `{"message": "...", "outcome": "...", "details": "..."}`.

| `outcome` | Meaning |
| --- | --- |
| `ran` | This call did the write. |
| `replayed` | An earlier call with the same key did it. Nothing was saved twice. |
| `still_running` | A call with the same key is still running. Confirm again to check on it. |
| `cancelled` | The user pressed Cancel. Nothing was saved by this call. **Exception:** if Cancel arrives while the first Confirm for the same key is still running, the answer is still `cancelled`, but that first write is not stopped and can still save the note. |
| `left_pending` | Cancel was pressed while the write was still running: it was not stopped. |
| `refused` | The query can't run (for example a column that does not exist). Retrying won't help. |

`details` is there only for a confirmed query: the SQL and its rows.

**Errors**

| Status | Body | When |
| --- | --- | --- |
| `400` | `{"error": "Invalid confirmation.", "issues": [...]}` | The request fails the schema. |
| `404` | `{"error": "No pending save with this key. Ask again."}` | No proposal with this key in this conversation (already decided, or the service restarted). |
| `503` | `{"error": "Saving failed (...). Try again: it can't save twice."}` | The write failed and nothing was saved. Confirm again retries the same key. **Rare case:** if the write fails and the database also fails while its claim is being released, the claim stays `running`. After the database is back, Confirm returns `still_running` until the claim is stale (300 s), and only then runs the write again. |
| `502` | `{"error": "The AI service sent something unexpected."}` | Python answered with another status or an unknown body. |
| `502` | `{"error": "The AI service is not available."}` | Python can't be reached. |

### `POST /api/notes`

**Request:** `{"text": "..."}`. 1 to 20,000 characters, at least one character that is not a space, no NUL. Sent as typed (not trimmed), so the same text always gives the same note. Unknown fields are rejected.

**Success:** `200`, `{"note_id": 42, "chunks": 3, "created": true}`. `created` is false when the same note was already saved with chunks for the current embedding model: saving twice changes nothing. If the embedding model has changed, saving an existing note adds chunks for the new model and returns `created: true`, so `created` does not by itself mean the note text was new.

**Errors**

| Status | Body | When |
| --- | --- | --- |
| `400` | `{"error": "Invalid note.", "issues": [...]}` | The request fails the schema. |
| `502` | `{"error": "Saving failed. Is the AI service running?"}` | Python failed, can't be reached, or Ollama is down. |

### `GET /api/notes/:id`

**Request:** `id` in the path, a whole number of at least 1.

**Success:** `200`, `{"id": 42, "text": "...", "body_part": "left knee", "severity": 4, "note_date": "2022-04-03"}`. The three fields can be null.

**Errors**

| Status | Body | When |
| --- | --- | --- |
| `400` | `{"error": "Invalid note id."}` | The id is not a whole number of at least 1. |
| `404` | `{"error": "Note not found."}` | No such note for this user. Another user's note also gives 404, not 403, so its existence is not revealed. |
| `502` | `{"error": "The notes service is not available."}` | Python failed or can't be reached. |

### `PUT /api/notes/:id/fields`

**Request:** all three fields are required, and null means unknown (a missing field would clear it, so leaving one out is an error).

| Field | Type | Rules |
| --- | --- | --- |
| `body_part` | string or null | Up to 100 characters, no NUL. Only spaces counts as null. |
| `severity` | number or null | A whole number from 1 to 10. |
| `note_date` | string or null | A real date as `YYYY-MM-DD` (`2026-02-30` is refused). |

**Success:** `200`, the corrected note, in the same shape as `GET /api/notes/:id`.

**Errors**

| Status | Body | When |
| --- | --- | --- |
| `400` | `{"error": "Invalid note id or fields."}` | The id or the body fails the schema. |
| `404` | `{"error": "Note not found."}` | No such note for this user. |
| `502` | `{"error": "The notes service is not available."}` | Python failed or can't be reached. |

### `POST /api/journal`

**Request:** every field is optional.

| Field | Type | Rules |
| --- | --- | --- |
| `query` | string | Up to 1,000 characters, no NUL. Empty or only spaces counts as no text. |
| `filters.body_part` | string | 1 to 100 characters, no NUL. Matches any part of the saved body part. |
| `filters.min_severity` | number | A whole number from 1 to 10. |
| `filters.date_from`, `filters.date_to` | string | Real dates as `YYYY-MM-DD`. |

**Success:** `200`, a list of notes: `id`, `text`, `body_part`, `severity`, `note_date`, `score`.

- Without text: the filtered notes, newest first, and `score` is null.
- With text: the matching notes, best first, from the best search (BM25 and vector, then MiniLM). `score` is MiniLM's score, which is not a 0 to 1 number. Unrelated notes are hidden. No chat model runs.

**Errors**

| Status | Body | When |
| --- | --- | --- |
| `400` | `{"error": "Invalid filters.", "issues": [...]}` | The request fails the schema. |
| `502` | `{"error": "The journal service is not available."}` | Python failed or can't be reached, or its answer failed the schema. |

### `GET /api/journal/body-parts`

**Success:** `200`, a list of strings: the body parts in this user's notes.

**Errors:** `502`, `{"error": "The journal service is not available."}`.

### `GET /api/journal/timeline`

**Success:** `200`, a list of points: `note_id`, `note_date` (`YYYY-MM-DD`), `body_part`, `severity` (1 to 10). Ids and fields only, never note text. Oldest first. Notes with no date, body part or severity are left out, and over the point limit only the newest are kept.

**Errors:** `502`, `{"error": "The journal service is not available."}`.

## The AI service (what the TS API calls)

FastAPI answers on `:8000`. The page never calls it directly. The test page `/docs` lists the same endpoints.

| Method and path | Request | Success | Called by |
| --- | --- | --- | --- |
| `POST /agent/stream` | as `/api/agent/stream` | `200`, the event stream, and the `X-Request-ID` header | TS API |
| `POST /agent/confirm` | as `/api/agent/confirm` | `200`, the confirm result | TS API |
| `POST /notes` | as `/api/notes` | `200`, `{note_id, chunks, created}` | TS API |
| `GET /notes/{note_id}` | none | `200`, the note | TS API |
| `PUT /notes/{note_id}/fields` | as `/api/notes/:id/fields` | `200`, the note | TS API |
| `POST /journal` | as `/api/journal` | `200`, the list of notes | TS API |
| `GET /journal/body-parts` | none | `200`, the list | TS API |
| `GET /journal/timeline` | none | `200`, the list | TS API |
| `POST /extract` | `{"note": "..."}`, 1 to 20,000 characters | `200`, the extracted fields; nothing is saved | Nothing: a Project 1 endpoint, for the `/docs` page |
| `POST /index` | `{"notes": [...]}`, 1 to 100 notes | `200`, `{total, added, rebuilt}` | Nothing: Project 1, writes the old JSON file, not Postgres |

**How Python answers errors.** The body is `{"detail": ...}`, with one exception: an unhandled exception (`500`) gets Starlette's default plain-text answer, `Internal Server Error`, not JSON. A client must not assume every error body parses as JSON.

| Status | When |
| --- | --- |
| `400` | The `Content-Length` header is not a number. |
| `404` | `GET /notes/{id}` or `PUT /notes/{id}/fields`: no such note for this user. `POST /agent/confirm`: no pending proposal with this key. |
| `413` | The body is larger than 1,000,000 bytes. A declared `Content-Length` over the limit is refused before the body is read. Without one, the body is read and counted until it goes over the limit. |
| `422` | The request fails the Pydantic model: a missing or unknown field, a value out of range, a NUL character. `detail` is FastAPI's list of problems. |
| `502` | `POST /extract`: the model returned invalid fields twice. |
| `503` | Ollama is down, can't be reached or is too slow, after one retry (any endpoint). `POST /agent/confirm`: the write failed. |
| `500` | Anything else. |

- Every request body rejects unknown fields (`StrictRequest`), so a misspelled field is an error, not ignored.
- On the agent stream, a failure after the start becomes an `error` event, as on the TS API.

## Planned endpoints

Designed in the [system design](system-design.md), not built. Their exact limits and messages are set in the Medical PDFs and Doctor report steps.

### `POST /documents` (planned)

- **Request:** a multipart upload with one PDF file.
- **Success:** the saved document's id, its extracted fields (date, doctor, clinic, diagnosis, medications, follow-ups, body part, type), its number of pages and chunks, and `created` (false when the same file was already saved, found by its hash).
- **Errors:** a scan or photo (no text), a file over the size or page limit, a file that is not a PDF, an empty file, a broken PDF, and the model or the disk failing. Each has its own status, code and message, written in the [PDF ingestion spec](pdf-ingestion-spec.md) (`413`, `415`, `422`, `503`, `500`). Python never answers `502` here: on the TS API `502` stays "the AI service is not available". The limits are 10 MB, 50 pages and one file.
- **Both hops:** the TS API checks the size and type before passing the file on.
- **Citations from a PDF** (changes the `done` event's `citations`): a PDF citation has no `note_id`, `start` or `end`. It carries the document id, the `page`, the `section_title` and the `quote` (see the [data model](data-model.md)). The exact fields are set in the Medical PDFs step.

### `GET /report` (planned)

- **Request:** a date range, `date_from` and `date_to`, as `YYYY-MM-DD`.
- **Success:** the report as HTML: every note and PDF in the range, grouped by body part, then by date, with a short summary per body part. The page saves it as a PDF from the browser.
- **Rules:** reads only saved data and calls no model, so every line is true and the report works when Ollama is down. Only this user's notes.
- **Errors:** a bad date range (`400` on the TS API).

## Error catalog

One list for the whole app. The page shows the `error` text as it is.

| Status | Where | Meaning | What the user can do |
| --- | --- | --- | --- |
| `400` | TS API | The request is wrong: the body fails the schema, or an id is not a number. `issues` lists the problems. | Fix the input. A bug in the page if it comes from a normal click. |
| `404` | TS API, Python | The note or the pending save does not exist for this user. | Reload, or ask again. |
| `413` | Python | The body is over 1 MB. The TS API's own JSON limit is 100 KB, so this rarely gets through. | Send less. |
| `422` | Python | The body fails the Pydantic model. The TS API checks the same rules first. The page never sees a `422`: the TS API turns it into `502` (on the agent stream, into an `error` event). | A bug in the schemas. The contract test (`api/tests/python-contract.test.ts`) compares the main schema properties, not every validator, so drift can go unseen. |
| `502` | TS API | Python can't be reached, failed, or answered something the schema does not allow. | Start the AI service, then try again. |
| `503` | Python, and the confirm route | Ollama is down or too slow, or a confirmed write failed (nothing saved). | Start Ollama, or press Confirm again. It can't save twice. |
| `500` | Python | An unexpected bug. The TS API turns it into `502`. | Report it, with the `X-Request-ID` if there is one. |
| `error` event | Agent stream | The run failed after the stream started. | Ask again. |

**Known gaps**

- **The TS API has no JSON error handler.** A body that is not valid JSON, or one over Express's 100 KB limit, gets Express's default HTML error page, not `{"error": ...}`.
- **Python's status codes are lost on most TS routes.** Except for confirm (`404` and `503` are passed on) and the two note routes (`404`), any Python error becomes `502`. So "Ollama is down" (`503`) shows as "service not available", not as its own message.
- **The `X-Request-ID` header stops at the TS API.** Python sends it on the agent stream, but the TS API does not pass it to the page, so a user can't quote it.
