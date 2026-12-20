from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    import numpy as np


CLASS_NAMES = ("Helmet", "NOHelmet", "NOVest", "Vest")
CLASS_NAMES_ZH = ("佩戴安全帽", "未佩戴安全帽", "未穿着反光衣", "穿着反光衣")
VIOLATION_IDS = (1, 2)

Region = tuple[float, float, float, float]
RecognitionMode = Literal["image", "video", "camera", "batch"]


@dataclass(frozen=True, slots=True)
class Detection:
    class_id: int
    confidence: float
    box: tuple[int, int, int, int]

    @property
    def label(self) -> str:
        return CLASS_NAMES[self.class_id]

    @property
    def label_zh(self) -> str:
        return CLASS_NAMES_ZH[self.class_id]

    @property
    def center(self) -> tuple[float, float]:
        left, top, right, bottom = self.box
        return (left + right) / 2, (top + bottom) / 2


@dataclass(slots=True)
class DetectionResult:
    frame: np.ndarray
    detections: list[Detection]
    violation_count: int
    violation_types: tuple[str, ...]
    inference_ms: float


class AlertLevel(str, Enum):
    NOTICE = "notice"
    WARNING = "warning"
    CRITICAL = "critical"

    @property
    def label(self) -> str:
        return {
            AlertLevel.NOTICE: "提示",
            AlertLevel.WARNING: "警告",
            AlertLevel.CRITICAL: "严重",
        }[self]


@dataclass(frozen=True, slots=True)
class EventRecord:
    id: int
    detected_at: str
    source_type: str
    source_name: str
    violation_types: tuple[str, ...]
    violation_count: int
    capture_path: str
    alert_level: AlertLevel | None = None
    violation_seconds: float = 0.0


@dataclass(frozen=True, slots=True)
class RecognitionSettings:
    confidence: float = 0.25
    iou: float = 0.45
    alert_cooldown_seconds: float = 5.0
    camera_index: int = 0
    region: Region | None = None
    alert_sound: bool = True
    alert_notice_people: int = 1
    alert_warning_people: int = 3
    alert_critical_seconds: float = 5.0
