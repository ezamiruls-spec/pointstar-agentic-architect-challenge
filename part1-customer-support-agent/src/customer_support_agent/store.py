"""SQLite-backed duplicate detection, contact history, and review queue."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .models import Email
from .triage import escalation_reasons, window_start


class SupportStore:
    """Persist inbound contacts and critical cases in one serialized transaction."""

    def __init__(self, path: Path) -> None:
        self._path = path
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS contacts (
                    message_id TEXT PRIMARY KEY,
                    sender TEXT NOT NULL,
                    received_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS contact_window
                    ON contacts(sender, received_at);
                CREATE TABLE IF NOT EXISTS human_queue (
                    processing_id TEXT PRIMARY KEY,
                    message_id TEXT NOT NULL UNIQUE REFERENCES contacts(message_id),
                    reasons TEXT NOT NULL,
                    queued_at TEXT NOT NULL
                );
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._path, timeout=5)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def record_and_triage(
        self, email: Email, processing_id: str, received_at: datetime | None = None
    ) -> tuple[str, ...] | None:
        """Return escalation reasons or None for an already accepted delivery."""
        if received_at is not None and received_at.utcoffset() is None:
            raise ValueError("The arrival time must include a timezone.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            arrival = (received_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
            timestamp = arrival.isoformat(timespec="microseconds")
            inserted = connection.execute(
                "INSERT INTO contacts VALUES (?, ?, ?) ON CONFLICT(message_id) DO NOTHING",
                (email.message_id, email.sender, timestamp),
            )
            if inserted.rowcount == 0:
                return None

            count, = connection.execute(
                "SELECT COUNT(*) FROM contacts WHERE sender = ? AND received_at BETWEEN ? AND ?",
                (email.sender, window_start(arrival).isoformat(timespec="microseconds"), timestamp),
            ).fetchone()
            reasons = escalation_reasons(email, count)
            if reasons:
                self._route(connection, processing_id, email.message_id, reasons, timestamp)
            return reasons

    @staticmethod
    def _route(
        connection: sqlite3.Connection, processing_id: str, message_id: str,
        reasons: tuple[str, ...], queued_at: str,
    ) -> None:
        connection.execute(
            "INSERT INTO human_queue VALUES (?, ?, ?, ?)",
            (processing_id, message_id, json.dumps(reasons), queued_at),
        )
