# Measurements of the real journal

What `app.redesign.measure_data` printed on the real journal on 2026-12-12. It holds counts and averages only,
no note text. The system design and the benchmark use these numbers.

```bash
uv run --env-file .env python -m app.redesign.measure_data
```

```text
Notes: 24
Length: 13,893 characters, about 3,474 tokens (average 145, longest 190)
Fits now: 11% of 32,768 (qwen2.5:3b), 85% of 4,096 (Ollama default)
Growth: 10 months with notes, 1.9 notes and about 311 tokens per month (dated notes only)
In a year: about 7,204 tokens, 22% of 32,768, 176% of 4,096
Empty fields (of 24 notes): note_date 5, body_part 6, injury 5, cause 6, severity 5
Body parts: 14 spellings, 10 after lowercase and without left/right
Chunks: 78 (3.2 per note)
Tokens are estimated as characters / 4.
```

How the numbers connect:

- 311 tokens a month is the characters of the dated notes, divided by 4 and by the 10 months with notes. The 5
  notes without a date are left out, so it is not 1.9 notes × 145 tokens (about 276).
- With all 24 notes already in the prompt (about 3,474 tokens) and 311 more each month, the 32,768-token
  context fills in about 94 months, or about 8 years.
- One in five notes or more misses a field (5 or 6 of 24), so every feature has to handle empty fields.
