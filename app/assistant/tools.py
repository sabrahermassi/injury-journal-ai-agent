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


def default_registry() -> ToolRegistry:
    """The registry the assistant uses. Later steps add the search, ask and database tools here."""
    registry = ToolRegistry()
    registry.register(CALCULATOR)
    return registry


def main() -> None:
    """Print what the model will see: uv run python -m app.assistant.tools"""
    print(json.dumps(default_registry().schemas(), indent=2))


if __name__ == "__main__":
    main()
