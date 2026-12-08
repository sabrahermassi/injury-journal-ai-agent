"""Per-feature summary of the query log: how slow, how costly and how often each AI feature fails.

Real questions only (eval rows are left out). Needs Postgres.
Run: uv run --env-file .env python -m app.core.query_log_report --days 7
"""

import argparse
from dataclasses import dataclass

from app.core.db import connect

SUMMARY = """
SELECT feature,
       count(*)                                                       AS requests,
       round(avg(total_ms))                                           AS avg_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms)) AS p95_ms,
       max(total_ms)                                                  AS max_ms,
       round(avg(input_tokens + output_tokens))                       AS tokens_per_request,
       avg((outcome = 'refused')::int)                                AS refused_rate,
       avg((outcome = 'not_found')::int)                              AS not_found_rate,
       avg((outcome IN ('error', 'timeout'))::int)                    AS error_rate
FROM query_log
WHERE run_id IS NULL
  AND created_at >= now() - make_interval(days => %(days)s)
GROUP BY feature
ORDER BY feature
"""


@dataclass(frozen=True)
class FeatureSummary:
    feature: str
    requests: int
    avg_ms: float | None
    p95_ms: float | None
    max_ms: int | None
    tokens_per_request: float | None
    refused_rate: float | None  # None: no request of this feature has an outcome (all left early)
    not_found_rate: float | None
    error_rate: float | None


def rate(value: object) -> float | None:
    """A rate from SQL. NULL means not measured (no outcome to count), which is not the same as 0%."""
    return None if value is None else float(value)  # type: ignore[arg-type]


def summarize(days: int = 7) -> list[FeatureSummary]:
    """One summary per feature over the last `days` days."""
    with connect(with_vectors=False) as conn:
        rows = conn.execute(SUMMARY, {"days": days}).fetchall()
    return [
        FeatureSummary(
            feature=row[0], requests=row[1],
            avg_ms=None if row[2] is None else float(row[2]),
            p95_ms=None if row[3] is None else float(row[3]),
            max_ms=row[4],
            tokens_per_request=None if row[5] is None else float(row[5]),
            refused_rate=rate(row[6]), not_found_rate=rate(row[7]), error_rate=rate(row[8]),
        )
        for row in rows
    ]


def format_table(summaries: list[FeatureSummary]) -> str:
    """A plain text table, one line per feature."""

    def num(value: float | int | None) -> str:
        return "-" if value is None else f"{value:.0f}"

    def pct(value: float | None) -> str:
        return "-" if value is None else f"{value:.0%}"

    lines = [
        f"{'feature':<10} {'requests':>8} {'avg ms':>8} {'p95 ms':>8} {'max ms':>8} {'tokens':>7}"
        f" {'refused':>8} {'not found':>10} {'errors':>7}"
    ]
    for s in summaries:
        lines.append(
            f"{s.feature:<10} {s.requests:>8} {num(s.avg_ms):>8} {num(s.p95_ms):>8} {num(s.max_ms):>8}"
            f" {num(s.tokens_per_request):>7} {pct(s.refused_rate):>8} {pct(s.not_found_rate):>10} {pct(s.error_rate):>7}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Per-feature summary of the query log.")
    parser.add_argument("--days", type=int, default=7, help="how many days back (default 7)")
    args = parser.parse_args()
    summaries = summarize(args.days)
    print(format_table(summaries) if summaries else f"No questions logged in the last {args.days} days.")


if __name__ == "__main__":
    main()
