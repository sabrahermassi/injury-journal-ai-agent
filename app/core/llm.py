import itertools
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from typing import Any

from ollama import ChatResponse, Client, Message

from app.core import model_call, query_log
from app.core.env import require_env


def chat(messages: list[dict[str, str]], model: str | None = None) -> str:
    client = Client(host=require_env("OLLAMA_URL"), timeout=model_call.TIMEOUT_SECONDS)
    response = model_call.call_model(
        lambda: client.chat(
            model=model or require_env("LLM_MODEL"),
            messages=messages,
            format="json",
            options={"temperature": 0},
        ),
        "language",
    )
    query_log.add_tokens(response.prompt_eval_count, response.eval_count)
    return response.message.content or ""


def chat_with_tools(
    messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None, model: str | None = None
) -> Message:
    """One model turn that may ask for tools. Returns the whole message: text and/or tool_calls.

    No format="json" here: it forces a JSON text reply, which stops the model from calling tools.
    tools=None means the model can only answer in text.
    """
    client = Client(host=require_env("OLLAMA_URL"), timeout=model_call.TIMEOUT_SECONDS)
    response = model_call.call_model(
        lambda: client.chat(
            model=model or require_env("LLM_MODEL"),
            messages=messages,
            tools=tools,
            options={"temperature": 0},
        ),
        "language",
    )
    query_log.add_tokens(response.prompt_eval_count, response.eval_count)
    return response.message


def chat_with_tools_stream(
    messages: Sequence[Mapping[str, Any]],
    tools: Sequence[Mapping[str, Any]] | None,
    on_text: Callable[[str], None],
    model: str | None = None,
) -> Message:
    """Like chat_with_tools, but calls on_text with each piece of text as the model writes it.

    Returns the whole message at the end, the same as chat_with_tools: the text and/or the tool calls.
    The pieces are not checked: the caller decides if the finished text is an answer. Connecting (up to the
    first piece) gets the timeout and one retry, like chat_stream.
    """
    client = Client(host=require_env("OLLAMA_URL"), timeout=model_call.TIMEOUT_SECONDS)

    def start() -> tuple[ChatResponse | None, Iterator[ChatResponse]]:
        stream = client.chat(
            model=model or require_env("LLM_MODEL"),
            messages=messages,
            tools=tools,
            options={"temperature": 0},
            stream=True,
        )
        return next(stream, None), stream  # next() makes the connection now, inside the retry

    first, stream = model_call.call_model(start, "language")
    text: list[str] = []
    calls: list[Message.ToolCall] = []
    try:
        for part in itertools.chain([first] if first is not None else [], stream):
            if part.done:  # the last piece carries the token counts
                query_log.add_tokens(part.prompt_eval_count, part.eval_count)
            piece = part.message.content or ""
            if piece:
                text.append(piece)
                on_text(piece)
            calls.extend(part.message.tool_calls or [])
    finally:
        close = getattr(stream, "close", None)
        if close is not None:
            close()  # closes the HTTP stream: Ollama stops generating
    return Message(role="assistant", content="".join(text), tool_calls=calls or None)


def chat_stream(messages: list[dict[str, str]], model: str | None = None) -> Generator[str, None, None]:
    """Like chat, but yields the reply piece by piece as the model writes it.

    Connecting (up to the first piece) gets the timeout and one retry. If the caller stops reading,
    closing this generator closes the HTTP stream, so Ollama stops generating.
    """
    client = Client(host=require_env("OLLAMA_URL"), timeout=model_call.TIMEOUT_SECONDS)

    def start() -> tuple[ChatResponse | None, Iterator[ChatResponse]]:
        stream = client.chat(
            model=model or require_env("LLM_MODEL"),
            messages=messages,
            format="json",
            options={"temperature": 0},
            stream=True,
        )
        return next(stream, None), stream  # next() makes the connection now, inside the retry

    first, stream = model_call.call_model(start, "language")
    try:
        for part in itertools.chain([first] if first is not None else [], stream):
            if part.done:  # the last piece carries the token counts
                query_log.add_tokens(part.prompt_eval_count, part.eval_count)
            yield part.message.content or ""
    finally:
        close = getattr(stream, "close", None)
        if close is not None:
            close()  # closes the HTTP stream: Ollama stops generating
