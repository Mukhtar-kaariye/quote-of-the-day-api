"""SQLite database helper for the Quote-of-the-Day API."""

import hashlib
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

# Read database path from environment variable (never hardcoded in logic).
DEFAULT_DB_PATH = "data/quotes.db"

STARTER_QUOTES = [
    ("Simplicity is the soul of efficiency.", "Austin Freeman", "system"),
    ("Programs must be written for people to read.", "Harold Abelson", "system"),
    ("First, solve the problem. Then, write the code.", "John Johnson", "system"),
]


def get_db_path() -> str:
    """Return the configured SQLite database file path."""
    return os.getenv("DATABASE_PATH", DEFAULT_DB_PATH)


def get_connection() -> sqlite3.Connection:
    """Open a connection to SQLite and return rows as dict-like objects."""
    db_path = get_db_path()
    # Create the parent folder (e.g. "data/") if it doesn't exist yet.
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the quotes table if missing and seed starter quotes once."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                author TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO quotes (text, author, created_by) VALUES (?, ?, ?)",
                STARTER_QUOTES,
            )
        conn.commit()


def get_random_quote() -> dict[str, Any] | None:
    """Return one random quote, or None if the table is empty."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, text, author, created_by, created_at FROM quotes ORDER BY RANDOM() LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


def get_daily_quote(today: date | None = None) -> dict[str, Any] | None:
    """Return a consistent quote for the given calendar day."""
    target_date = (today or date.today()).isoformat()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, text, author, created_by, created_at FROM quotes ORDER BY id ASC"
        ).fetchall()
    if not rows:
        return None
    # Hash today's date so everyone gets the same quote all day long.
    digest = hashlib.sha256(target_date.encode("utf-8")).hexdigest()
    index = int(digest, 16) % len(rows)
    return dict(rows[index])


def list_quotes() -> list[dict[str, Any]]:
    """Return all quotes ordered from oldest to newest."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, text, author, created_by, created_at FROM quotes ORDER BY id ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def add_quote(text: str, author: str, created_by: str) -> dict[str, Any]:
    """Insert a new quote and return the saved row."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO quotes (text, author, created_by) VALUES (?, ?, ?)",
            (text.strip(), author.strip(), created_by),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, text, author, created_by, created_at FROM quotes WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return dict(row)


def delete_quote(quote_id: int) -> bool:
    """Delete a quote by id. Return True if a row was deleted."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM quotes WHERE id = ?", (quote_id,))
        conn.commit()
        return cursor.rowcount > 0


def check_db() -> bool:
    """Verify the SQLite database responds to a simple query."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False
