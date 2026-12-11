// Project 4.1: the shapes the TS API sends back, and the two calls the Journal page makes.

export type JournalNote = {
  id: number;
  text: string;
  body_part: string | null;
  severity: number | null;
  note_date: string | null;
  score: number | null; // closeness to the text typed; null when nothing was typed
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

// No text: the newest notes that pass the filters. Text: the same notes, ranked by meaning.
export async function fetchNotes(query: string, filters: JournalFilters): Promise<JournalNote[]> {
  const response = await fetch("/api/journal", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(query ? { query, filters } : { filters }),
  });
  if (!response.ok) throw new Error("Loading the notes failed");
  return response.json();
}
