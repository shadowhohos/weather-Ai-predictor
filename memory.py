"""Local SQLite memory for chat history and learned conversation preferences."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator


_MEMORY_LOCK = threading.RLock()


class ConversationMemory:
    """Persist chat turns, preferences, common locations, and response feedback."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    location TEXT
                );
                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS location_usage (
                    name TEXT PRIMARY KEY COLLATE NOCASE,
                    uses INTEGER NOT NULL DEFAULT 0,
                    last_used TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
                    rating INTEGER NOT NULL CHECK (rating IN (-1, 1)),
                    created_at TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _MEMORY_LOCK:
            connection = sqlite3.connect(self.path, timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            try:
                with connection:
                    yield connection
            finally:
                connection.close()

    def record_turn(
        self,
        user_text: str,
        assistant_text: str,
        language: str,
        unit: str,
        location: str | None = None,
    ) -> int:
        """Store both sides of a turn and update automatically learned preferences."""
        if language not in {"en", "ar"}:
            raise ValueError("language must be 'en' or 'ar'")
        if unit not in {"C", "F"}:
            raise ValueError("unit must be 'C' or 'F'")
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO messages(role, content, created_at, location) VALUES (?, ?, ?, ?)",
                ("user", user_text, timestamp, location),
            )
            assistant = connection.execute(
                "INSERT INTO messages(role, content, created_at, location) VALUES (?, ?, ?, ?)",
                ("assistant", assistant_text, timestamp, location),
            )
            connection.executemany(
                """
                INSERT INTO preferences(key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (("language", language, timestamp), ("unit", unit, timestamp)),
            )
            if location:
                connection.execute(
                    """
                    INSERT INTO location_usage(name, uses, last_used) VALUES (?, 1, ?)
                    ON CONFLICT(name) DO UPDATE SET uses = uses + 1, last_used = excluded.last_used
                    """,
                    (location, timestamp),
                )
            return int(assistant.lastrowid)

    def set_preference(self, key: str, value: str) -> None:
        """Save a small explicit or automatically inferred chat preference."""
        allowed = {"language", "unit", "home_location"}
        if key not in allowed:
            raise ValueError(f"unsupported preference: {key}")
        if key == "language" and value not in {"en", "ar"}:
            raise ValueError("language must be 'en' or 'ar'")
        if key == "unit" and value not in {"C", "F"}:
            raise ValueError("unit must be 'C' or 'F'")
        value = value.strip()
        if not value:
            raise ValueError("preference value cannot be empty")
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO preferences(key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, datetime.now(timezone.utc).isoformat()),
            )

    def preference(self, key: str) -> str | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT value FROM preferences WHERE key = ?", (key,)
            ).fetchone()
        return str(row["value"]) if row else None

    def preferred_location(self, default: str = "Alexandria") -> str:
        return (
            self.preference("home_location")
            or self.latest_location()
            or default
        )

    def latest_location(self) -> str | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT name FROM location_usage ORDER BY last_used DESC LIMIT 1"
            ).fetchone()
        return str(row["name"]) if row else None

    def history(self, limit: int = 80) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("history limit must be between 1 and 500")
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT m.id, m.role, m.content, m.created_at, m.location, f.rating
                FROM messages AS m
                LEFT JOIN feedback AS f ON f.message_id = m.id
                ORDER BY m.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def record_feedback(self, message_id: int, rating: int) -> None:
        if rating not in {-1, 1}:
            raise ValueError("rating must be -1 or 1")
        with self._connection() as connection:
            row = connection.execute(
                "SELECT role FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
            if row is None or row["role"] != "assistant":
                raise ValueError("feedback must refer to an assistant reply")
            connection.execute(
                """
                INSERT INTO feedback(message_id, rating, created_at) VALUES (?, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET rating = excluded.rating, created_at = excluded.created_at
                """,
                (message_id, rating, datetime.now(timezone.utc).isoformat()),
            )

    def clear_history(self) -> None:
        """Clear chat transcripts and ratings without forgetting preferences."""
        with self._connection() as connection:
            connection.execute("DELETE FROM feedback")
            connection.execute("DELETE FROM messages")

    def summary(self, default_location: str = "Alexandria") -> dict[str, Any]:
        with self._connection() as connection:
            user_turns = connection.execute(
                "SELECT COUNT(*) FROM messages WHERE role = 'user'"
            ).fetchone()[0]
            feedback = connection.execute(
                "SELECT rating, COUNT(*) AS count FROM feedback GROUP BY rating"
            ).fetchall()
            most_used = connection.execute(
                "SELECT name FROM location_usage ORDER BY uses DESC, last_used DESC LIMIT 1"
            ).fetchone()
        ratings = {int(row["rating"]): int(row["count"]) for row in feedback}
        return {
            "turns": int(user_turns),
            "preferred_location": self.preferred_location(default_location),
            "most_used_location": str(most_used["name"]) if most_used else default_location,
            "language": self.preference("language") or "en",
            "unit": self.preference("unit") or "C",
            "positive_feedback": ratings.get(1, 0),
            "negative_feedback": ratings.get(-1, 0),
        }
