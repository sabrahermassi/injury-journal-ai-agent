import { z } from "zod";

// Project 4.1: what the Journal page sends and what Python sends back.
// Postgres text can't hold the NUL character: reject it here, before Python.
const noNul = (text: string) => !text.includes("\u0000");
// A real calendar date in YYYY-MM-DD: 2026-02-30 and 2026-13-01 are rejected.
const isoDate = z.iso.date();

// What React sends to POST /api/journal. No text = newest first; text = the matching notes, best first.
// The same limits as Python, or stricter: see tests/python-contract.test.ts.
export const JournalRequest = z.object({
  query: z.string().max(1000).refine(noNul, "must not contain NUL").optional(),
  filters: z
    .object({
      body_part: z.string().min(1).max(100).refine(noNul, "must not contain NUL").optional(),
      min_severity: z.number().int().min(1).max(10).optional(),
      date_from: isoDate.optional(),
      date_to: isoDate.optional(),
    })
    .optional(),
});
export type JournalRequest = z.infer<typeof JournalRequest>;

// One note as Python sends it back. score is MiniLM's match score (not 0 to 1), null when no text was typed.
export const JournalNote = z.object({
  id: z.number().int(),
  text: z.string(),
  body_part: z.string().nullable(),
  severity: z.number().int().nullable(),
  note_date: z.string().nullable(),
  score: z.number().nullable(),
});
export type JournalNote = z.infer<typeof JournalNote>;

export const JournalNotes = z.array(JournalNote);
export const BodyParts = z.array(z.string());

// One note on the injury timeline, as Python sends it: IDs and fields only, no note text.
export const TimelinePoint = z.object({
  note_id: z.number().int(),
  note_date: isoDate,
  body_part: z.string(),
  severity: z.number().int().min(1).max(10),
});
export type TimelinePoint = z.infer<typeof TimelinePoint>;
export const Timeline = z.array(TimelinePoint);
