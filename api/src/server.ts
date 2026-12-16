import { createApp } from "./app.js";
import { askNotesClient } from "./ask-notes/python-client.js";
import { agentClient } from "./agent/python-client.js";
import { documentsClient } from "./documents/python-client.js";
import { HOST, PORT } from "./config.js";
import { journalClient } from "./journal/python-client.js";

createApp({ journal: journalClient, askNotes: askNotesClient, agent: agentClient, documents: documentsClient }).listen(PORT, HOST, () => {
  console.log(`TS API running on http://${HOST}:${PORT}`);
});
