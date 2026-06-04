"""SQLite persistence for replay outcomes."""

import sqlite3
from pathlib import Path
from typing import Iterable

from .replay import Outcome

SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    trace_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    ok INTEGER NOT NULL,
    status INTEGER,
    detail TEXT NOT NULL,
    PRIMARY KEY (trace_id, attempt)
)
"""

INSERT = "INSERT OR REPLACE INTO attempts VALUES (?, ?, ?, ?, ?)"


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the database and make sure the table exists."""
    conn = sqlite3.connect(str(path))
    conn.executescript(SCHEMA)
    return conn


def save(conn: sqlite3.Connection, outcomes: Iterable[Outcome]) -> int:
    """Write every outcome, replacing an earlier row for the same attempt."""
    rows = [
        (item.trace_id, item.attempt, int(item.ok), item.status, item.detail)
        for item in outcomes
    ]
    conn.executemany(INSERT, rows)
    conn.commit()
    return len(rows)


def summary(conn: sqlite3.Connection) -> dict[str, int]:
    """Count attempts and how many of them recovered."""
    row = conn.execute("SELECT COUNT(*), SUM(ok) FROM attempts").fetchone()
    total = int(row[0] or 0)
    recovered = int(row[1] or 0)
    return {"attempts": total, "recovered": recovered, "failed": total - recovered}
