# Journal (Project 4.1)

The web app has three pages: AI Assistant, New entry and Journal. This doc covers two of them, **New
entry** and **Journal**, both reading your notes from Postgres. New entry is where you write a note and
check its fields; the Journal shows the pain timeline and searches your notes with filters in plain SQL. They replace Project 1's Search page, which read the
old JSON file (`data/semantic_search/notes.json`) instead of the notes the assistant uses.

## Files

| File                            | Job                                                                         |
| ------------------------------- | --------------------------------------------------------------------------- |
| `app/journal/notes.py`          | The SQL queries: notes (newest first, or by meaning), body parts, timeline  |
| `app/journal/router.py`         | `POST /journal`, `GET /journal/body-parts`, `GET /journal/timeline`         |
| `api/src/journal/`              | TS API: the same three under `/api/journal`, Zod schemas                    |
| `web/src/journal/`              | `NewEntryPage.tsx` with `AddNote.tsx` (write a note, fix its fields); `JournalPage.tsx` with `Timeline.tsx` (the chart) and the search; `NoteList.tsx` lists notes a few rows at a time |
| `tests/journal/`                | Its tests (`test_notes.py` needs Postgres running)                          |

## How it works

- **Filters are plain SQL**: body part matches when it contains the text, any case ("knee" also finds
  "Right knee"); severity is a minimum (6 includes 7); From and To include both dates. No
  language model guesses them, unlike the assistant's searchNotes, which has no date filter and reads the
  filters from your words. A note without a date never matches a date filter.
- **No notes show until your first search.** The page first opens with the chart and the filters; press
  Search. The results then stay, also when you leave the Journal and come back, until your next search.
- **No text**: the newest notes first, notes without a date last.
- **Text**: the same notes, ranked by meaning. The embedding model (nomic-embed-text) turns the text into a
  vector, and each note scores by its closest chunk. There is no cutoff: a filtered note always shows, a low
  score just puts it lower.
- **One user**: every query filters on `user_id`, like the rest of the app.
- **Limits**: 50 notes per search; when a search returns 50, the page says "(the first 50)", even if
  exactly 50 match; 10 rows show at first, **Show
  more** adds 10; text up to 1,000 characters; Zod checks every request before Python.
- Note text goes to the user's own page only, never to the logs.

## Adding a note (New entry page)

- **Save**: the box on the New entry page sends the text to `POST /api/notes` → Python `POST /notes`, the same ingest as
  before. The language model reads the body part, severity and date. Saving the same text twice keeps one
  note, and the page says "already saved".
- **Confirm or fix**: the page then shows the fields it read. "Looks right" closes them; "Save fixes" sends
  all three to `PUT /api/notes/:id/fields` → Python `PUT /notes/{id}/fields`. An empty field means unknown
  (null). A wrong field would otherwise end up silently in the filters, counts and timeline.
- **Checks** (Zod, then Python again): body part up to 100 characters, no NUL; severity a whole number 1–10;
  a real date; all three keys sent, no others. A note that isn't yours is a 404. The fix is an `UPDATE` with
  parameters, on `id` and `user_id`, and the log keeps the note id only.
- Below the box, **Latest notes** lists your newest notes, 5 rows at first. After saving or fixing, it
  reloads. The Journal's chart and body part dropdown reload each time you open the Journal.

## Injury timeline

- A line chart of severity (0–10) by date for one body part; the dropdown picks it, the one with the most
  notes first. Hover or tab to a point for its date and severity; "Show as a table" lists them.
- One SQL query on the saved fields (`GET /journal/timeline`): no language model. It sends note ids and
  fields only, never note text. Body parts are in lower case, like the dropdown.
- A note without a date, a severity or a body part can't be placed, so it isn't on the chart. Fixing its
  fields puts it there. Up to 1,000 points.
- Drawn in plain SVG: no chart library, so no new dependency. It reloads after a note is added or fixed.

## Loading and errors

- On the first load, the page says so ("Searching your notes…", "Loading the timeline…", "Loading your
  latest notes…"). A later refresh is silent: the old list or chart stays until the new one arrives. The
  button that started it is disabled, so a double click sends nothing twice.
- A failed load says what probably went wrong and has a **Try again** button that sends the same request.
  Notes, body parts and the timeline fail separately: one failing never hides the others.
- Empty is not an error: "No notes match this search." on the Journal, and "No notes yet. Write your
  first one above." on New entry.
- If the body part list fails to refresh after it loaded once, the old list stays and the page says it may
  be out of date; only a failed first load leaves the dropdown with just "Any".

## Decisions

| Choice                               | Instead of                     | Trade-off                                                                 |
| ------------------------------------ | ------------------------------ | ------------------------------------------------------------------------- |
| Plain SQL filters                    | The agent's searchNotes        | Exact and instant; you set the filters yourself instead of typing a sentence |
| Vector ranking, no cutoff            | Project 3's search with MiniLM | Fast and every filtered note shows; less precise order than the reranker  |
| Best chunk per note                  | Whole-note vectors             | A long note ranks by its most relevant part                               |
