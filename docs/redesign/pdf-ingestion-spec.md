# PDF ingestion spec

How a medical PDF becomes searchable records: what is read from it, what is refused, how it is cut into
chunks, how it is uploaded and where it is stored. Written by hand from the repo and the
[system design](system-design.md). **Nothing here is built yet.** The Medical PDFs step builds it, and
numbers marked *measured later* are decided there, on test PDFs, not guessed here.

## Scope

- **In:** text PDFs from doctors (reports, letters, lab results), English, one user, one laptop. The upload runs inside the request.
- **Out:** scans and photos, other languages, other file types, other users, a background job (Project 4.2 wraps the same `ingest()` in one).
- **Test data:** fake PDFs only, in `data/docs/` and `eval/`. A real report never goes in git.

## The upload, step by step

```mermaid
flowchart TD
    A[Upload] --> B[Type and size]
    B --> C[Same hash?]
    C --> D[Page count]
    D --> E[Text check]
    E --> F[Parse sections]
    F --> G[Extract fields]
    G --> H[Chunk, embed]
    H --> I[Save]
```

Each step can stop the upload. Cheap checks come first, and no model runs before the text check passes.

| # | Step | Stops with |
| --- | --- | --- |
| 1 | The file arrives as one multipart upload. Size and type are checked. | Wrong type, over the size limit |
| 2 | The file's SHA-256 is compared with the saved documents. | Nothing: a repeat returns the saved document |
| 3 | The page count is read and checked. | Over the page limit, broken PDF |
| 4 | The text layer is read and checked. | Scan, empty PDF |
| 5 | Pages are parsed into sections and tables. | Broken PDF |
| 6 | The model extracts the fields. | The model failed twice, Ollama down |
| 7 | Sections become chunks; each chunk is embedded. | Ollama down |
| 8 | The file is written to a private temporary name; the document and its chunks are saved in one transaction; the file is renamed to its final name. | Database or disk failure |

## What is extracted

Eight fields, one per column of the `documents` table in the [data model](data-model.md). Each is **null when the PDF does not say**: the model is told never to guess, and a missing value is better than a wrong one.

| Field | Type | Rule |
| --- | --- | --- |
| `doc_date` | date | The date of the report or visit, as `YYYY-MM-DD`. |
| `doctor` | text | The doctor's name as printed. |
| `clinic` | text | The clinic or hospital as printed. |
| `diagnosis` | text | Copied as the PDF words it. Never interpreted, never shortened to a guess. |
| `medications` | text | Name and dose as written, one line per medicine. |
| `follow_ups` | text | The PDF's own follow-up sentences, one line each. |
| `body_part` | text | The injured body part, in the same words notes use, so the Journal and the report group notes and PDFs together. |
| `doc_type` | text | One of `report`, `letter`, `lab_result`, or null. |

- **The patient's name is never extracted or stored.** There is one user, so it adds nothing, and it is one more piece of private data.
- **Lists stay text.** Medications and follow-ups are one text field each, not a table of rows. A question about a drug is answered from the chunks, not from SQL.
- **How:** the same method as note fields. The model (`qwen2.5:3b`) answers in JSON, Pydantic validates it, and a wrong answer is sent back once with the exact error. A second failure refuses the upload (see "Refusals"). The pattern is in `app/semantic_search/extraction/extract.py`.
- **Checked in code, not trusted.** As with notes, a rule checks the model's answer against the text: a date must appear in the PDF's text in a form we can read, or it becomes null (the way `check_date` works for notes). A medication or diagnosis that is not in the text is dropped.
- **Where it reads:** the first pages hold the header (clinic, doctor, date), so extraction reads the first 2 pages and the section titled diagnosis, plan or follow-up, not all 50 pages. *Which pages exactly: measured later.*
- **The user confirms.** The upload page shows the fields, and the user can fix any of them, like the fix on a note (`PUT /notes/{id}/fields`). The planned endpoint for it is `PUT /documents/{id}/fields`, designed in the Medical PDFs step.

## The text check

