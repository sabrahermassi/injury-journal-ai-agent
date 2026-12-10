"""The typed tool registry: every tool the assistant can use, in one place.

Each tool has a name, a description (the model reads it to choose the tool), a Pydantic model
for its arguments, and a plain Python function that runs it. The Pydantic model is the single
source for both the JSON schema we show the model and the check on the arguments it sends back.

The model never runs anything: it only asks for a tool by name with some arguments.
Our code checks the arguments and runs the function.
"""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ask_notes.answer import MIN_SCORE, ask
from app.ask_notes.retrieve import retrieve
from app.core.env import require_env
from app.semantic_search.search import SearchFilters


class UnknownToolError(Exception):
    """The model asked for a tool that is not in the registry."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]
    run: Callable[[Any], str]  # gets the checked arguments, returns a short text result
    writes: bool = False  # True for tools that change data: they will need a confirm step


class ToolRegistry:
    """A dict from tool name to tool, plus the two things the loop needs from it."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool {tool.name!r} is already registered")
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError:
            raise UnknownToolError(f"Unknown tool {name!r}. Available: {', '.join(self.names())}") from None

    def schemas(self) -> list[dict[str, Any]]:
        """The tool list in the format Ollama's chat(tools=...) expects."""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.args_model.model_json_schema(),
                },
            }
            for tool in self._tools.values()
        ]

    def run(self, name: str, raw_args: dict[str, Any]) -> str:
        """Check the model's arguments against the tool's Pydantic model, then run the tool.

        Raises UnknownToolError or pydantic.ValidationError. Turning these into messages the
        model can read and fix comes later (step 5, error handling).
        """
        tool = self.get(name)
        args = tool.args_model.model_validate(raw_args)
        return tool.run(args)


# ---------- tool 1: calculator ----------


class CalculatorArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown argument names are an error, not ignored

    # allow_inf_nan=False: the schema only checks the type, so "inf" and "nan" would pass as floats
    a: float = Field(description="The first number", allow_inf_nan=False)
    op: Literal["+", "-", "*", "/"] = Field(description="The operation")
    b: float = Field(description="The second number", allow_inf_nan=False)


def calculate(args: CalculatorArgs) -> str:
    """Plain code does the arithmetic: models are bad at exact numbers."""
    if args.op == "+":
        result = args.a + args.b
    elif args.op == "-":
        result = args.a - args.b
    elif args.op == "*":
        result = args.a * args.b
    else:
        if args.b == 0:
            raise ValueError("Cannot divide by zero")
        result = args.a / args.b
    if not math.isfinite(result):
        # 1e308 * 10 gives inf silently in Python; never hand that to the model as an answer
        raise ValueError("Result is too large to compute")
    return format_number(result)


def format_number(value: float) -> str:
    """Keep every digit: str() of a float round-trips exactly. Whole numbers lose the ".0".

    Not f"{value:g}": that keeps only 6 significant digits (1234568 becomes "1.23457e+06").
    """
    if value.is_integer():
        return str(int(value))
    return str(value)


CALCULATOR = Tool(
    name="calculator",
    description=(
        "Do exact arithmetic on two numbers: add, subtract, multiply or divide. "
        "Use it for any calculation, for example averages or differences between severity scores. "
        "Do not use it for dates or for questions about notes."
    ),
    args_model=CalculatorArgs,
    run=calculate,
)


# ---------- tools 2 and 3: search and ask, both over the same journal (Postgres) ----------
# Notes saved in the app (POST /notes) are in Postgres, so both tools read Postgres. The Project 1
# /search endpoint and its notes.json store stay as they are, for the Project 1 page.

NOTE_PREVIEW_CHARS = 300  # enough for the model to see what a note is about
MAX_NOTES = 5
CHUNKS_TO_SEARCH = 20  # several chunks can come from one note: fetch more, keep the best one per note


class SearchNotesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=1_000, description="What to look for, in plain words")
    body_part: str | None = Field(default=None, description="Only notes about this body part, for example knee")
    min_severity: int | None = Field(default=None, ge=1, le=10, description="Only notes with at least this severity, 1 to 10")


def search_notes(args: SearchNotesArgs) -> str:
    """Filter by the note fields, rank by meaning, one line per note. The same retrieval askNotes uses."""
    filters = SearchFilters(body_part=args.body_part, min_severity=args.min_severity)
    chunks = retrieve(args.query, require_env("EMBED_MODEL"), filters, CHUNKS_TO_SEARCH)
    best_per_note = {}
    for chunk in chunks:  # best first, so the first chunk of each note is its best
        if chunk.score >= MIN_SCORE and chunk.note_id not in best_per_note:
            best_per_note[chunk.note_id] = chunk
    notes = list(best_per_note.values())[:MAX_NOTES]
    if not notes:
        return "No matching notes."
    lines = [f"Found {len(notes)} notes, best first:"]
    for number, chunk in enumerate(notes, start=1):
        severity = chunk.severity if chunk.severity is not None else "unknown"
        preview = chunk.text[:NOTE_PREVIEW_CHARS] + ("..." if len(chunk.text) > NOTE_PREVIEW_CHARS else "")
        lines.append(
            f"{number}. note {chunk.note_id}, date {chunk.note_date or 'unknown'}, "
            f"body part {chunk.body_part or 'unknown'}, severity {severity}: {preview}"
        )
    return "\n".join(lines)


SEARCH_NOTES = Tool(
    name="searchNotes",
    description=(
        "Find and list the user's injury notes about a topic, body part or severity. "
        "Use it when the user wants to see, list or find notes. "
        "Returns the matching notes with their date, body part and severity. It does not answer questions."
    ),
    args_model=SearchNotesArgs,
    run=search_notes,
)


class AskNotesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1_000, description="The user's question, in their own words")


def ask_notes(args: AskNotesArgs) -> str:
    """Project 2's Ask My Notes: input check, retrieval, answer, quote check. Same code as /ask."""
    result = ask(args.question, require_env("EMBED_MODEL"))
    if result.refused:
        return f"No checked answer: {result.answer}"
    quotes = "\n".join(f'- "{citation.quote}" (note {citation.note_id})' for citation in result.citations)
    return f"Answer: {result.answer}\nQuotes from the notes:\n{quotes}"


ASK_NOTES = Tool(
    name="askNotes",
    description=(
        "Answer a question about what the user's injury notes say, with quotes from the notes. "
        "Use it for questions like what a doctor said, what caused an injury, or whether something was recommended. "
        "Pass the user's question in their own words."
    ),
    args_model=AskNotesArgs,
    run=ask_notes,
)


def default_registry() -> ToolRegistry:
    """The registry the assistant uses. Later steps add the search, ask and database tools here."""
    registry = ToolRegistry()
    registry.register(CALCULATOR)
    registry.register(SEARCH_NOTES)
    registry.register(ASK_NOTES)
    return registry


def main() -> None:
    """Print what the model will see: uv run python -m app.assistant.tools"""
    print(json.dumps(default_registry().schemas(), indent=2))


if __name__ == "__main__":
    main()
