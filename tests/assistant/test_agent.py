"""Step 3, the agent loop, with a fake model and a fake clock: no Ollama, no waiting."""

import time
from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from ollama import Message
from pydantic import BaseModel

from app.assistant.agent import EMPTY_NUDGE, GAVE_UP, MAX_STEPS, SYSTEM_PROMPT, run_agent
from app.assistant.tools import Tool, ToolRegistry, UnknownToolError, default_registry


class FakeModel:
    """Returns the given replies in order and records what it was sent."""

    def __init__(self, *replies: Message) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[dict[str, Any]], Sequence[Mapping[str, Any]] | None]] = []

    def __call__(self, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None) -> Message:
        self.calls.append(([dict(m) for m in messages], tools))
        return self.replies.pop(0)


class FakeClock:
    """Time only moves when a test says so."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def tool_call(name: str, **arguments: Any) -> Message:
    return Message(
        role="assistant",
        content="",
        tool_calls=[Message.ToolCall(function=Message.ToolCall.Function(name=name, arguments=arguments))],
    )


def text(content: str) -> Message:
    return Message(role="assistant", content=content)


def test_no_tool_needed_means_one_model_call() -> None:
    model = FakeModel(text("Hello! How can I help?"))
    result = run_agent("Hi", chat=model)

    assert result.answer == "Hello! How can I help?"
    assert result.stop_reason == "answered"
    assert result.model_calls == 1
    assert result.steps == []
    assert result.messages[:2] == [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "Hi"}]


def test_two_tools_one_after_the_other() -> None:
    """(12 + 30) * 2: the second call uses the first result. Step 2 could not do this."""
    model = FakeModel(
        tool_call("calculator", a=12, op="+", b=30),
        tool_call("calculator", a=42, op="*", b=2),
        text("(12 + 30) * 2 is 84."),
    )
    result = run_agent("What is (12 + 30) * 2?", chat=model)

    assert result.answer == "(12 + 30) * 2 is 84."
    assert result.stop_reason == "answered"
    assert result.model_calls == 3
    assert [(s.result, s.status) for s in result.steps] == [("42", "ran"), ("84", "ran")]
    assert [m["role"] for m in result.messages] == ["system", "user", "assistant", "tool", "assistant", "tool", "assistant"]


def test_tools_are_offered_on_every_model_call() -> None:
    model = FakeModel(tool_call("calculator", a=1, op="+", b=1), text("2."))
    run_agent("1+1?", chat=model)
    assert all(tools is not None and tools[0]["function"]["name"] == "calculator" for _, tools in model.calls)


def test_max_steps_stops_a_model_that_never_answers() -> None:
    model = FakeModel(*[tool_call("calculator", a=i, op="+", b=1) for i in range(MAX_STEPS + 5)])
    result = run_agent("Count forever", chat=model)

    assert result.stop_reason == "max_steps"
    assert result.answer == GAVE_UP
    assert result.model_calls == MAX_STEPS
    assert len(model.calls) == MAX_STEPS  # no call after the limit


def test_time_budget_stops_before_the_next_model_call() -> None:
    clock = FakeClock()
    model = FakeModel(*[tool_call("calculator", a=i, op="+", b=1) for i in range(5)])

    def chat_25s(messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None) -> Message:
        clock.now += 25
        return model(messages, tools)

    result = run_agent("go", chat=chat_25s, time_budget=60, clock=clock)
    # calls start at 0 s, 25 s and 50 s; the next would start at 75 s, over the 60 s budget
    assert (result.stop_reason, result.model_calls) == ("time_budget", 3)


class SleepArgs(BaseModel):
    seconds: float


def sleep_registry() -> ToolRegistry:
    registry = default_registry()

    def sleep(args: SleepArgs) -> str:
        time.sleep(args.seconds)
        return "woke up"

    registry.register(Tool(name="sleep", description="Wait.", args_model=SleepArgs, run=sleep))
    return registry


def test_a_slow_tool_times_out_and_the_model_carries_on() -> None:
    model = FakeModel(tool_call("sleep", seconds=0.5), text("The tool was too slow."))
    result = run_agent("Wait", registry=sleep_registry(), chat=model, tool_timeout=0.05)

    (step,) = result.steps
    assert step.status == "timed_out"
    assert "timed out" in step.result
    assert result.stop_reason == "answered"
    assert model.calls[1][0][-1]["role"] == "tool"  # the model saw the timeout message


def test_a_fast_tool_is_not_cut_off() -> None:
    model = FakeModel(tool_call("sleep", seconds=0), text("Done."))
    result = run_agent("Wait", registry=sleep_registry(), chat=model, tool_timeout=5)
    assert result.steps[0].status == "ran"
    assert result.steps[0].result == "woke up"


def test_a_repeated_call_is_not_run_again() -> None:
    runs: list[float] = []

    class AddArgs(BaseModel):
        a: float

    def count(args: AddArgs) -> str:
        runs.append(args.a)
        return "1"

    registry = ToolRegistry()
    registry.register(Tool(name="count", description="Count.", args_model=AddArgs, run=count))
    model = FakeModel(tool_call("count", a=5), tool_call("count", a=5), text("It is 1."))

    result = run_agent("Count", registry=registry, chat=model)

    assert runs == [5]  # the tool ran once
    assert [s.status for s in result.steps] == ["ran", "repeated"]
    assert "already called count" in result.steps[1].result
    assert "1" in result.steps[1].result


def test_same_arguments_in_another_order_count_as_a_repeat() -> None:
    model = FakeModel(
        tool_call("calculator", a=2, op="+", b=3),
        Message(
            role="assistant",
            content="",
            tool_calls=[
                Message.ToolCall(function=Message.ToolCall.Function(name="calculator", arguments={"b": 3, "op": "+", "a": 2}))
            ],
        ),
        text("5."),
    )
    result = run_agent("2+3", chat=model)
    assert [s.status for s in result.steps] == ["ran", "repeated"]


def test_an_empty_reply_is_not_an_answer_and_the_model_is_asked_again() -> None:
    """Seen with qwen2.5:3b: no text and no tool call. Before this fix it ended as an empty answer."""
    model = FakeModel(text(""), tool_call("calculator", a=12, op="+", b=30), text("It is 42."))
    result = run_agent("What is 12 + 30?", chat=model)

    assert result.answer == "It is 42."
    assert result.stop_reason == "answered"
    assert result.model_calls == 3
    assert {"role": "user", "content": EMPTY_NUDGE} in result.messages


@pytest.mark.parametrize("empty", ["", "   \n"])
def test_two_empty_replies_stop_the_loop(empty: str) -> None:
    model = FakeModel(text(empty), text(empty), text("never reached"))
    result = run_agent("What is 12 + 30?", chat=model)

    assert result.stop_reason == "empty_reply"
    assert result.answer == GAVE_UP
    assert result.model_calls == 2
    assert result.messages.count({"role": "user", "content": EMPTY_NUDGE}) == 1  # asked once only


def test_other_tool_errors_still_raise_until_step_5() -> None:
    with pytest.raises(UnknownToolError):
        run_agent("Delete my notes", chat=FakeModel(tool_call("delete_notes")))
