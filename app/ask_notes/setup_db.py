import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from app.core.db import connect

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
QUERY_LOG_PATH = Path(__file__).parents[1] / "core" / "query_log.sql"  # Project 3: one row per question
WRITE_REQUESTS_PATH = Path(__file__).parents[1] / "assistant" / "write_requests.sql"  # Project 4: confirmed writes
MEMORY_FACTS_PATH = Path(__file__).parents[1] / "assistant" / "memory_facts.sql"  # Project 4: long-term facts
JOURNAL_VIEW_PATH = Path(__file__).parents[1] / "assistant" / "journal_view.sql"  # Project 4: what askDatabase reads


def setup_db() -> None:
    """Create the vector extension, the tables, the indexes and the read-only user. Safe to run again."""
    with connect(with_vectors=False) as conn:
        for path in (SCHEMA_PATH, QUERY_LOG_PATH, WRITE_REQUESTS_PATH, MEMORY_FACTS_PATH, JOURNAL_VIEW_PATH):
            conn.execute(path.read_text(encoding="utf-8"))  # our own trusted files, never user input
        setup_reader(conn)


def setup_reader(conn: psycopg.Connection) -> str | None:
    """The read-only user askDatabase runs as (step 9), from READER_DATABASE_URL in .env.

    It can log in and read the journal view. Nothing else: no table, no write, and every transaction
    is read-only with a time limit. Returns its name, or None when READER_DATABASE_URL is not set.
    """
    url = os.environ.get("READER_DATABASE_URL")
    if not url:
        return None
    info = conninfo_to_dict(url)
    user, password = info.get("user"), info.get("password")
    if not user or not password:
        raise ValueError("READER_DATABASE_URL needs a user name and a password")
    current = conn.execute("SELECT current_user").fetchone()
    if current is not None and current[0] == user:
        raise ValueError("READER_DATABASE_URL must use its own user, not the one in DATABASE_URL")
    role = conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = %s", (str(user),)).fetchone()
    if role is not None and role[0]:
        raise ValueError(f"{user} is a superuser: the read-only user must be a new, plain user")
    name = sql.Identifier(str(user))
    action = sql.SQL("ALTER" if role else "CREATE")
    conn.execute(sql.SQL("{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
        action, name, sql.Literal(str(password))))
    conn.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(name))
    conn.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = '5s'").format(name))
    conn.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(name))
    conn.execute(sql.SQL("GRANT SELECT ON journal TO {}").format(name))
    check_reader_isolated(conn, str(user))
    return str(user)


def check_reader_isolated(conn: psycopg.Connection, user: str) -> None:
    """The REVOKE above only removes grants made to the reader itself. Access it gets from a role it
    belongs to, or from PUBLIC, would remain: check what it can really reach, and refuse to go on."""
    reachable = conn.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v', 'm', 'p', 'f')"
        " AND (has_table_privilege(%(user)s, c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE')"
        "      OR (c.relname <> 'journal' AND has_table_privilege(%(user)s, c.oid, 'SELECT')))"
        " ORDER BY 1",
        {"user": user},
    ).fetchall()
    if reachable:
        names = ", ".join(row[0] for row in reachable)
        raise ValueError(
            f"{user} can still reach {names}. It must only read the journal view: remove its other grants, "
            "its role memberships and any grant to PUBLIC, then run setup_db again."
        )


def main() -> None:
    setup_db()
    print("Database ready: tables notes, chunks, query_log, write_requests and memory_facts, view journal.")
    if not os.environ.get("READER_DATABASE_URL"):
        print("READER_DATABASE_URL is not set: no read-only user, so askDatabase can't run (step 9).")


if __name__ == "__main__":
    main()
