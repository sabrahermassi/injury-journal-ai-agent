import { Router, type Response } from "express";
import { AssistantEvent, AssistantRequest, ConfirmRequest, ConfirmResult, PythonError } from "./schemas.js";
import type { AssistantClient } from "./python-client.js";

function send(res: Response, event: AssistantEvent): void {
  res.write(`data: ${JSON.stringify(event)}\n\n`);
}

// Project 4 routes: /api/assistant/stream (the live trace) and /api/assistant/confirm.
export function assistantRoutes(python: AssistantClient): Router {
  const router = Router();

  router.post("/api/assistant/stream", async (req, res) => {
    const parsed = AssistantRequest.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: "Invalid question.", issues: parsed.error.issues });
      return;
    }
    const controller = new AbortController();
    res.on("close", () => controller.abort());

    res.writeHead(200, {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      Connection: "keep-alive",
    });
    try {
      for await (const raw of python.stream(parsed.data, controller.signal)) {
        const event = AssistantEvent.safeParse(raw); // check every event from Python
        if (!event.success) {
          send(res, { type: "error", message: "The AI service sent something unexpected." });
          break;
        }
        send(res, event.data);
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        console.error(error);
        send(res, { type: "error", message: "Connection to the AI service was lost." });
      }
    }
    res.end();
  });

  router.post("/api/assistant/confirm", async (req, res) => {
    const parsed = ConfirmRequest.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: "Invalid confirmation.", issues: parsed.error.issues });
      return;
    }
    try {
      const answer = await python.confirm(parsed.data);
      if (answer.status === 200) {
        const result = ConfirmResult.safeParse(answer.body);
        if (result.success) {
          res.json(result.data);
          return;
        }
      } else if (answer.status === 404 || answer.status === 503) {
        // 404: nothing pending with this key. 503: the save failed; Confirm again retries the same key.
        const detail = PythonError.safeParse(answer.body);
        res.status(answer.status).json({ error: detail.success ? detail.data.detail : "Saving failed. Try again." });
        return;
      }
      res.status(502).json({ error: "The AI service sent something unexpected." });
    } catch (error) {
      console.error(error);
      res.status(502).json({ error: "The AI service is not available." });
    }
  });

  return router;
}
