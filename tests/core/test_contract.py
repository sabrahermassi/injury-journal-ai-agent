"""api/tests/python-requests.json must match the Python request models, or the TS contract test
checks Zod against an old copy."""

from app.core.contract import CONTRACT_PATH, as_text


def test_the_contract_file_is_up_to_date() -> None:
    assert CONTRACT_PATH.read_text(encoding="utf-8") == as_text(), (
        "A request model changed. Run: uv run python -m app.core.contract"
    )
