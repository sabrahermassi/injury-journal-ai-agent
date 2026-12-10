"""The request bodies the TypeScript API forwards to Python, as JSON Schema.

api/tests/python-contract.test.ts reads api/tests/python-requests.json and checks each Zod schema
against it: every field Zod lets through exists in Python (extra fields are a 422 here), and Zod's
limits are the same or stricter, so a bad input is a 400 at the TS edge, never a 422 that becomes a 502.

After changing a request model, update the file:
    uv run python -m app.core.contract
"""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.ask_notes.router import RetrieveRequest
from app.assistant.router import AssistantRequest, ConfirmRequest
from app.semantic_search.router import SearchRequest

CONTRACT_PATH = Path(__file__).resolve().parents[2] / "api" / "tests" / "python-requests.json"

# Zod schema name in api/src -> the Python model of the endpoint it is forwarded to.
FORWARDED: dict[str, type[BaseModel]] = {
    "SearchRequest": SearchRequest,  # POST /api/search -> /search
    "AskRequest": RetrieveRequest,  # POST /api/ask/stream -> /ask/stream
    "AssistantRequest": AssistantRequest,  # POST /api/assistant/stream -> /assistant/stream
    "ConfirmRequest": ConfirmRequest,  # POST /api/assistant/confirm -> /assistant/confirm
}


def contract() -> dict[str, Any]:
    return {name: model.model_json_schema() for name, model in FORWARDED.items()}


def as_text() -> str:
    return json.dumps(contract(), indent=2, sort_keys=True) + "\n"


def main() -> None:
    CONTRACT_PATH.write_text(as_text(), encoding="utf-8")
    print(f"Wrote {CONTRACT_PATH}")


if __name__ == "__main__":
    main()
