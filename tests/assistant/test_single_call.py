"""Step 2 with a fake model: no Ollama needed. Each test lists the replies the fake model gives."""

from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from ollama import Message

from app.assistant.single_call import SYSTEM_PROMPT, ask_once
from app.assistant.tools import UnknownToolError


class FakeModel:
    """Returns the given replies in order and records what it was sent."""

    def __init__(self, *replies: Message) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[dict[str, Any]], Sequence[Mapping[str, Any]] | None]] = []

    def __call__(self, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None) -> Message:
        self.calls.append(([dict(m) for m in messages], tools))  # a copy: the list grows later
        return self.replies.pop(0)


def tool_call(name: str, **arguments: Any) -> Message:
    return Message(
        role="assistant",
        content="",
        tool_calls=[Message.ToolCall(function=Message.ToolCall.Function(name=name, arguments=arguments))],
    )


def text(content: str) -> Message:
    return Message(role="assistant", content=content)


def test_model_calls_the_calculator_then_answers() -> None:
    model = FakeModel(tool_call("calculator", a=1234567, op="+", b=1), text("The sum is 1234568."))
    result = ask_once("What is 1234567 + 1?", chat=model)

    assert result.answer == "The sum is 1234568."
    assert result.tool_calls == 1
    assert [m["role"] for m in result.messages] == ["system", "user", "assistant", "tool", "assistant"]
    assert result.messages[3] == {"role": "tool", "tool_name": "calculator", "content": "1234568"}


def test_first_call_offers_tools_and_second_call_does_not() -> None:
    model = FakeModel(tool_call("calculator", a=6, op="*", b=7), text("42."))
    ask_once("6 times 7?", chat=model)

    (first_messages, first_tools), (second_messages, second_tools) = model.calls
    assert first_tools is not None and first_tools[0]["function"]["name"] == "calculator"
    assert second_tools is None  # forces a text answer: only one round in step 2
    assert second_messages[-1]["role"] == "tool"  # the model sees the tool result


def test_no_tool_needed_means_one_model_call() -> None:
    model = FakeModel(text("Hello! How can I help?"))
    result = ask_once("Hi", chat=model)

    assert result.answer == "Hello! How can I help?"
    assert result.tool_calls == 0
    assert len(model.calls) == 1


def test_system_prompt_and_question_come_first() -> None:
    model = FakeModel(text("ok"))
    result = ask_once("Hi", chat=model)
    assert result.messages[:2] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Hi"},
    ]


def test_two_tool_calls_in_one_reply_both_run() -> None:
    reply = Message(
        role="assistant",
        content="",
        tool_calls=[
            Message.ToolCall(function=Message.ToolCall.Function(name="calculator", arguments={"a": 1, "op": "+", "b": 2})),
            Message.ToolCall(function=Message.ToolCall.Function(name="calculator", arguments={"a": 3, "op": "*", "b": 4})),
        ],
    )
    result = ask_once("1+2 and 3*4?", chat=FakeModel(reply, text("3 and 12.")))
    assert [m["content"] for m in result.messages if m["role"] == "tool"] == ["3", "12"]
    assert result.tool_calls == 2


def test_unknown_tool_still_raises_until_step_5() -> None:
    with pytest.raises(UnknownToolError):
        ask_once("Delete my notes", chat=FakeModel(tool_call("delete_notes")))
