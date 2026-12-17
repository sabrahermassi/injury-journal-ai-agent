import { afterEach, describe, expect, it, vi } from "vitest";
import { AgentEvent } from "../src/agent/schemas.js";
import { documentsClient, FieldTooLong, UploadRefused } from "../src/documents/python-client.js";
import type { DocumentFieldsRequest } from "../src/documents/schemas.js";

afterEach(() => vi.unstubAllGlobals());

const FIELDS: DocumentFieldsRequest = { doc_date: null, doctor: null, clinic: "x", diagnosis: null, medications: null, follow_ups: null,
  body_part: null, doc_type: null };
const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const stub = (response: Response) => vi.stubGlobal("fetch", vi.fn(async () => response));

describe("the Python client for documents", () => {
  it("sends one form with the file's name and bytes, and a time limit", async () => {
    const fetchMock = vi.fn(async (_url: string, _init: RequestInit) => reply(200, {
      document: { id: 1, title: "a.pdf", page_count: 1, doc_date: null, doctor: null, clinic: null, diagnosis: null,
        medications: null, follow_ups: null, body_part: null, doc_type: null },
      created: true,
      chunks: 2,
      blank_pages: [2],
    }));
    vi.stubGlobal("fetch", fetchMock);
    await documentsClient.upload("knee.pdf", new Uint8Array([37, 80, 68, 70, 45]));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/documents$/);
    expect(init.method).toBe("POST");
    expect(init.signal).toBeInstanceOf(AbortSignal);
    const sent = [...(init.body as FormData).entries()];
    expect(sent).toHaveLength(1);
    const [field, file] = sent[0] as [string, File];
    expect(field).toBe("file");
    expect(file.name).toBe("knee.pdf");
    expect(new Uint8Array(await file.arrayBuffer())).toEqual(new Uint8Array([37, 80, 68, 70, 45]));
  });

  it("turns a known coded refusal into UploadRefused", async () => {
    stub(reply(422, { detail: { code: "no_text", message: "No text." } }));
    const error = await documentsClient.upload("a.pdf", new Uint8Array([37])).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(UploadRefused);
    expect(error).toMatchObject({ code: "no_text", refusal: "No text." });
  });

  it.each([
    ["an unknown code", { detail: { code: "made_up", message: "x" } }],
    ["a body of another shape", { error: "x" }],
    ["a list of problems (FastAPI's 422)", { detail: [{ msg: "bad" }] }],
    ["a message that is too long", { detail: { code: "no_text", message: "x".repeat(501) } }],
  ])("does not pass on %s: it is a plain failure", async (_name, body) => {
    stub(reply(422, body));
    const error = await documentsClient.upload("a.pdf", new Uint8Array([37])).catch((e: unknown) => e);
    expect(error).not.toBeInstanceOf(UploadRefused);
    expect(error).toBeInstanceOf(Error);
  });

  it("turns Python's too_long refusal of a field into FieldTooLong", async () => {
    stub(reply(422, { detail: { code: "too_long", message: "The clinic is longer than 200 characters. Shorten it." } }));
    const error = await documentsClient.fixFields(3, FIELDS).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(FieldTooLong);
    expect(error).toMatchObject({ message: "The clinic is longer than 200 characters. Shorten it." });
  });

  it("rejects an answer that is not the document shape", async () => {
    stub(reply(200, { documents: [{ id: 1 }] }));
    await expect(documentsClient.list()).rejects.toThrow();
  });

  it("says 'document' or 'file' for the two kinds of 404", async () => {
    stub(reply(404, { detail: "Document not found." }));
    expect(await documentsClient.file(1)).toEqual({ missing: "document" });
    stub(reply(404, { detail: "The file is missing. Upload it again." }));
    expect(await documentsClient.file(1)).toEqual({ missing: "file" });
  });
});

describe("the agent's done event carries both kinds of citation", () => {
  const done = (citations: unknown[]) => ({
    type: "done",
    answer: "a",
    stop_reason: "answered",
    model_calls: 1,
    seconds: 1,
    pending: null,
    citations,
  });

  it("accepts a note citation and a PDF citation in one list", () => {
    const note = { note_id: 5, chunk_id: 9, start: 0, end: 4, quote: "knee" };
    const document = { document_id: 3, chunk_id: 12, page: 2, section_title: null, title: "knee.pdf", doc_date: "2024-03-12", quote: "strain" };
    const event = AgentEvent.parse(done([note, document]));
    expect(event.type === "done" && event.citations).toEqual([note, document]);
  });

  it("rejects a citation with neither id", () => {
    expect(AgentEvent.safeParse(done([{ chunk_id: 1, quote: "x" }])).success).toBe(false);
  });
});
