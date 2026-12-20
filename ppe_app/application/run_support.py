from dataclasses import dataclass
from threading import Event, Lock
from typing import Callable

from ppe_app.domain.models import DetectionResult, EventRecord, Region


@dataclass(frozen=True, slots=True)
class RunCallbacks:
    frame: Callable[[DetectionResult], None]
    warning: Callable[[EventRecord], None]
    record_changed: Callable[[], None]
    storage_error: Callable[[str], None]
    progress: Callable[[int, int, str], None]


class RunControl:
    def __init__(self, region: Region | None):
        self._region = region
        self._lock = Lock()
        self._stop_requested = Event()

    @property
    def stopped(self) -> bool:
        return self._stop_requested.is_set()

    @property
    def region(self) -> Region | None:
        with self._lock:
            return self._region

    def stop(self) -> None:
        self._stop_requested.set()

    def set_region(self, region: Region | None) -> None:
        with self._lock:
            self._region = region

    def wait(self, timeout: float) -> None:
        self._stop_requested.wait(timeout)
