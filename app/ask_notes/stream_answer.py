"""Experiment 5: show the answer while the model is still writing it.

The model's reply is one JSON object: {"found": true, "quotes": [...], "answer": "..."}. AnswerField reads
the reply piece by piece and hands back the text of "answer" as soon as it can be decoded. Nothing here
checks anything: the page shows this text as "not checked yet", and answer_from_chunks still checks every
quote on the whole reply and clears the text (reset) if the check fails.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

START = re.compile(r'"answer"\s*:\s*"')  # a quote inside a note is written \" in JSON, so this can't match it
ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
HEX = 4  # \uXXXX


@dataclass(frozen=True)
class AnswerStream:
    """Where the draft goes: text gets each new piece of the answer, reset says "that text was not the answer"."""

    text: Callable[[str], None]
    reset: Callable[[], None]


class AnswerField:
    """The text of the "answer" value in a JSON reply that is still arriving."""

    def __init__(self) -> None:
        self.buffer = ""
        self.at: int | None = None  # where the answer's text starts in the buffer, once its key has arrived
        self.done = False  # the closing quote has arrived

    def feed(self, piece: str) -> str:
        """The part of the answer that is new since the last call (an escape cut in half waits for its rest)."""
        self.buffer += piece
        if self.done:
            return ""
        if self.at is None:
            found = START.search(self.buffer)
            if found is None:
                return ""
            self.at = found.end()
        out: list[str] = []
        buffer, i = self.buffer, self.at
        while i < len(buffer):
            char = buffer[i]
            if char == '"':
                self.done = True
                i += 1
                break
            if char != "\\":
                out.append(char)
                i += 1
                continue
            if i + 1 >= len(buffer):
                break  # the escape's second character has not arrived
            if buffer[i + 1] == "u":
                if i + 2 + HEX > len(buffer):
                    break
                try:
                    code = int(buffer[i + 2:i + 2 + HEX], 16)
                except ValueError:
                    code = 0xFFFD
                if not 0xD800 <= code <= 0xDFFF:  # half of an emoji pair: not in the draft, the final answer has it
                    out.append(chr(code))
                i += 2 + HEX
                continue
            out.append(ESCAPES.get(buffer[i + 1], buffer[i + 1]))
            i += 2
        self.at = i
        return "".join(out)
