"""Input checks shared by every endpoint (OWASP Input Validation Cheat Sheet).

- StrictRequest: a request with a field we don't know is rejected (422), not silently accepted.
- BodySizeLimit: a body over MAX_BODY_BYTES is refused (413) before it is read into memory,
  because a schema check after parsing comes too late if the parser already ran out of memory.
"""

import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

MAX_BODY_BYTES = 1_000_000  # the largest real request (a batch of notes for /index) is far smaller

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def too_large(max_bytes: int) -> str:
    return f"The request body is larger than {max_bytes} bytes."


class StrictRequest(BaseModel):
    """Base for request bodies: unknown fields are an error, not ignored."""

    model_config = ConfigDict(extra="forbid")


class BodySizeLimit:
    """ASGI middleware. Checks the Content-Length header first, then counts the bytes that really
    arrive, so a body sent in chunks without a Content-Length can't get past the limit either."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                over = int(declared) > self.max_bytes
            except ValueError:
                await refuse(send, 400, "The Content-Length header is not a number.")
                return
            if over:
                await refuse(send, 413, too_large(self.max_bytes))
                return

        received = 0

        async def counted() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise HTTPException(status_code=413, detail=too_large(self.max_bytes))  # FastAPI sends the 413
            return message

        await self.app(scope, counted, send)


async def refuse(send: Send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
    })
    await send({"type": "http.response.body", "body": body})
