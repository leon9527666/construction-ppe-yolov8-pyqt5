"""Read a consistent recognition summary from the existing SQLite records."""

from collections import defaultdict
from datetime import date, timedelta
import json
from typing import get_args

from ppe_app.domain.models import CLASS_NAMES_ZH, VIOLATION_IDS, AlertLevel, RecognitionMode
from ppe_app.domain.recognition_summary import RecognitionSnapshot, RecordCounts, WarningExcerpt

from .database import SqliteDatabase


MAX_DAYS = 90
RECENT_WARNING_LIMIT = 12
_SOURCE_TYPES = get_args(RecognitionMode)
_VIOLATION_TYPES = tuple(CLASS_NAMES_ZH[index] for index in VIOLATION_IDS)
_WINDOW = "detected_at >= ? AND detected_at < ?"


class SqliteRecognitionAnalytics:
    def __init__(self, database: SqliteDatabase):
        self._database = database

    def snapshot(self, days: int) -> RecognitionSnapshot:
        """Summarize all records in the period and sample the latest warnings."""
        if type(days) is not int or not 1 <= days <= MAX_DAYS:
            raise ValueError(f"统计天数必须是 1 至 {MAX_DAYS} 的整数。")

        end = date.today()
        start = end - timedelta(days=days - 1)
        bounds = (f"{start.isoformat()} 00:00:00", f"{end + timedelta(days=1)} 00:00:00")

        with self._database.transaction() as connection:
            connection.execute("BEGIN")
            groups = connection.execute(
                f"""
                SELECT date(detected_at) AS day, source_type,
                    COUNT(*) AS records, SUM(violation_count > 0) AS warnings,
                    SUM(violation_count) AS person_occurrences
                FROM detection_events
                WHERE {_WINDOW}
                GROUP BY day, source_type
                """,
                bounds,
            ).fetchall()
            violations = connection.execute(
                f"""
                SELECT label.value AS name, COUNT(DISTINCT event.id) AS warnings
                FROM detection_events AS event
                JOIN json_each(
                    CASE WHEN json_valid(event.violation_types) THEN event.violation_types ELSE '[]' END
                ) AS label ON label.type = 'text'
                WHERE {_WINDOW} AND event.violation_count > 0 AND label.value IN (?, ?)
                GROUP BY label.value
                """,
                (*bounds, *_VIOLATION_TYPES),
            ).fetchall()
            recent = connection.execute(
                f"""
                SELECT strftime('%Y-%m-%d %H:%M:%S', detected_at) AS event_time,
                    source_type, violation_types, violation_count, alert_level, violation_seconds
                FROM detection_events
                WHERE {_WINDOW} AND violation_count > 0
                ORDER BY detected_at DESC, id DESC
                LIMIT ?
                """,
                (*bounds, RECENT_WARNING_LIMIT),
            ).fetchall()
            levels = connection.execute(
                f"""
                SELECT alert_level, COUNT(*) AS warnings
                FROM detection_events
                WHERE {_WINDOW} AND violation_count > 0
                GROUP BY alert_level
                """,
                bounds,
            ).fetchall()

        counts_by_day = {str(start + timedelta(days=i)): [0, 0, 0] for i in range(days)}
        counts_by_source = defaultdict(lambda: [0, 0, 0])
        totals = [0, 0, 0]
        for row in groups:
            day_counts = counts_by_day.get(row["day"])
            source_counts = counts_by_source[_source_type(row["source_type"])]
            for index, field in enumerate(("records", "warnings", "person_occurrences")):
                count = row[field]
                totals[index] += count
                source_counts[index] += count
                if day_counts is not None:
                    day_counts[index] += count

        total_records, warning_count, person_occurrences = totals
        known_counts = {row["name"]: row["warnings"] for row in violations}
        level_counts = {row["alert_level"]: row["warnings"] for row in levels}
        level_labels = {level.value: level.label for level in AlertLevel}
        return RecognitionSnapshot(
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            total_records=total_records,
            warning_count=warning_count,
            clear_count=total_records - warning_count,
            person_occurrences=person_occurrences,
            by_source={source: _record_counts(counts) for source, counts in sorted(counts_by_source.items())},
            daily={day: _record_counts(counts) for day, counts in counts_by_day.items()},
            violation_types={label: known_counts.get(label, 0) for label in _VIOLATION_TYPES},
            alert_levels={label: level_counts.get(value, 0) for value, label in level_labels.items()},
            recent_warnings=tuple(
                WarningExcerpt(
                    detected_at=row["event_time"] or "",
                    source_type=_source_type(row["source_type"]),
                    violation_types=_warning_types(row["violation_types"]),
                    violation_count=row["violation_count"],
                    alert_level=level_labels.get(row["alert_level"]),
                    violation_seconds=row["violation_seconds"],
                )
                for row in recent
            ),
        )


def _record_counts(counts: list[int]) -> RecordCounts:
    total, warnings, person_occurrences = counts
    return RecordCounts(total, warnings, total - warnings, person_occurrences)


def _source_type(value: str) -> str:
    return value if value in _SOURCE_TYPES else "other"


def _warning_types(value: str) -> tuple[str, ...]:
    try:
        labels = json.loads(value)
    except json.JSONDecodeError:
        return ()
    if not isinstance(labels, list):
        return ()
    return tuple(label for label in _VIOLATION_TYPES if label in labels)
