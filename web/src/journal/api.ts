// Project 4.1: the shapes the TS API sends back, and the two calls the Journal page makes.

export type JournalNote = {
  id: number;
  text: string;
  body_part: string | null;
  severity: number | null;
  note_date: string | null;
  score: number | null; // MiniLM's match score for the text typed (higher = closer); null when nothing was typed
};

export type JournalFilters = {
  body_part?: string;
  min_severity?: number;
  date_from?: string;
  date_to?: string;
};

export async function fetchBodyParts(): Promise<string[]> {
  const response = await fetch("/api/journal/body-parts");
  if (!response.ok) throw new Error("Could not load body parts");
  return response.json();
}

// No text: the newest notes that pass the filters. Text: the notes that match it, best first.
export async function fetchNotes(query: string, filters: JournalFilters): Promise<JournalNote[]> {
  const response = await fetch("/api/journal", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(query ? { query, filters } : { filters }),
  });
  if (!response.ok) throw new Error("Loading the notes failed");
  return response.json();
}

export type SavedNote = { note_id: number; chunks: number; created: boolean }; // created: false = already saved

// Save a new note. Python reads its fields (body part, severity, date) with the language model.
export async function saveNote(text: string): Promise<SavedNote> {
  const response = await fetch("/api/notes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) throw new Error("Saving the note failed");
  return response.json();
}

// All three fields are sent; null means unknown.
export type NoteFields = { body_part: string | null; severity: number | null; note_date: string | null };

export async function fixFields(id: number, fields: NoteFields): Promise<void> {
  const response = await fetch(`/api/notes/${id}/fields`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(fields),
  });
  if (!response.ok) throw new Error("Saving the fixes failed");
}

// One note on the injury timeline: IDs and fields only.
export type TimelinePoint = { note_id: number; note_date: string; body_part: string; severity: number };

export async function fetchTimeline(): Promise<TimelinePoint[]> {
  const response = await fetch("/api/journal/timeline");
  if (!response.ok) throw new Error("Could not load the timeline");
  return response.json();
}
