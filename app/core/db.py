import os

import psycopg
from pgvector.psycopg import register_vector

from app.core.env import require_env


# Short waits for reads on the request path (read_limits=True). A tool call that times out (agent or MCP
# server) leaves its thread running, so a query blocked on a lock must end on its own instead of holding
# a thread and a connection until the lock clears. Same limits as the read-only role (5 s) and the query log.
READ_CONNECT_TIMEOUT_S = 3  # psycopg waits 130 s by default; the statement timeout doesn't cover connecting
READ_WAIT_LIMITS = "-c statement_timeout=5000 -c lock_timeout=1000"  # milliseconds


def connect(with_vectors: bool = True, read_limits: bool = False, admin: bool = False) -> psycopg.Connection:
    """Open a connection to Postgres (DATABASE_URL in .env).

    admin=True is for setup_db and the benchmark only: it uses ADMIN_DATABASE_URL, the user that may change
    the schema and the roles. When ADMIN_DATABASE_URL is not set, DATABASE_URL does both jobs, as before.

    with_vectors=True teaches psycopg the pgvector type, so a vector column comes back as numbers.
    It needs the vector extension to exist, so setup_db connects with with_vectors=False first.
    read_limits=True: a slow query stops after 5 s, and waiting for a lock stops after 1 s.
    """
    url = (os.environ.get("ADMIN_DATABASE_URL") if admin else None) or require_env("DATABASE_URL")
    if read_limits:
        conn = psycopg.connect(url, connect_timeout=READ_CONNECT_TIMEOUT_S, options=READ_WAIT_LIMITS)
    else:
        conn = psycopg.connect(url)
    if with_vectors:
        register_vector(conn)
    return conn
