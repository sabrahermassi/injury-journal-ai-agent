import { Router } from "express";
import type { AskNotesClient } from "./python-client.js";

// Project 2 route: /api/notes/:id, one full note for a citation. /api/ask/stream is gone since
// Project 4.1: questions go through the assistant.
export function askNotesRoutes(python: AskNotesClient): Router {
  const router = Router();

  router.get("/api/notes/:id", async (req, res) => {
    const id = Number(req.params.id);
    if (!Number.isInteger(id) || id < 1) {
      res.status(400).json({ error: "Invalid note id." });
      return;
    }
    try {
      const note = await python.note(id);
      if (note === null) {
        res.status(404).json({ error: "Note not found." });
        return;
      }
      res.json(note);
    } catch (error) {
      console.error(error);
      res.status(502).json({ error: "The notes service is not available." });
    }
  });

  return router;
}
