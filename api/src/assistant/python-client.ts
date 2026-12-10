import { readEvents } from "../ask-notes/python-client.js";
import type { AssistantRequest, ConfirmRequest } from "./schemas.js";

const PYTHON_URL = process.env.PYTHON_URL ?? "http://localhost:8000";

// Project 4: the calls the API makes to the Python agent. An interface, so tests can pass a fake.
export interface AssistantClient {
  // The trace events, as Python sends them (checked by the route).
  stream(request: AssistantRequest, signal: AbortSignal): AsyncIterable<unknown>;
  // Python's status and JSON body: the route checks both.
  confirm(request: ConfirmRequest): Promise<{ status: number; body: unknown }>;
}

export const assistantClient: AssistantClient = {
  async *stream(request, signal) {
    const response = await fetch(`${PYTHON_URL}/assistant/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal,
    });
    if (!response.ok || response.body === null) {
      throw new Error(`Python service answered ${response.status} on /assistant/stream`);
    }
    yield* readEvents(response.body);
  },
  async confirm(request) {
    const response = await fetch(`${PYTHON_URL}/assistant/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    return { status: response.status, body: await response.json() };
  },
};
