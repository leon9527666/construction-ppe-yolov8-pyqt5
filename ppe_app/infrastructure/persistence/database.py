from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS detection_events (
    id INTEGER PRIMARY KEY,
    detected_at TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    violation_types TEXT NOT NULL,
    violation_count INTEGER NOT NULL CHECK (violation_count >= 0),
    capture_path TEXT UNIQUE,
    alert_level TEXT CHECK (alert_level IN ('notice', 'warning', 'critical')),
    violation_seconds REAL NOT NULL DEFAULT 0 CHECK (violation_seconds >= 0)
);
CREATE INDEX IF NOT EXISTS detection_events_time_idx
    ON detection_events (detected_at DESC, id DESC);
CREATE TABLE IF NOT EXISTS app_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    settings TEXT NOT NULL
);
"""


class SqliteDatabase:
    """Open short-lived connections that can be used from separate threads."""

    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir).resolve()
        self.capture_dir = self.data_dir / "captures"
        self.database_path = self.data_dir / "ppe_events.sqlite3"
        self.capture_dir.mkdir(parents=True, exist_ok=True)

        with self.connection() as connection, connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("BEGIN IMMEDIATE;\n" + _SCHEMA)
            self._migrate_alert_levels(connection)

    @staticmethod
    def _migrate_alert_levels(connection: sqlite3.Connection) -> None:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(detection_events)")}
        if "alert_level" not in columns:
            connection.execute(
                "ALTER TABLE detection_events ADD COLUMN alert_level "
                "TEXT CHECK (alert_level IN ('notice', 'warning', 'critical'))"
            )
            connection.execute(
                """
                UPDATE detection_events
                SET alert_level = CASE WHEN violation_count >= 3 THEN 'warning' ELSE 'notice' END
                WHERE violation_count > 0
                """
            )
        if "violation_seconds" not in columns:
            connection.execute(
                "ALTER TABLE detection_events ADD COLUMN violation_seconds "
                "REAL NOT NULL DEFAULT 0 CHECK (violation_seconds >= 0)"
            )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS detection_events_alert_idx "
            "ON detection_events (alert_level, detected_at DESC, id DESC)"
        )

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.database_path, timeout=10)) as connection:
            connection.row_factory = sqlite3.Row
            yield connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connection() as connection, connection:
            yield connection
