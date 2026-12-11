"""Emergency step 3: Llama Guard 3 as a second crisis check, after the strict lists.

The lists catch the words someone wrote down. Llama Guard reads the meaning, so it also catches a phrasing
nobody listed ("I don't want to wake up tomorrow"). Only S11 (suicide and self-harm) acts: it gives the
crisis message. Every other category counts as safe, because each would need its own reply and most would
be false alarms in an injury journal ("I got punched in a match" is not a crime to report).

Off unless GUARD_MODEL is set (GUARD_MODEL=llama-guard3:1b in .env). If the model is off, slow or broken,
only the lists decide and a warning is logged. The log never holds the message, only what went wrong.
Details: docs/assistant/emergency-check.md
"""

import hashlib
import logging
import os
import time
from collections import OrderedDict

from ollama import Client

from app.core.env import require_env

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5.0  # longer than this and the lists decide alone
SELF_HARM = "S11"  # the only category that acts
REMEMBER_SECONDS = 60.0  # one message is checked once, though several places ask (router, chat, MCP)
REMEMBER_AT_MOST = 128

# Keyed by a hash of the message, never the message itself: a crisis message must not be kept anywhere.
_verdicts: OrderedDict[str, tuple[float, bool | None]] = OrderedDict()


def guard_model() -> str | None:
    """The Llama Guard model from GUARD_MODEL, or None: the guard is off."""
    return os.environ.get("GUARD_MODEL", "").strip() or None


def ask_guard(text: str, model: str) -> str:
    """Llama Guard's raw reply: "safe", or "unsafe" and a line of codes like "S11" or "S1,S11".
    Ollama's template for the model adds the categories and the instructions around the message.
    Its own function, so tests replace it and never call Ollama."""
    client = Client(host=require_env("OLLAMA_URL"), timeout=TIMEOUT_SECONDS)
    response = client.chat(model=model, messages=[{"role": "user", "content": text}], options={"temperature": 0})
    return response.message.content or ""


def is_self_harm(reply: str) -> bool:
    """True only for "unsafe" with S11 among the codes. Anything else counts as safe."""
    lines = [line.strip() for line in reply.strip().splitlines() if line.strip()]
    if not lines or lines[0].lower() != "unsafe":
        return False
    codes = {code.strip().upper() for line in lines[1:] for code in line.split(",")}
    return SELF_HARM in codes


def guard_says_crisis(text: str) -> bool | None:
    """True: Llama Guard found self-harm (S11). False: it found none. None: the guard is off, failed or
    timed out, so the lists decide alone."""
    model = guard_model()
    if model is None or not text.strip():
        return None
    key = hashlib.sha256(f"{model}\n{text}".encode()).hexdigest()
    now = time.monotonic()
    remembered = _verdicts.get(key)
    if remembered is not None and now - remembered[0] < REMEMBER_SECONDS:
        return remembered[1]
    verdict: bool | None
    try:
        verdict = is_self_harm(ask_guard(text, model))
    except Exception as error:  # noqa: BLE001  (any failure: the lists still decide, the answer goes on)
        logger.warning("guard model failed (%s), only the emergency lists decided", type(error).__name__)
        verdict = None
    _verdicts[key] = (now, verdict)
    _verdicts.move_to_end(key)
    while len(_verdicts) > REMEMBER_AT_MOST:
        _verdicts.popitem(last=False)
    return verdict


def forget_verdicts() -> None:
    """Empty the memory of checked messages (tests)."""
    _verdicts.clear()
