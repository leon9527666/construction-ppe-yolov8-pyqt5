from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np


class OpenCvCapture:
    def __init__(self, source: str | int):
        self._capture = cv2.VideoCapture(source)

    def isOpened(self) -> bool:
        return bool(self._capture.isOpened())

    @property
    def fps(self) -> float:
        value = self._capture.get(cv2.CAP_PROP_FPS)
        return float(value) if value and value > 0 else 0.0

    @property
    def frame_count(self) -> int:
        value = self._capture.get(cv2.CAP_PROP_FRAME_COUNT)
        return int(value) if value and value > 0 else 0

    def read(self) -> tuple[bool, np.ndarray | None]:
        return self._capture.read()

    def release(self) -> None:
        self._capture.release()
