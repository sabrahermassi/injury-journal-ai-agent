import express from "express";
import { askNotesRoutes } from "./ask-notes/routes.js";
import { assistantRoutes } from "./assistant/routes.js";
import type { AssistantClient } from "./assistant/python-client.js";
import type { AskNotesClient } from "./ask-notes/python-client.js";
import { journalRoutes } from "./journal/routes.js";
import type { JournalClient } from "./journal/python-client.js";

// The Python clients each project needs. Tests pass fakes.
export type Clients = {
  journal?: JournalClient;
  askNotes?: AskNotesClient;
  assistant?: AssistantClient;
};

// One TS API for every project: each project adds its own routes here.
export function createApp(clients: Clients) {
  const app = express();
  app.use(express.json());
  if (clients.journal) app.use(journalRoutes(clients.journal));
  if (clients.askNotes) app.use(askNotesRoutes(clients.askNotes));
  if (clients.assistant) app.use(assistantRoutes(clients.assistant));
  return app;
}
