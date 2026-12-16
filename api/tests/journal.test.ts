import request from "supertest";
import { describe, expect, it } from "vitest";
import { createApp } from "../src/app.js";
import type { JournalClient } from "../src/journal/python-client.js";
import type { JournalRequest, Summary, SummaryQuery } from "../src/journal/schemas.js";

// A fake note, safe to print.
const POINT = { note_id: 5, note_date: "2026-03-03", body_part: "knee", severity: 4 };
const SUMMARY: Summary = {
  injuries: [
    {
      body_part: "knee",
      first_date: "2026-03-02",
      last_date: "2026-04-10",
      note_count: 2,
      highest_severity: 7,
      latest_severity: 3,
      pain_change: {
        first_date: "2026-03-02",
        first_severity: 7,
        latest_date: "2026-04-10",
        latest_severity: 3,
        trend: "lower",
        text: "Pain 7 on Mar 2, 2026, 3 on Apr 10, 2026 (lower than at first).",
      },
      notes: [
        { note_id: 5, note_date: "2026-03-02", severity: 7, cause: null, side: "right" },
        { note_id: 6, note_date: "2026-04-10", severity: 3, cause: null, side: null },
      ],
      documents: [],
    },
  ],
};
const NOTE = { id: 5, text: "knee pain after running", body_part: "knee", severity: 4, note_date: "2026-03-03", score: null };

function fakePython(): JournalClient & { received: JournalRequest[]; summaryQueries: SummaryQuery[] } {
  const received: JournalRequest[] = [];
  const summaryQueries: SummaryQuery[] = [];
  return {
    received,
    summaryQueries,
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
    async summary(query) {
      summaryQueries.push(query);
      return SUMMARY;
    },
  };
}

const app = (python: JournalClient) => createApp({ journal: python });

describe("Journal API", () => {
  it("passes the filters to Python and returns the notes", async () => {
    const python = fakePython();
    const body = { filters: { body_part: "knee", min_severity: 3, date_from: "2026-03-01", date_to: "2026-03-31" } };
    const response = await request(app(python)).post("/api/journal").send(body);
    expect(response.status).toBe(200);
    expect(response.body).toEqual([NOTE]);
    expect(python.received).toEqual([body]);
  });

  it("accepts no filters and no text: the newest notes", async () => {
    const python = fakePython();
    expect((await request(app(python)).post("/api/journal").send({})).status).toBe(200);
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
    expect((await request(app(python)).post("/api/journal").send(body)).status).toBe(400);
    expect(python.received).toEqual([]);
  });

  it("returns 502 when Python is down", async () => {
    const python = fakePython();
    python.notes = async () => {
      throw new Error("connection refused");
    };
    expect((await request(app(python)).post("/api/journal").send({})).status).toBe(502);
  });

  it("lists body parts", async () => {
    expect((await request(app(fakePython())).get("/api/journal/body-parts")).body).toEqual(["ankle", "knee"]);
  });

  it("returns the timeline, and 502 when Python is down", async () => {
    const python = fakePython();
    expect((await request(app(python)).get("/api/journal/timeline")).body).toEqual([POINT]);
    python.timeline = async () => {
      throw new Error("connection refused");
    };
    expect((await request(app(python)).get("/api/journal/timeline")).status).toBe(502);
  });

  it("returns the summary and passes the date range to Python", async () => {
    const python = fakePython();
    const response = await request(app(python)).get("/api/journal/summary?date_from=2026-03-01&date_to=2026-03-31");
    expect(response.status).toBe(200);
    expect(response.body).toEqual(SUMMARY);
    expect(python.summaryQueries).toEqual([{ date_from: "2026-03-01", date_to: "2026-03-31" }]);
    expect((await request(app(python)).get("/api/journal/summary")).status).toBe(200);
    expect(python.summaryQueries[1]).toEqual({});
  });

  it.each(["date_from=15/10/2026", "date_to=2026-02-30", "date_from=2026-04-01&date_to=2026-03-01"])(
    "rejects the summary range %s with 400 and never calls Python",
    async (query) => {
      const python = fakePython();
      expect((await request(app(python)).get(`/api/journal/summary?${query}`)).status).toBe(400);
      expect(python.summaryQueries).toEqual([]);
    },
  );

  it("returns 502 when Python is down", async () => {
    const python = fakePython();
    python.summary = async () => {
      throw new Error("connection refused");
    };
    expect((await request(app(python)).get("/api/journal/summary")).status).toBe(502);
  });

  it("no longer serves Project 1's search", async () => {
    expect((await request(app(fakePython())).post("/api/search").send({ query: "knee" })).status).toBe(404);
    expect((await request(app(fakePython())).get("/api/body-parts")).status).toBe(404);
  });
});
