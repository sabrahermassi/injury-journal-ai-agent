"""Project 4 step 2: one question, at most one round of tool calls, then a text answer.

1. Send the question and the tool schemas.
2. If the model asks for tools, our code checks the arguments and runs them (the registry does both).
3. Send the results back WITHOUT tools, so the model has to answer in text.

There is no loop yet: that is step 3. Tool errors are not caught yet: that is step 5.
"""

import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ollama import Message

from app.assistant.tools import ToolRegistry, default_registry
from app.core import llm

SYSTEM_PROMPT = (
    "You are a helpful assistant. Use the calculator tool for any arithmetic, "
    "even simple sums. Never do the arithmetic yourself. Answer in one short sentence."
)

ChatFn = Callable[[Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]] | None], Message]


@dataclass
class SingleCallResult:
    answer: str
    messages: list[dict[str, Any]]  # every message in order, exactly as sent to or received from the model
    tool_calls: int


def as_dict(message: Message) -> dict[str, Any]:
    """The model's reply as a plain dict, without empty fields, so it can be sent back and printed."""
    return message.model_dump(exclude_none=True)


def ask_once(question: str, registry: ToolRegistry | None = None, chat: ChatFn | None = None) -> SingleCallResult:
    registry = registry or default_registry()
    chat = chat or llm.chat_with_tools
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    first = chat(messages, registry.schemas())
    messages.append(as_dict(first))
    calls = first.tool_calls or []
    if not calls:
        return SingleCallResult(answer=first.content or "", messages=messages, tool_calls=0)

    for call in calls:
        result = registry.run(call.function.name, dict(call.function.arguments))
        messages.append({"role": "tool", "tool_name": call.function.name, "content": result})

    final = chat(messages, None)  # no tools: the model must answer in text now
    messages.append(as_dict(final))
    return SingleCallResult(answer=final.content or "", messages=messages, tool_calls=len(calls))


def main() -> None:
    """Prints every raw message to your terminal only (no log file):
    uv run --env-file .env python -m app.assistant.single_call "What is 1234567 + 1?"
    """
    if len(sys.argv) != 2:
        sys.exit('Usage: python -m app.assistant.single_call "your question"')
    result = ask_once(sys.argv[1])
    for number, message in enumerate(result.messages, start=1):
        print(f"--- message {number}: {message['role']} ---")
        print(json.dumps(message, indent=2, default=str))
    print(f"\nTool calls: {result.tool_calls}")
    print(f"Answer: {result.answer}")


if __name__ == "__main__":
    main()
