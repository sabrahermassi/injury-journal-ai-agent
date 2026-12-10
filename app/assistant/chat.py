"""Chat with the agent in the terminal, with memory. Output stays in your terminal; nothing is logged.

    uv run --env-file .env python -m app.assistant.chat

Type a question and press Enter. /memory shows what it remembers. An empty line quits.
"""

import time
from collections.abc import Callable

from app.assistant.agent import AgentResult, run_agent
from app.assistant.memory import Memory

Ask = Callable[[str, Memory], AgentResult]


def ask(question: str, memory: Memory) -> AgentResult:
    return run_agent(question, history=memory.context())


def chat_once(question: str, memory: Memory, ask_fn: Ask = ask) -> AgentResult:
    """One turn: answer with the memory, then remember the exchange."""
    result = ask_fn(question, memory)
    memory.add(question, result.answer)
    return result


def describe(memory: Memory) -> str:
    words = len(memory.summary.split())
    return f"memory: {len(memory.recent)} recent, {len(memory.said_earlier)} earlier lines, summary {words} words"


def main(read: Callable[[str], str] = input, ask_fn: Ask = ask) -> None:
    memory = Memory()
    print("Ask about your injury journal. /memory shows what I remember. Empty line to quit.")
    while True:
        question = read("\nYou: ").strip()
        if not question:
            return
        if question == "/memory":
            lines = [f"  - {line}" for line in memory.said_earlier] or ["  (none yet)"]
            print("You said earlier:", *lines, sep="\n")
            print(f"Summary: {memory.summary or '(none yet)'}")
            print(f"Recent messages: {len(memory.recent)}")
            continue
        started = time.monotonic()
        result = chat_once(question, memory, ask_fn)
        tools = ", ".join(step.tool for step in result.steps) or "none"
        print(f"Assistant: {result.answer}")
        print(f"[{result.stop_reason}, tools: {tools}, {time.monotonic() - started:.1f}s | {describe(memory)}]")


if __name__ == "__main__":
    main()
