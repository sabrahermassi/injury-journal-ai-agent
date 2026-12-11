import request from "supertest";
import { describe, expect, it } from "vitest";
import { createApp } from "../src/app.js";
import type { JournalClient } from "../src/journal/python-client.js";
import type { JournalRequest } from "../src/journal/schemas.js";

// A fake note, safe to print.
const POINT = {
  note_id: 5,
  note_date: "2026-03-03",
  body_part: "knee",
  severity: 4,
};
const NOTE = {
  id: 5,
  text: "knee pain after running",
  body_part: "knee",
  severity: 4,
  note_date: "2026-03-03",
  score: null,
};

function fakePython(): JournalClient & { received: JournalRequest[] } {
  const received: JournalRequest[] = [];
  return {
    received,
    async notes(journalRequest) {
      received.push(journalRequest);
      return [NOTE];
    },
    async bodyParts() {
      return ["ankle", "knee"];
    },
    async timeline() {
      return [POINT];
    },
  };
}

const app = (python: JournalClient) => createApp({ journal: python });

describe("Journal API", () => {
  it("passes the filters to Python and returns the notes", async () => {
    const python = fakePython();
    const body = {
      filters: {
        body_part: "knee",
        min_severity: 3,
        date_from: "2026-03-01",
        date_to: "2026-03-31",
      },
    };
    const response = await request(app(python)).post("/api/journal").send(body);
    expect(response.status).toBe(200);
    expect(response.body).toEqual([NOTE]);
    expect(python.received).toEqual([body]);
  });

  it("accepts no filters and no text: the newest notes", async () => {
    const python = fakePython();
    expect(
      (await request(app(python)).post("/api/journal").send({})).status,
    ).toBe(200);
    expect(python.received).toEqual([{}]);
  });

  it.each([
    { query: "x".repeat(1001) },
    { query: "knee\u0000" },
    { filters: { body_part: "x".repeat(101) } },
    { filters: { body_part: "a\u0000" } },
    { filters: { min_severity: 11 } },
    { filters: { min_severity: 2.5 } },
    { filters: { date_from: "15/10/2026" } },
    { filters: { date_to: "2026-02-30" } },
  ])("rejects %j with 400 and never calls Python", async (body) => {
    const python = fakePython();
    expect(
      (await request(app(python)).post("/api/journal").send(body)).status,
    ).toBe(400);
    expect(python.received).toEqual([]);
  });

  it("returns 502 when Python is down", async () => {
    const python = fakePython();
    python.notes = async () => {
      throw new Error("connection refused");
    };
    expect(
      (await request(app(python)).post("/api/journal").send({})).status,
    ).toBe(502);
  });

  it("lists body parts", async () => {
    expect(
      (await request(app(fakePython())).get("/api/journal/body-parts")).body,
    ).toEqual(["ankle", "knee"]);
  });

  it("returns the timeline, and 502 when Python is down", async () => {
    const python = fakePython();
    expect(
      (await request(app(python)).get("/api/journal/timeline")).body,
    ).toEqual([POINT]);
    python.timeline = async () => {
      throw new Error("connection refused");
    };
    expect(
      (await request(app(python)).get("/api/journal/timeline")).status,
    ).toBe(502);
  });

  it("no longer serves Project 1's search", async () => {
    expect(
      (
        await request(app(fakePython()))
          .post("/api/search")
          .send({ query: "knee" })
      ).status,
    ).toBe(404);
    expect(
      (await request(app(fakePython())).get("/api/body-parts")).status,
    ).toBe(404);
  });
});
