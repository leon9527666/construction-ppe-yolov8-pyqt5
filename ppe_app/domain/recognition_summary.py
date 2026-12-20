"""Recognition facts that can be shared without filesystem details."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class RecordCounts:
    total_records: int
    warning_count: int
    clear_count: int
    person_occurrences: int


@dataclass(frozen=True, slots=True)
class WarningExcerpt:
    detected_at: str
    source_type: str
    violation_types: tuple[str, ...]
    violation_count: int
    alert_level: str | None = None
    violation_seconds: float = 0.0


@dataclass(frozen=True, slots=True)
class RecognitionSnapshot:
    """Counts over inclusive local calendar days, with a bounded event sample."""

    start_date: str
    end_date: str
    total_records: int
    warning_count: int
    clear_count: int
    person_occurrences: int
    by_source: dict[str, RecordCounts]
    daily: dict[str, RecordCounts]
    violation_types: dict[str, int]
    recent_warnings: tuple[WarningExcerpt, ...]
    alert_levels: dict[str, int] = field(default_factory=dict)
