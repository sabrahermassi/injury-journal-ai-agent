"""Project 4 step 6a: conversation memory, a recent window plus a rolling summary.

The model has no memory: every call sends the whole conversation. Sending everything forever makes
each call slower and eventually too long, so:

- The last RECENT_MESSAGES messages (3 exchanges) are kept word for word.
- Older messages are folded into a short summary by the model, updated as the conversation grows.

The agent gets: rules, then the summary (if any), then the recent messages, then the new question.
Only questions and final answers are kept: the tool calls of a turn are not carried over.
Memory lives in this process only. It is never logged or written to disk (saving facts is step 6b).
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from ollama import Message

from app.core import llm

logger = logging.getLogger(__name__)

RECENT_MESSAGES = 6  # 3 exchanges of question + answer
MAX_SUMMARY_CHARS = 800
SUMMARY_PREFIX = "Summary of the earlier conversation (older messages are not shown): "
SUMMARY_PROMPT = (
    "You keep a short running summary of a conversation between a user and their injury journal assistant. "
    "You get the summary so far and some older messages. Return the updated summary only, at most 120 words. "
    "First keep every fact the user stated about themselves, in their own words (name, body parts, sides, "
    "dates, severities, causes, treatments). Then, briefly, what was asked and answered. "
    "Do not add anything that is not in the messages."
)

ChatFn = Callable[[Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]] | None], Message]
SummarizeFn = Callable[[str, list[dict[str, str]]], str]


def summarize_with_model(summary: str, old: list[dict[str, str]], chat: ChatFn | None = None) -> str:
    """Fold older messages into the summary with one model call (no tools)."""
    chat = chat or llm.chat_with_tools
    transcript = "\n".join(f"{message['role']}: {message['content']}" for message in old)
    messages = [
        {"role": "system", "content": SUMMARY_PROMPT},
        {"role": "user", "content": f"Summary so far:\n{summary or '(none)'}\n\nOlder messages:\n{transcript}"},
    ]
    text = (chat(messages, None).content or "").strip()
    if not text:
        raise ValueError("the model returned an empty summary")
    return text[:MAX_SUMMARY_CHARS]


class Memory:
    def __init__(self, summarize: SummarizeFn | None = None, window: int = RECENT_MESSAGES) -> None:
        self.summarize = summarize or summarize_with_model
        self.window = window
        self.summary = ""
        self.recent: list[dict[str, str]] = []

    def context(self) -> list[dict[str, str]]:
        """The messages that go between the rules and the new question."""
        summary = [{"role": "system", "content": SUMMARY_PREFIX + self.summary}] if self.summary else []
        return summary + list(self.recent)

    def add(self, question: str, answer: str) -> None:
        """Remember one exchange. If the window is full, fold the oldest messages into the summary."""
        self.recent += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
        if len(self.recent) <= self.window:
            return
        old, self.recent = self.recent[: -self.window], self.recent[-self.window :]
        try:
            self.summary = self.summarize(self.summary, old)
        except Exception as error:  # the chat goes on; only the oldest messages are lost
            logger.warning("summary update failed (%s): dropped %d old messages", type(error).__name__, len(old))
