# Golden set

|                  |                                                                              |
| ---------------- | ---------------------------------------------------------------------------- |
| **File**         | `eval/rag_evals/golden.json`, loaded with Pydantic in `app/rag_evals/golden.py` |
| **Size**         | 80 questions over the 20 test notes, 84 relevant passages                    |
| **Why**          | If the right chunk is never retrieved, no prompt can fix the answer, so retrieval is measured on its own |

## One question

```json
{
  "id": "g001",
  "question": "What did Dr. Lambert say about an X-ray for my ankle?",
  "kind": "keyword",
  "relevant": [{ "note": "n06", "passage": "said no X-ray was needed because I could take four steps" }]
}
```

- **note**: a test note id from `eval/ask_notes/notes.json`.
- **passage**: a short piece copied word for word from that note.
- A retrieved chunk is **relevant** when it belongs to that note and contains the passage.

## Why passages, not chunk ids

Chunk ids are numbers Postgres hands out. Save the notes again, or change the chunk size, and every id changes. A passage still points to the same words, so the golden set survives re-ingesting and chunking experiments.

## The four kinds

| Kind         | Count | What it tests                                        | Example                                         |
| ------------ | ----- | ---------------------------------------------------- | ----------------------------------------------- |
| `keyword`    | 30    | Exact names, numbers and rare words: BM25's strength | "When was my last tetanus shot?"                |
| `paraphrase` | 42    | Other words than the note: vector search's strength  | "Did my finger need to be sewn up?" (stitches)  |
| `multi`      | 4     | The answer needs passages from two notes             | "How long can I stand on my left leg after the sprain?" |
| `filtered`   | 4     | Vague alone; a date filter picks the right note      | "How bad was the knee pinch?" + October 2026    |

The first 30 (`g001` to `g030`) were the starting set; the rest grow it to 80, as the plan asks.

## Checks

`uv run python -m app.rag_evals.golden` and the tests check that:

- every id is unique, and every field has the right shape;
- every passage is really in its note;
- every passage fits inside **one** chunk (300 characters). A passage split across two chunks could never be retrieved whole.

```
80 golden questions: 4 filtered, 30 keyword, 4 multi, 42 paraphrase
84 relevant passages across 20 notes
All passages found in their note and inside one chunk.
```

## Limits

- One person wrote all 80 questions, so they share that person's phrasing. Real users ask differently (Project 5 adds cases from real traffic).
- 20 short notes: a difference of 1 or 2 questions is noise, not proof.