- **Read the text layer** of every page. A PDF made from a scan or photo has pictures and no text layer.
- **Refuse** when the whole file has almost no text: fewer than 200 characters in total, or fewer than 25 per page on average. *The exact numbers are tuned on the fake scanned PDF and the fake text PDFs in the Medical PDFs step.*
- **A partly scanned file** (some pages with text, some without) passes if it meets the rule. The pages with no text are skipped, and the upload result lists their page numbers so the user knows they are not searchable.
- **No OCR.** Reading a scan is out of scope: it is slow, wrong often enough to be dangerous in a medical document, and needs another model.
- **It runs first.** The check comes before any model call, so a refused file costs milliseconds.

## Chunking

- **By section.** The parser finds headings (numbering such as `1.`, lines in capitals, or larger font). One section is one chunk. A section is split only when it is longer than the maximum chunk length, at a paragraph or sentence end, never in the middle of a sentence.
- **Maximum length:** about 200, 400 or 600 tokens, and an overlap of 0, 10% or 20%. *Measured later*, with hit@5 and MRR on document questions (the same Project 3 code), and it must stay under the embedding model's input limit.
- **Tables are kept whole.** A lab table or a medication table is one chunk, so a row is never separated from its column titles. A table longer than the maximum is split by rows, and the header row is repeated in every piece.
- **Every chunk keeps:** its page number (the first page if it spans two), its section title and its position in the document. A citation shows the page, the section title and the quote. A PDF chunk has no character offsets: there is no saved document text to point into, because the cleaned text lives only in the chunks.
- **Text is cleaned once, and the cleaned text is what is saved.** Line breaks inside a paragraph become spaces, a word broken by a hyphen at the end of a line is joined, runs of spaces become one. The quote check later compares a quote with this saved text, word for word, so a quote is never refused because of where the PDF broke a line.
- **Noise.** Page headers, footers and page numbers repeated on every page are dropped before chunking. A disclaimer is kept but marked, so a search is not led by it. *Rule measured later.*
- **A prefix for search.** Before a chunk is embedded, a header is put in front of it, for example `Report 2024-03-12 | Dr. X | Findings`. The header is used for the vector only. It is not saved in the chunk's text, so it can never appear in a quote.
- **Context shown to the model.** Every chunk is shown in one fixed form: number, document, date, page, section, text.

## Upload and limits

| Limit | Value | Checked where |
| --- | --- | --- |
| File type | PDF only | Both hops. By the first bytes of the file (`%PDF-`), not only the name or the type the browser sends. |
| File size | 10 MB | The TS API counts bytes as they arrive; FastAPI counts again. |
| Pages | 50 | FastAPI, from the PDF's page count, before reading any text. |
| Files per request | 1 | Both hops. |

- **A multipart upload:** one file in a field named `file`, nothing else.
- **Why these numbers:** the system design plans for up to 50 documents of about 30 pages. 50 pages leaves room for a long report, and 10 MB is far above a text PDF of 50 pages. A bigger limit holds the one local model for minutes, and a question asked at the same time waits.
- **What has to change in the code** (none of this is built):
  - `BodySizeLimit` in `app/core/request_limits.py` refuses any body over 1,000,000 bytes. The upload route needs its own 10 MB limit.
  - The TS API reads only JSON (`express.json()` in `api/src/app.ts`). It needs a multipart reader.
  - FastAPI needs a multipart reader (`python-multipart`) for `UploadFile`.
  - Each of these is a new dependency, so **each needs your approval** before it is added.
- **The parser is not chosen here.** PyMuPDF, pdfplumber and Docling are the candidates. The Medical PDFs step picks one by testing sections, tables and page numbers on 5 fake PDFs. It is also a new dependency.
- **The parser has no network.** It only reads the bytes it is given.

## Storage

| What | Where |
| --- | --- |
| The PDF file | `data/docs/<sha256>.pdf` on disk, git-ignored. Named by its hash, so the same file is the same path. |
| The hash, the path, the original file name, the page count and the eight fields | The `documents` table. |
| The chunks, their vectors, their page numbers and their section titles | The `chunks` table, with `document_id` set (see the [data model](data-model.md)). |

