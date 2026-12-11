import { createApp } from "./app.js";
import { askNotesClient } from "./ask-notes/python-client.js";
import { assistantClient } from "./assistant/python-client.js";
import { journalClient } from "./journal/python-client.js";

const PORT = Number(process.env.PORT ?? 3000);

createApp({ journal: journalClient, askNotes: askNotesClient, assistant: assistantClient }).listen(PORT, () => {
  console.log(`TS API running on http://localhost:${PORT}`);
});
