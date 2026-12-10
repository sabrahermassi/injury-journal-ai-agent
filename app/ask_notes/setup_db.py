from pathlib import Path

from app.core.db import connect

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
QUERY_LOG_PATH = Path(__file__).parents[1] / "core" / "query_log.sql"  # Project 3: one row per question
WRITE_REQUESTS_PATH = Path(__file__).parents[1] / "assistant" / "write_requests.sql"  # Project 4: confirmed writes
MEMORY_FACTS_PATH = Path(__file__).parents[1] / "assistant" / "memory_facts.sql"  # Project 4: long-term facts


def setup_db() -> None:
    """Create the vector extension, the tables and the indexes. Safe to run again."""
    with connect(with_vectors=False) as conn:
        for path in (SCHEMA_PATH, QUERY_LOG_PATH, WRITE_REQUESTS_PATH, MEMORY_FACTS_PATH):
            conn.execute(path.read_text(encoding="utf-8"))  # our own trusted files, never user input


def main() -> None:
    setup_db()
    print("Database ready: tables notes, chunks, query_log, write_requests and memory_facts.")


if __name__ == "__main__":
    main()
