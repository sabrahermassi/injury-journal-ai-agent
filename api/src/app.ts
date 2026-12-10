import express from "express";
import { askNotesRoutes } from "./ask-notes/routes.js";
import { assistantRoutes } from "./assistant/routes.js";
import type { AssistantClient } from "./assistant/python-client.js";
import type { AskNotesClient } from "./ask-notes/python-client.js";
import { semanticSearchRoutes } from "./semantic-search/routes.js";
import type { SemanticSearchClient } from "./semantic-search/python-client.js";

// The Python clients each project needs. Tests pass fakes.
export type Clients = {
  semanticSearch: SemanticSearchClient;
  askNotes?: AskNotesClient;
  assistant?: AssistantClient;
};

// One TS API for every project: each project adds its own routes here.
export function createApp(clients: Clients) {
  const app = express();
  app.use(express.json());
  app.use(semanticSearchRoutes(clients.semanticSearch));
  if (clients.askNotes) app.use(askNotesRoutes(clients.askNotes));
  if (clients.assistant) app.use(assistantRoutes(clients.assistant));
  return app;
}
