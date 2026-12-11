import { Router } from "express";
import { JournalRequest } from "./schemas.js";
import type { JournalClient } from "./python-client.js";

// Project 4.1 routes: /api/journal, /api/journal/body-parts and /api/journal/timeline. They replace Project 1's /api/search
// and /api/body-parts, which read the old JSON file instead of the Postgres notes.
export function journalRoutes(python: JournalClient): Router {
  const router = Router();

  router.get("/api/journal/body-parts", async (_req, res) => {
    try {
      res.json(await python.bodyParts());
    } catch (error) {
      console.error(error);
      res.status(502).json({ error: "The journal service is not available." });
    }
  });

  router.get("/api/journal/timeline", async (_req, res) => {
    try {
      res.json(await python.timeline());
    } catch (error) {
      console.error(error);
      res.status(502).json({ error: "The journal service is not available." });
    }
  });

  router.post("/api/journal", async (req, res) => {
    const parsed = JournalRequest.safeParse(req.body);
    if (!parsed.success) {
      res
        .status(400)
        .json({ error: "Invalid filters.", issues: parsed.error.issues });
      return;
    }
    try {
      res.json(await python.notes(parsed.data));
    } catch (error) {
      console.error(error);
      res.status(502).json({ error: "The journal service is not available." });
    }
  });

  return router;
}
