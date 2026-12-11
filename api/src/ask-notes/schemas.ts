import { z } from "zod";

// What the Python service sends back for GET /notes/:id.
export const Note = z.object({
  id: z.number().int(),
  text: z.string(),
  body_part: z.string().nullable(),
  severity: z.number().int().nullable(),
  note_date: z.string().nullable(),
});
export type Note = z.infer<typeof Note>;
