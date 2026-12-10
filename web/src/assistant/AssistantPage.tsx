import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  decideWrite,
  InvalidQuestionError,
  MAX_QUESTION_LENGTH,
  streamTrace,
  type CheckEvent,
  type DoneEvent,
  type ModelCallEvent,
  type RouteEvent,
  type ToolEvent,
  type TraceEvent,
} from "./api";
import "./AssistantPage.css";

type Step = ModelCallEvent | ToolEvent | CheckEvent | RouteEvent;

type Turn = {
  question: string;
  steps: Step[]; // the live trace, in order
  done: DoneEvent | null;
  error: string;
  decision: string; // what Confirm or Cancel answered
  deciding: boolean; // a Confirm or Cancel is on its way: the buttons are disabled
  decided: boolean; // saved, cancelled or left pending: no more buttons
};

const STOP_LABELS: Record<DoneEvent["stop_reason"], string> = {
  answered: "answered",
  needs_confirmation: "waiting for your confirm",
  needs_clarification: "waiting for your answer: type it below",
  max_steps: "stopped: step limit",
  time_budget: "stopped: time limit",
  empty_reply: "stopped: empty reply",
  failed_check: "stopped: the answer failed the checks",
};

// Project 4: chat with the agent and watch each step it takes, live.
export default function AssistantPage() {
  const [conversationId] = useState(() => crypto.randomUUID()); // memory lives on the server, per id
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [running, setRunning] = useState(false);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  function update(index: number, change: Partial<Turn> | ((turn: Turn) => Partial<Turn>)) {
    setTurns((all) =>
      all.map((turn, i) => (i === index ? { ...turn, ...(typeof change === "function" ? change(turn) : change) } : turn)),
    );
  }

  function handleEvent(index: number, event: TraceEvent) {
    if (event.type === "model_call" || event.type === "tool" || event.type === "check" || event.type === "route") update(index, (turn) => ({ steps: [...turn.steps, event] }));
    if (event.type === "done") update(index, { done: event });
    if (event.type === "error") update(index, { error: event.message });
  }

  async function ask(text: string) {
    const index = turns.length;
    const current = new AbortController();
    controller.current = current;
    setTurns((all) => [
      ...all,
      { question: text, steps: [], done: null, error: "", decision: "", deciding: false, decided: false },
    ]);
    setQuestion("");
    setRunning(true);
    let finished = false;
    try {
      await streamTrace(
        conversationId,
        text,
        (event) => {
          if (event.type === "done" || event.type === "error") finished = true;
          handleEvent(index, event);
        },
        current.signal,
      );
      if (!finished) update(index, { error: "Connection lost." });
    } catch (error) {
      if (current.signal.aborted) return;
      update(index, {
        error:
          error instanceof InvalidQuestionError
            ? "The question was rejected. Check it isn't empty or longer than 2000 characters."
            : "Connection lost.",
      });
    } finally {
      if (controller.current === current) setRunning(false);
    }
  }

  async function decide(index: number, key: string, decision: "confirm" | "cancel") {
    update(index, { deciding: true, error: "" }); // disabled at once: a double click sends nothing twice
    try {
      const result = await decideWrite(conversationId, key, decision);
      update(index, { decision: result.message, decided: result.outcome !== "still_running" });
    } catch (error) {
      // Nothing was saved and the server kept the key: Confirm again retries it, never twice.
      update(index, { error: error instanceof Error ? error.message : "Saving failed. Try again." });
    } finally {
      update(index, { deciding: false });
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (text && text.length <= MAX_QUESTION_LENGTH && !running) void ask(text);
  }

  return (
    <main>
      <h1>Assistant</h1>
      <p className="subtitle">
        Ask anything about your journal. Each step the agent takes shows up below as it happens.
      </p>

      {turns.map((turn, index) => (
        <section key={index} className="turn">
          <p className="question">
            <b>You:</b> {turn.question}
          </p>

          <ol className="trace">
            {turn.steps.map((step, stepIndex) => (
              <TraceRow key={stepIndex} step={step} />
            ))}
            {!turn.done && !turn.error && <li className="thinking">Thinking…</li>}
          </ol>

          {turn.done && (
            <>
              <p className="totals">
                <b>{STOP_LABELS[turn.done.stop_reason]}</b> · {turn.done.model_calls} LLM{" "}
                {turn.done.model_calls === 1 ? "call" : "calls"} · {turn.done.seconds.toFixed(1)} s ·{" "}
                {turn.steps.filter((step) => step.type === "tool").length} tool steps
              </p>
              <div className="answer">
                <p>{turn.done.answer}</p>
                {turn.done.pending && !turn.decided && (
                  <div className="confirm-row">
                    <button
                      type="button"
                      disabled={turn.deciding}
                      onClick={() => void decide(index, turn.done!.pending!.key, "confirm")}
                    >
                      Confirm
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      disabled={turn.deciding}
                      onClick={() => void decide(index, turn.done!.pending!.key, "cancel")}
                    >
                      Cancel
                    </button>
                  </div>
                )}
                {turn.decision && <p className="decision">{turn.decision}</p>}
              </div>
            </>
          )}
          {turn.error && <p className="error">{turn.error}</p>}
        </section>
      ))}

      <form onSubmit={handleSubmit} className="search-row">
        <input
          type="search"
          placeholder="e.g. what is 17 times 4? or: did my knee hurt last week?"
          value={question}
          maxLength={MAX_QUESTION_LENGTH}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button type="submit" disabled={!question.trim() || running}>
          Ask
        </button>
      </form>
    </main>
  );
}

function TraceRow({ step }: { step: Step }) {
  if (step.type === "route") {
    const to = step.route === "agent" ? "sent to the agent" : `ran ${step.route} directly, no LLM call`;
    return (
      <li className="step route">
        <span className="kind">router</span> {to} ({step.reason})
        <span className="time">{step.seconds.toFixed(2)} s</span>
      </li>
    );
  }
  if (step.type === "model_call") {
    const chose = step.tools.length ? `chose ${step.tools.join(", ")}` : "wrote the answer";
    return (
      <li className="step model">
        <span className="kind">LLM call {step.n}</span> {chose}
        <span className="time">{step.seconds.toFixed(2)} s</span>
      </li>
    );
  }
  if (step.type === "check") {
    const passed = step.problems.length === 0;
    return (
      <li className={`step check status-${passed ? "ran" : "error"}`}>
        <span className="kind">check {step.round}</span> {passed ? "passed" : "failed"}
        {!passed && (
          <ul className="problems">
            {step.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        )}
      </li>
    );
  }
  return (
    <li className={`step tool status-${step.status}`}>
      <span className="kind">{step.tool}</span>
      {step.status !== "ran" && <span className="badge">{step.status.replace("_", " ")}</span>}
      <span className="time">{step.seconds.toFixed(2)} s</span>
      <div className="io">
        <span className="label">args</span>
        <code>{JSON.stringify(step.arguments)}</code>
      </div>
      <details className="io">
        <summary>result</summary>
        <pre>{step.result}</pre>
      </details>
    </li>
  );
}
