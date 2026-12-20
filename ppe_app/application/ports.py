from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from ppe_app.domain.models import AlertLevel, DetectionResult, EventRecord, Region

if TYPE_CHECKING:
    import numpy as np


class Detector(Protocol):
    def detect(
        self, frame: np.ndarray, confidence: float, iou: float, region: Region | None
    ) -> DetectionResult: ...


class VideoCapture(Protocol):
    def isOpened(self) -> bool: ...

    @property
    def fps(self) -> float: ...

    @property
    def frame_count(self) -> int: ...

    def read(self) -> tuple[bool, np.ndarray | None]: ...

    def release(self) -> None: ...


class MediaReader(Protocol):
    def read_image(self, path: Path) -> np.ndarray: ...

    def open_capture(self, source: str | int) -> VideoCapture: ...

    def list_images(self, directory: Path) -> list[Path]: ...


class EventRepository(Protocol):
    def record(
        self,
        source_type: str,
        source_name: str,
        result: DetectionResult,
        *,
        alert_level: AlertLevel = AlertLevel.NOTICE,
        violation_seconds: float = 0.0,
    ) -> EventRecord: ...

    def record_clear(self, source_type: str, source_name: str) -> EventRecord: ...

    def query(
        self,
        start: date | datetime | str | None = None,
        end: date | datetime | str | None = None,
        source_type: str | None = None,
        keyword: str | None = None,
        limit: int | None = 500,
        *,
        violations_only: bool = False,
        alert_level: AlertLevel | None = None,
    ) -> list[EventRecord]: ...


class SettingsRepository(Protocol):
    def load_settings(self) -> dict: ...

    def save_settings(self, settings: dict) -> None: ...