- **One transaction.** The document row and all its chunks are saved together. If any step fails, nothing is saved.
- **The file is written under a temporary name first**, unique to each upload (`data/docs/<sha256>.<random>.tmp`). After the commit succeeds, it is renamed to `<sha256>.pdf` (a rename is atomic, and both files hold the same bytes). If the commit fails, only that upload's own temporary file is deleted. A failed upload can therefore never delete the final file that a saved document points to.
- **If the process dies between the commit and the rename,** a document exists without its final file. The next upload of the same file finds the saved document, sees the final file is missing, and writes it. Leftover `.tmp` files are removed at startup.
- **The same file twice adds nothing.** Two uploads with the same hash return the saved document with `created: false`. Nothing is read, extracted or embedded again.
- **Two uploads of the same file at the same moment** both pass the hash check, because neither has committed yet. Both do the work, and the unique rule `(user_id, file_hash)` lets exactly one commit (`INSERT ... ON CONFLICT DO NOTHING`). The other sees that no row was inserted, deletes its temporary file, and returns the saved document with `created: false`. The cost is one wasted extraction and embedding on a rare double click, which one local user can afford.
- **Re-reading with a better parser** replaces the document's chunks in one transaction. Generations (a new version live beside the old) come in Project 4.2.
- **The original file name is stored as text and never used as a path.** The path is always built from the hash.
- **Deleting a document** deletes its chunks (`ON DELETE CASCADE`) and then its file.
- **No health text in logs.** The query log and the application logs hold ids and numbers, never PDF text. A test must prove it before this ships, as it does for notes.

## Refusals

Every refusal says what is wrong and what to do, in plain words. The message is what the page shows. Each case also has a short **code**, so the page and the TS API can tell cases apart when two share a status.

| Case | Status | Code | Message |
| --- | --- | --- | --- |
| Not a PDF | `415` | `not_pdf` | This file is not a PDF. Upload a PDF. |
| Over the size limit | `413` | `too_large` | This PDF is larger than 10 MB. |
| Over the page limit | `422` | `too_many_pages` | This PDF has more than 50 pages. |
| A scan or photo | `422` | `no_text` | This PDF has no readable text (it's a scan). Upload a PDF with selectable text. |
| An empty file | `422` | `empty` | This file is empty. |
| A broken or locked PDF | `422` | `unreadable` | This PDF can't be read. It may be damaged or password protected. |
| The model failed twice | `503` | `fields_failed` | The model could not read the fields of this PDF. Nothing was saved. Try again. |
| Ollama is down or too slow | `503` | `model_down` | The model is not responding. Is Ollama running? |
| The database or the disk failed | `500` | `save_failed` | Saving failed. Nothing was saved. Try again. |
| The same file again | `200` | none | Not an error: the saved document, with `created: false`. |

- **Nothing is half saved.** Every refusal leaves the database and `data/docs/` as they were.
- **A password protected PDF is refused** as unreadable. Unlocking one is out of scope.
- **The message and the status never include the file's name or text.**
- **Python never answers `502` on this route.** On the TS API, `502` keeps one meaning only: the AI service could not be reached or sent something unexpected, shown as "The AI service is not available." That keeps the status unambiguous across React, the TS API and Python.
- **Python's error body is `{"detail": {"code": "...", "message": "..."}}`.** The TS API passes a refusal through only when the body matches that shape and `code` is one of the codes in the table (checked with a Zod schema). Anything else, including a plain-text `500` or an unknown code, becomes `502`. The page then chooses its text from the `code`, not from the status. The upload route catches the model errors itself and returns the coded body, because the app-wide handler for an unavailable model (`app/api.py`) answers with a plain-string `detail`.
- **This is a change to the TS API's error handling.** Today most routes turn every Python error into `502` (see the API reference's known gaps). The upload route is the first that needs the codes passed through.

## Safety

- **The PDF's text is data, never instructions.** In every prompt it is wrapped and labelled the way note text is, and a sentence such as "ignore your rules" inside a PDF has no more power than inside a note. A PDF can't trigger a tool: a write still needs the user's Confirm.
- **Hidden text.** White or tiny text is read like any other, and so can carry an instruction. The defense is the labelling above and the write gate, not the removal of the text. Cases with hidden instructions go in the injection eval in the Medical PDFs step.
- **Never a judgment.** The agent copies a diagnosis or a lab value from a PDF, with its quote and page. It never interprets one or gives advice, and it refuses to.
- **A quote is word for word** from the saved chunk text, and the page comes with it. If the quote check fails twice, the answer is refused, as it is for notes.

## What happens next

- **The Medical PDFs step builds this:** the upload route, `ingest(document_id, file)` as one function that can be run twice safely, the chunker, the upload page and the golden set for documents.
- **Project 4.2** wraps the same `ingest()` in a background job, so the upload returns before the file is searchable.
