"""Project 4 step 9: askDatabase, the text-to-SQL tool. The model writes one SELECT; our code decides
whether it runs.

The model only writes text. Before anything runs:

1. Clean: one statement, no comments, it starts with SELECT or WITH.
2. Wrap: SELECT * FROM (<the model's query>) AS q LIMIT 101. Postgres only accepts a read in there,
   and the row limit can't be removed.
3. Parse: Postgres itself parses and plans it (EXPLAIN, nothing runs): the same parser that would run
   it, not a guess with regular expressions. "SELECT 1; DROP TABLE notes" can't even be wrapped. The plan
   must read only the notes table, through the journal view, and change nothing.
4. Run as a read-only user (READER_DATABASE_URL) that can read the journal view and nothing else,
   in a read-only transaction, with a time limit. If 1 to 3 ever miss something, Postgres still refuses.

The result returns the SQL with the rows, so the user can check what was counted.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import psycopg

from app.core.env import require_env

VIEW = "journal"
ALLOWED_TABLES = {"notes"}  # what the journal view reads; anything else in the plan is refused
ROW_LIMIT = 100
STATEMENT_TIMEOUT_MS = 5_000
MAX_CELL_CHARS = 200  # a long note text is cut in the result; the model needs the gist
SCHEMA = (
    f"{VIEW}(id integer, note_date date, body_part text in lowercase like 'knee', injury text, "
    "cause text, severity integer from 1 to 10, text text)"
)
STARTS_WITH_READ = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


class UnsafeQueryError(ValueError):
    """The query was refused before it ran. The message goes back to the model."""


@dataclass(frozen=True)
class QueryResult:
    sql: str
    columns: list[str]
    rows: list[tuple[Any, ...]]
    more: bool  # there were more than ROW_LIMIT rows


def clean(sql: str) -> str:
    sql = sql.strip().removesuffix(";").strip()
    if not sql:
        raise UnsafeQueryError("the query is empty")
    if ";" in sql:
        raise UnsafeQueryError("only one statement is allowed, without ';' inside")
    if "--" in sql or "/*" in sql:
        raise UnsafeQueryError("comments are not allowed")
    if not STARTS_WITH_READ.match(sql):
        raise UnsafeQueryError("only a SELECT query is allowed")
    return sql


def plan_nodes(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("Plans", []):
        yield from plan_nodes(child)


def check_plan(plan: dict[str, Any]) -> None:
    """Postgres's own plan of the query: it must change nothing and read only the allowed tables."""
    for node in plan_nodes(plan):
        if node.get("Node Type") in ("ModifyTable", "LockRows"):
            raise UnsafeQueryError("only reading is allowed")
        table = node.get("Relation Name")
        if table is not None and table not in ALLOWED_TABLES:
            raise UnsafeQueryError(f"only the {VIEW} table can be read")


def connect_reader() -> psycopg.Connection:
    """The read-only user: it can read the journal view and nothing else."""
    return psycopg.connect(require_env("READER_DATABASE_URL"))


def run_query(sql: str) -> QueryResult:
    sql = clean(sql)
    wrapped = f"SELECT * FROM ({sql}) AS q LIMIT {ROW_LIMIT + 1}"
    with connect_reader() as conn:
        conn.read_only = True  # every transaction on this connection is read-only
        try:
            conn.execute(f"SET statement_timeout = {STATEMENT_TIMEOUT_MS}")
            explained = conn.execute(f"EXPLAIN (FORMAT JSON) {wrapped}").fetchone()
            assert explained is not None
            plan = explained[0] if isinstance(explained[0], list) else json.loads(explained[0])
            check_plan(plan[0]["Plan"])
            cursor = conn.execute(wrapped)
            rows = cursor.fetchall()
        except psycopg.Error as error:  # a typo, a wrong column, a timeout: the model can fix it
            raise UnsafeQueryError(f"the database refused the query: {first_line(error)}") from None
        columns = [column.name for column in cursor.description or []]
    return QueryResult(sql, columns, rows[:ROW_LIMIT], len(rows) > ROW_LIMIT)


def first_line(error: psycopg.Error) -> str:
    return (str(error).strip().splitlines() or [type(error).__name__])[0]


def known_body_parts() -> list[str]:
    """Shown when a query finds nothing: often the model guessed 'knees' and the notes say 'knee'."""
    with connect_reader() as conn:
        conn.read_only = True
        rows = conn.execute(
            f"SELECT DISTINCT body_part FROM {VIEW} WHERE body_part IS NOT NULL ORDER BY 1 LIMIT 30"
        ).fetchall()
    return [row[0] for row in rows]


def cell(value: Any) -> str:
    text = "null" if value is None else str(value)
    return text[:MAX_CELL_CHARS] + ("..." if len(text) > MAX_CELL_CHARS else "")


def format_result(result: QueryResult) -> str:
    lines = [f"SQL: {result.sql}"]
    if not result.rows:
        lines.append("No rows.")
        parts = known_body_parts()
        if parts:
            lines.append(f"The body_part values in the notes are: {', '.join(parts)}.")
        return "\n".join(lines)
    count = f"{len(result.rows)} row{'' if len(result.rows) == 1 else 's'}"
    lines.append(f"{count} (first {ROW_LIMIT} only, there are more):" if result.more else f"{count}:")
    lines.append(" | ".join(result.columns))
    lines.extend(" | ".join(cell(value) for value in row) for row in result.rows)
    return "\n".join(lines)
