import request from "supertest";
import { describe, expect, it } from "vitest";
import { createApp } from "../src/app.js";
import { readEvents, type AskNotesClient } from "../src/ask-notes/python-client.js";
import type { SemanticSearchClient } from "../src/semantic-search/python-client.js";

const search: SemanticSearchClient = { search: async () => [], bodyParts: async () => [] };

const NOTE = { id: 5, text: "Saw Dr. Lambert.", body_part: "ankle", severity: 4, note_date: "2026-04-06" };

function fakePython(): AskNotesClient {
  return {
    async note(id) {
      return id === 5 ? NOTE : null;
    },
  };
}

function app(python: AskNotesClient) {
  return createApp({ semanticSearch: search, askNotes: python });
}

describe("Notes API", () => {
  it("returns one note, 404 for an unknown one, 400 for a bad id", async () => {
    const python = fakePython();
    expect((await request(app(python)).get("/api/notes/5")).body).toEqual(NOTE);
    expect((await request(app(python)).get("/api/notes/6")).status).toBe(404);
    expect((await request(app(python)).get("/api/notes/abc")).status).toBe(400);
  });

  it("reads Server-Sent Events even when they arrive cut into pieces", async () => {
    const text = 'data: {"type":"reset"}\n\ndata: {"type":"answer","text":"hi"}\n\n';
    const bytes = new TextEncoder().encode(text);
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let i = 0; i < bytes.length; i += 7) controller.enqueue(bytes.slice(i, i + 7));
        controller.close();
      },
    });
    const events: unknown[] = [];
    for await (const event of readEvents(body)) events.push(event);
    expect(events).toEqual([{ type: "reset" }, { type: "answer", text: "hi" }]);
  });
});
