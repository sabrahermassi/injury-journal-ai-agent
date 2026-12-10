import request from "supertest";
import { describe, expect, it } from "vitest";
import { createApp } from "../src/app.js";
import type { SemanticSearchClient } from "../src/semantic-search/python-client.js";
import type { SearchRequest } from "../src/semantic-search/schemas.js";

const RESULT = {
  id: "abc",
  text: "knee pain after running",
  fields: {
    injury: "knee pain",
    body_part: "knee",
    severity: 5,
    cause: "running",
    date: null,
  },
  score: 0.71,
};

function fakePython(): SemanticSearchClient & { received: SearchRequest[] } {
  const received: SearchRequest[] = [];
  return {
    received,
    async search(searchRequest) {
      received.push(searchRequest);
      return [RESULT];
    },
    async bodyParts() {
      return ["ankle", "knee"];
    },
  };
}

describe("TS API", () => {
  it("passes a valid search to Python and returns the results", async () => {
    const python = fakePython();
    const body = {
      query: "running injury",
      filters: { body_part: "knee", min_severity: 3 },
    };

    const response = await request(createApp({ semanticSearch: python }))
      .post("/api/search")
      .send(body);

    expect(response.status).toBe(200);
    expect(response.body).toEqual([RESULT]);
    expect(python.received).toEqual([body]);
  });

  it("rejects an empty query with 400 and never calls Python", async () => {
    const python = fakePython();
    const response = await request(createApp({ semanticSearch: python }))
      .post("/api/search")
      .send({ query: "  " });
    expect(response.status).toBe(400);
    expect(python.received).toEqual([]);
  });

  it.each([
    { query: "x".repeat(1001) },
    { query: "knee", filters: { body_part: "x".repeat(101) } },
  ])("rejects input over Python's limits with 400, not a 502 later", async (body) => {
    const python = fakePython();
    const response = await request(createApp({ semanticSearch: python }))
      .post("/api/search")
      .send(body);
    expect(response.status).toBe(400);
    expect(python.received).toEqual([]);
  });

  it("rejects a badly formatted date", async () => {
    const response = await request(createApp({ semanticSearch: fakePython() }))
      .post("/api/search")
      .send({ query: "knee", filters: { date_from: "15/10/2026" } });
    expect(response.status).toBe(400);
  });

  it("rejects an impossible calendar date with 400 and never calls Python", async () => {
    const python = fakePython();
    const response = await request(createApp({ semanticSearch: python }))
      .post("/api/search")
      .send({ query: "knee", filters: { date_from: "2026-02-30" } });
    expect(response.status).toBe(400);
    expect(python.received).toEqual([]);
  });

  it("accepts a real date such as 2026-02-28", async () => {
    const response = await request(createApp({ semanticSearch: fakePython() }))
      .post("/api/search")
      .send({ query: "knee", filters: { date_from: "2026-02-28" } });
    expect(response.status).toBe(200);
  });

  it("returns 502 when Python is down", async () => {
    const python = fakePython();
    python.search = async () => {
      throw new Error("connection refused");
    };
    const response = await request(createApp({ semanticSearch: python }))
      .post("/api/search")
      .send({ query: "knee" });
    expect(response.status).toBe(502);
  });

  it("lists body parts", async () => {
    const response = await request(createApp({ semanticSearch: fakePython() })).get(
      "/api/body-parts",
    );
    expect(response.body).toEqual(["ankle", "knee"]);
  });
});
