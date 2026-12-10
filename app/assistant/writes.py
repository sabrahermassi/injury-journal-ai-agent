"""Project 4 step 7: run a write the user confirmed, exactly once per idempotency key.

The agent never writes. It stops with a PendingWrite that carries a key made by our code. When the
user says yes, confirm_write runs it. The same key sent again (a double click, a retry after a
timeout, two requests at the same moment) never runs the tool a second time:

1. Claim the key: INSERT a "running" row. The primary key (user_id, idempotency_key) lets only one
   request insert it; Postgres makes a second request at the same moment wait, then see the row.
2. Only the request that claimed the key runs the tool, then stores the short result as "done".
3. Any other request with that key gets the stored result back, or "still running".

If the tool fails, the claim is deleted, so trying again with the same key really tries again.
A claim left "running" by a crashed process is taken over after STALE_AFTER_SECONDS.
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from typing import Literal

from app.assistant.agent import PendingWrite
from app.assistant.tools import ToolRegistry, default_registry
from app.core.db import connect

logger = logging.getLogger(__name__)

STALE_AFTER_SECONDS = 300  # longer than any write takes (addNote: extraction plus embedding)
STILL_RUNNING = "This save is still running. Try again in a moment; it will not be saved twice."

Outcome = Literal["ran", "replayed", "still_running"]


class KeyReusedError(ValueError):
    """The same idempotency key came with a different request: refuse it, never guess."""


@dataclass(frozen=True)
class WriteResult:
    message: str
    outcome: Outcome  # ran: this call did the write; replayed: an earlier call did; still_running: one is


def fingerprint(pending: PendingWrite) -> str:
    """The same tool and arguments give the same hash. Stored instead of the arguments (no note text)."""
    payload = json.dumps({"tool": pending.tool, "arguments": pending.arguments}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def claim(pending: PendingWrite, user_id: str, args_hash: str) -> bool:
    """True if this request now owns the key: it inserted the row, or took over a stale one."""
    with connect(with_vectors=False) as conn:  # commits on exit, so other requests see the claim
        row = conn.execute(
            "INSERT INTO write_requests (user_id, idempotency_key, tool, args_hash, status)"
            " VALUES (%s, %s, %s, %s, 'running')"
            " ON CONFLICT (user_id, idempotency_key) DO UPDATE SET started_at = now()"
            " WHERE write_requests.status = 'running' AND write_requests.args_hash = EXCLUDED.args_hash"
            " AND write_requests.started_at < now() - make_interval(secs => %s)"
            " RETURNING 1",
            (user_id, pending.key, pending.tool, args_hash, STALE_AFTER_SECONDS),
        ).fetchone()
    return row is not None


def earlier_result(pending: PendingWrite, user_id: str, args_hash: str) -> WriteResult:
    """Another request owns the key: return what it stored, or say it is still running."""
    with connect(with_vectors=False) as conn:
        row = conn.execute(
            "SELECT args_hash, status, result FROM write_requests WHERE user_id = %s AND idempotency_key = %s",
            (user_id, pending.key),
        ).fetchone()
    if row is None:  # the owner failed and released the key between our two queries
        return WriteResult(STILL_RUNNING, "still_running")
    stored_hash, status, result = row
    if stored_hash != args_hash:
        raise KeyReusedError("this idempotency key was already used for a different request")
    if status == "done":
        return WriteResult(result, "replayed")
    return WriteResult(STILL_RUNNING, "still_running")


def confirm_write(pending: PendingWrite, registry: ToolRegistry | None = None, user_id: str = "demo") -> WriteResult:
    """Run the confirmed write once per key. Raises the tool's error if the write fails."""
    registry = registry or default_registry()
    if not registry.get(pending.tool).writes:
        raise ValueError(f"{pending.tool} does not write; it needs no confirmation")
    args_hash = fingerprint(pending)
    if not claim(pending, user_id, args_hash):
        return earlier_result(pending, user_id, args_hash)
    try:
        message = registry.run_confirmed(pending.tool, pending.arguments)
    except Exception as error:
        with connect(with_vectors=False) as conn:  # release the key, so a retry runs the write again
            conn.execute(
                "DELETE FROM write_requests WHERE user_id = %s AND idempotency_key = %s AND status = 'running'",
                (user_id, pending.key),
            )
        logger.warning("write %s failed (%s), key released", pending.tool, type(error).__name__)
        raise
    with connect(with_vectors=False) as conn:
        conn.execute(
            "UPDATE write_requests SET status = 'done', result = %s, finished_at = now()"
            " WHERE user_id = %s AND idempotency_key = %s",
            (message, user_id, pending.key),
        )
    logger.info("write %s done", pending.tool)
    return WriteResult(message, "ran")
