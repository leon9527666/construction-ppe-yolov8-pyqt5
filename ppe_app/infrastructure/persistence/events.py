from __future__ import annotations

import json
import math
from collections.abc import Callable
from contextlib import suppress
from datetime import date, datetime, time
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from ppe_app.domain.models import AlertLevel, EventRecord

from .database import SqliteDatabase

if TYPE_CHECKING:
    import numpy as np

    from ppe_app.domain.models import DetectionResult


class SqliteEventRepository:
    def __init__(self, database: SqliteDatabase, image_writer: Callable[[Path, np.ndarray], None]):
        self._database = database
        self._write_image = image_writer

    def record(
        self,
        source_type: str,
        source_name: str,
        result: DetectionResult,
        *,
        alert_level: AlertLevel = AlertLevel.NOTICE,
        violation_seconds: float = 0.0,
    ) -> EventRecord:
        if result.violation_count < 1 or not result.violation_types:
            raise ValueError("A recorded warning requires a violation.")
        alert_level = AlertLevel(alert_level)
        if not math.isfinite(violation_seconds) or violation_seconds < 0:
            raise ValueError("Violation duration must be finite and nonnegative.")

        detected_at = _local_timestamp()
        capture_path = self._database.capture_dir / f"{uuid4().hex}.jpg"
        violation_types = tuple(result.violation_types)
        try:
            self._write_image(capture_path, result.frame)
            return self._insert(
                detected_at, source_type, source_name, violation_types,
                result.violation_count, capture_path, alert_level, violation_seconds,
            )
        except Exception:
            with suppress(OSError):
                capture_path.unlink(missing_ok=True)
            raise

    def record_clear(self, source_type: str, source_name: str) -> EventRecord:
        return self._insert(_local_timestamp(), source_type, source_name, (), 0, None)

    def _insert(
        self,
        detected_at: str,
        source_type: str,
        source_name: str,
        violation_types: tuple[str, ...],
        violation_count: int,
        capture_path: Path | None,
        alert_level: AlertLevel | None = None,
        violation_seconds: float = 0.0,
    ) -> EventRecord:
        stored_path = (
            capture_path.relative_to(self._database.data_dir).as_posix()
            if capture_path is not None
            else None
        )
        with self._database.transaction() as connection:
            cursor = connection.execute(
                """
                INSERT INTO detection_events (
                    detected_at, source_type, source_name, violation_types,
                    violation_count, capture_path, alert_level, violation_seconds
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    detected_at, source_type, source_name,
                    json.dumps(violation_types, ensure_ascii=False), violation_count,
                    stored_path, alert_level.value if alert_level is not None else None,
                    violation_seconds,
                ),
            )
            event = EventRecord(
                cursor.lastrowid, detected_at, source_type, source_name, violation_types,
                violation_count, str(capture_path) if capture_path is not None else "",
                alert_level, violation_seconds,
            )

        return event

    def query(
        self,
        start: datetime | date | str | None = None,
        end: datetime | date | str | None = None,
        source_type: str | None = None,
        keyword: str | None = None,
        limit: int | None = 500,
        *,
        violations_only: bool = False,
        alert_level: AlertLevel | None = None,
    ) -> list[EventRecord]:
        """Return newest events first, with no row cap when limit is None."""
        filters = []
        parameters: list[str | int] = []
        if violations_only:
            filters.append("violation_count > 0")
        if alert_level is not None:
            filters.append("alert_level = ?")
            parameters.append(AlertLevel(alert_level).value)
        if start is not None:
            filters.append("detected_at >= ?")
            parameters.append(_time_bound(start, end=False))
        if end is not None:
            filters.append("detected_at <= ?")
            parameters.append(_time_bound(end, end=True))
        if source_type:
            filters.append("source_type = ?")
            parameters.append(source_type)
        keyword = (keyword or "").strip()
        if keyword:
            filters.append(
                "(instr(lower(source_name), lower(?)) > 0 "
                "OR instr(lower(violation_types), lower(?)) > 0)"
            )
            parameters.extend((keyword, keyword))

        where = " WHERE " + " AND ".join(filters) if filters else ""
        # SQLite LIMIT -1 means no limit; a caller-supplied negative limit still returns no rows.
        parameters.append(-1 if limit is None else max(0, limit))
        with self._database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM detection_events" + where
                + " ORDER BY detected_at DESC, id DESC LIMIT ?",
                parameters,
            ).fetchall()

        return [
            EventRecord(
                row["id"], row["detected_at"], row["source_type"], row["source_name"],
                tuple(json.loads(row["violation_types"])), row["violation_count"],
                str(self._database.data_dir / row["capture_path"])
                if row["capture_path"] else "",
                AlertLevel(row["alert_level"]) if row["alert_level"] is not None else None,
                row["violation_seconds"],
            )
            for row in rows
        ]


def _local_timestamp() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def _time_bound(value: datetime | date | str, *, end: bool) -> str:
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            value = datetime.fromisoformat(value)

    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone().replace(tzinfo=None)
    else:
        value = datetime.combine(value, time.max if end else time.min)

    return value.isoformat(sep=" ", timespec="seconds")
