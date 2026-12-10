"""chat_with_tools with a fake Ollama client: checks what is sent, what comes back, and the token counts."""

from typing import Any

import pytest
from ollama import ChatResponse, Message

from app.core import llm, query_log

TOOLS = [{"type": "function", "function": {"name": "calculator", "description": "Do arithmetic", "parameters": {}}}]
MESSAGES = [{"role": "user", "content": "What is 6 * 7?"}]


class FakeClient:
    """Stands in for ollama.Client: records each chat() call and returns a fixed reply."""

    sent: list[dict[str, Any]] = []
    reply = Message(role="assistant", content="42")

    def __init__(self, host: str, timeout: float) -> None:
        self.host = host

    def chat(self, **kwargs: Any) -> ChatResponse:
        FakeClient.sent.append(kwargs)
        return ChatResponse(model="fake", message=FakeClient.reply, done=True, prompt_eval_count=12, eval_count=3)


@pytest.fixture
def tokens(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int | None, int | None]]:
    FakeClient.sent = []
    monkeypatch.setattr(llm, "Client", FakeClient)
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.test")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:3b")
    counted: list[tuple[int | None, int | None]] = []
    monkeypatch.setattr(query_log, "add_tokens", lambda i, o: counted.append((i, o)))
    return counted


def test_tools_are_sent_and_json_format_is_not(tokens: list[tuple[int | None, int | None]]) -> None:
    llm.chat_with_tools(MESSAGES, TOOLS)

    (sent,) = FakeClient.sent
    assert sent["tools"] == TOOLS
    assert sent["messages"] == MESSAGES
    assert sent["model"] == "qwen2.5:3b"
    assert sent["options"] == {"temperature": 0}
    assert "format" not in sent  # format="json" would stop the model from calling tools


def test_no_tools_means_tools_none_is_sent(tokens: list[tuple[int | None, int | None]]) -> None:
    llm.chat_with_tools(MESSAGES, None)
    assert FakeClient.sent[0]["tools"] is None


def test_the_whole_message_comes_back_including_tool_calls(tokens: list[tuple[int | None, int | None]]) -> None:
    FakeClient.reply = Message(
        role="assistant",
        content="",
        tool_calls=[Message.ToolCall(function=Message.ToolCall.Function(name="calculator", arguments={"a": 6}))],
    )
    try:
        message = llm.chat_with_tools(MESSAGES, TOOLS)
    finally:
        FakeClient.reply = Message(role="assistant", content="42")
    assert message.tool_calls is not None
    assert message.tool_calls[0].function.name == "calculator"


def test_tokens_are_counted(tokens: list[tuple[int | None, int | None]]) -> None:
    llm.chat_with_tools(MESSAGES, TOOLS)
    assert tokens == [(12, 3)]


def test_a_model_name_overrides_the_default(tokens: list[tuple[int | None, int | None]]) -> None:
    llm.chat_with_tools(MESSAGES, None, model="qwen2.5:7b")
    assert FakeClient.sent[0]["model"] == "qwen2.5:7b"
