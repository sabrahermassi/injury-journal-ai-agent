# Journal (Project 4.1)

The second tab of the web app: your notes from Postgres, with exact filters. It replaces Project 1's
Search page, which read the old JSON file (`data/semantic_search/notes.json`) instead of the notes the
assistant uses.

## Files

| File                            | Job                                                                         |
| ------------------------------- | --------------------------------------------------------------------------- |
| `app/journal/notes.py`          | The two SQL queries (newest first, or by meaning) and the body part list    |
| `app/journal/router.py`         | Endpoints `POST /journal` and `GET /journal/body-parts`                     |
| `api/src/journal/`              | TS API: `POST /api/journal`, `GET /api/journal/body-parts`, Zod schemas     |
| `web/src/journal/`              | The Journal page                                                            |
| `tests/journal/`                | Its tests (`test_notes.py` needs Postgres running)                          |

## How it works

- **Filters are exact SQL**: body part (contains, any case), minimum severity, From and To dates. No
  language model guesses them, unlike the assistant's searchNotes, which has no date filter and reads the
  filters from your words. A note without a date never matches a date filter.
- **No text**: the newest notes first, notes without a date last.
- **Text**: the same notes, ranked by meaning. The embedding model (nomic-embed-text) turns the text into a
  vector, and each note scores by its closest chunk. There is no cutoff: a filtered note always shows, a low
  score just puts it lower.
- **One user**: every query filters on `user_id`, like the rest of the app.
- **Limits**: 50 notes per page; text up to 1,000 characters; Zod checks every request before Python.
- Note text goes to the user's own page only, never to the logs.

## Decisions

| Choice                               | Instead of                     | Trade-off                                                                 |
| ------------------------------------ | ------------------------------ | ------------------------------------------------------------------------- |
| Plain SQL filters                    | The agent's searchNotes        | Exact and instant; you set the filters yourself instead of typing a sentence |
| Vector ranking, no cutoff            | Project 3's search with MiniLM | Fast and every filtered note shows; less precise order than the reranker  |
| Best chunk per note                  | Whole-note vectors             | A long note ranks by its most relevant part                               |

## Next

- Add a note on the Journal and confirm or fix the fields the model extracted.
