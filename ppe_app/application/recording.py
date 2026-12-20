import logging
from time import monotonic

from ppe_app.domain.models import AlertLevel, DetectionResult, RecognitionMode, RecognitionSettings, Region

from .ports import EventRepository
from .run_support import RunCallbacks


logger = logging.getLogger(__name__)
_ALERT_PRIORITY = tuple(AlertLevel)
_STORAGE_RETRY_SECONDS = 1.0


class RunRecording:
    """Classify regional violations and save one run's recognition records."""

    def __init__(
        self,
        mode: RecognitionMode,
        events: EventRepository,
        settings: RecognitionSettings,
        callbacks: RunCallbacks,
    ):
        self._mode = mode
        self._is_stream = mode in ("video", "camera")
        self._events = events
        self._callbacks = callbacks
        self._settings = settings
        self._region: Region | None = None
        self._violation_started_at: float | None = None
        self._last_alert: tuple[AlertLevel, float] | None = None
        self._last_failure: tuple[AlertLevel, float] | None = None
        self._had_violation = False
        self._storage_error_reported = False

    def accept(
        self,
        result: DetectionResult,
        source_name: str,
        *,
        stream_seconds: float | None = None,
        region: Region | None = None,
    ) -> None:
        duration = self._continuous_seconds(result.violation_count, stream_seconds, region)
        if not result.violation_count:
            if not self._is_stream:
                self._save(source_name)
            return

        self._had_violation = True
        level = self._classify(result.violation_count, duration)
        if level is None:
            return
        if not self._is_stream:
            self._save(source_name, result, alert_level=level)
            return

        now = monotonic()
        if self._last_alert is not None:
            previous, alert_time = self._last_alert
            escalation = _ALERT_PRIORITY.index(level) > _ALERT_PRIORITY.index(previous)
            if not escalation and now - alert_time < self._settings.alert_cooldown_seconds:
                return
        if self._last_failure is not None:
            failed_level, failed_at = self._last_failure
            if level == failed_level and now - failed_at < _STORAGE_RETRY_SECONDS:
                return

        if self._save(source_name, result, alert_level=level, violation_seconds=duration):
            self._last_alert = (level, now)
            self._last_failure = None
        else:
            self._last_failure = (level, now)

    def _continuous_seconds(
        self, count: int, stream_seconds: float | None, region: Region | None
    ) -> float:
        if region != self._region or not count:
            self._region = region
            self._violation_started_at = None
            self._last_alert = None
        if not self._is_stream or not count or stream_seconds is None:
            self._violation_started_at = None
            return 0.0
        if self._violation_started_at is None or stream_seconds < self._violation_started_at:
            self._violation_started_at = stream_seconds
        return round(stream_seconds - self._violation_started_at, 9)

    def _classify(self, count: int, duration: float) -> AlertLevel | None:
        if duration >= self._settings.alert_critical_seconds:
            return AlertLevel.CRITICAL
        if count >= self._settings.alert_warning_people:
            return AlertLevel.WARNING
        if count >= self._settings.alert_notice_people:
            return AlertLevel.NOTICE
        return None

    def finish_stream(self, source_name: str, frames: int) -> None:
        if frames and not self._had_violation:
            self._save(source_name)

    def _save(
        self,
        source_name: str,
        result: DetectionResult | None = None,
        *,
        alert_level: AlertLevel = AlertLevel.NOTICE,
        violation_seconds: float = 0.0,
    ) -> bool:
        try:
            if result is None:
                self._events.record_clear(self._mode, source_name)
                event = None
            else:
                event = self._events.record(
                    self._mode, source_name, result,
                    alert_level=alert_level, violation_seconds=violation_seconds,
                )
        except Exception:
            if not self._storage_error_reported:
                logger.exception("Could not save recognition record")
                self._callbacks.storage_error("识别记录保存失败，请检查存储是否可写。")
                self._storage_error_reported = True
            return False

        if event is None:
            self._callbacks.record_changed()
        else:
            self._callbacks.warning(event)
        return True
