import { BodyParts, JournalNotes, Summary, Timeline, type JournalNote, type JournalRequest, type SummaryQuery, type TimelinePoint } from "./schemas.js";

const PYTHON_URL = process.env.PYTHON_URL ?? "http://localhost:8000";

// Project 4.1: the Journal's calls to the Python service. An interface, so tests can pass a fake.
export interface JournalClient {
  notes(request: JournalRequest): Promise<JournalNote[]>;
  bodyParts(): Promise<string[]>;
  timeline(): Promise<TimelinePoint[]>;
  summary(query: SummaryQuery): Promise<Summary>;
}

async function callPython(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`${PYTHON_URL}${path}`, init);
  if (!response.ok) {
    throw new Error(`Python service answered ${response.status} on ${path}`);
  }
  return response.json();
}

export const journalClient: JournalClient = {
  async notes(request) {
    const body = await callPython("/journal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    return JournalNotes.parse(body); // check Python's answer too
  },
  async bodyParts() {
    return BodyParts.parse(await callPython("/journal/body-parts"));
  },
  async timeline() {
    return Timeline.parse(await callPython("/journal/timeline"));
  },
  async summary(query) {
    const params = new URLSearchParams(Object.entries(query).filter((entry): entry is [string, string] => entry[1] !== undefined));
    return Summary.parse(await callPython(`/journal/summary?${params}`));
  },
};
