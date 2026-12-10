import pytest
from pydantic import BaseModel, ValidationError

from app.assistant.tools import CALCULATOR, Tool, ToolRegistry, UnknownToolError, default_registry


def test_default_registry_has_the_three_tools() -> None:
    assert default_registry().names() == ["askNotes", "calculator", "searchNotes"]


def test_schema_is_in_the_format_ollama_expects() -> None:
    (schema,) = [s for s in default_registry().schemas() if s["function"]["name"] == "calculator"]
    assert schema["type"] == "function"
    function = schema["function"]
    assert function["name"] == "calculator"
    assert "arithmetic" in function["description"]
    params = function["parameters"]
    assert params["type"] == "object"
    assert set(params["required"]) == {"a", "op", "b"}
    assert params["properties"]["op"]["enum"] == ["+", "-", "*", "/"]


@pytest.mark.parametrize(
    ("a", "op", "b", "expected"),
    [
        (6, "+", 2, "8"),
        (6, "-", 2, "4"),
        (6, "*", 2, "12"),
        (7, "/", 2, "3.5"),
        (1234567, "+", 1, "1234568"),  # large number keeps every digit, no "1.23457e+06"
        (10, "/", 3, "3.3333333333333335"),  # non-terminating division keeps full precision
        (0.1, "+", 0.2, "0.30000000000000004"),  # the honest float answer, not rounded
        (-6, "*", 0, "0"),  # whole result has no ".0" and no "-0"
    ],
)
def test_calculator_does_exact_arithmetic(a: float, op: str, b: float, expected: str) -> None:
    assert default_registry().run("calculator", {"a": a, "op": op, "b": b}) == expected


def test_numbers_sent_as_text_are_converted() -> None:
    # small models often send "6" instead of 6; Pydantic converts it
    assert default_registry().run("calculator", {"a": "6", "op": "+", "b": "2"}) == "8"


def test_divide_by_zero_is_a_clear_error() -> None:
    with pytest.raises(ValueError, match="divide by zero"):
        default_registry().run("calculator", {"a": 1, "op": "/", "b": 0})


@pytest.mark.parametrize("bad_number", ["inf", "-inf", "nan", float("inf"), float("nan")])
def test_non_finite_numbers_are_rejected(bad_number: object) -> None:
    with pytest.raises(ValidationError):
        default_registry().run("calculator", {"a": bad_number, "op": "+", "b": 1})


def test_overflow_is_a_clear_error_not_inf() -> None:
    with pytest.raises(ValueError, match="too large"):
        default_registry().run("calculator", {"a": 1e308, "op": "*", "b": 10})


@pytest.mark.parametrize(
    "bad_args",
    [
        {"a": 1, "op": "^", "b": 2},  # operation not allowed
        {"a": 1, "op": "+"},  # missing argument
        {"a": "six", "op": "+", "b": 2},  # not a number
        {"a": 1, "op": "+", "b": 2, "c": 3},  # unknown argument
    ],
)
def test_bad_arguments_are_rejected_before_the_tool_runs(bad_args: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        default_registry().run("calculator", bad_args)


def test_unknown_tool_names_the_available_tools() -> None:
    with pytest.raises(UnknownToolError, match="calculator"):
        default_registry().run("delete_everything", {})


def test_the_same_name_cannot_be_registered_twice() -> None:
    registry = ToolRegistry()
    registry.register(CALCULATOR)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(CALCULATOR)


def test_any_tool_can_be_registered() -> None:
    class EchoArgs(BaseModel):
        text: str

    registry = ToolRegistry()
    registry.register(Tool("echo", "Repeat the text.", EchoArgs, lambda args: args.text))
    assert registry.run("echo", {"text": "hi"}) == "hi"
    assert CALCULATOR.writes is False
