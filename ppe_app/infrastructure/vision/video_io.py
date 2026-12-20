"""Adapt OpenCV video files and USB cameras to the recognition service."""

from __future__ import annotations

import math
import os
from pathlib import Path

import cv2
import numpy as np


class VideoCapture:
    def __init__(self, capture: cv2.VideoCapture):
        self._capture = capture

    def isOpened(self) -> bool:
        return self._capture.isOpened()

    def read(self) -> tuple[bool, np.ndarray | None]:
        try:
            return self._capture.read()
        except cv2.error as error:
            raise OSError("无法读取视频画面。") from error

    def release(self) -> None:
        self._capture.release()

    @property
    def frame_count(self) -> int:
        count = self._capture.get(cv2.CAP_PROP_FRAME_COUNT)
        return int(count) if math.isfinite(count) and count > 0 else 0

    @property
    def fps(self) -> float:
        rate = self._capture.get(cv2.CAP_PROP_FPS)
        return rate if math.isfinite(rate) and rate > 0 else 0.0


def open_capture(source: str | Path | int) -> VideoCapture:
    source = os.fspath(source) if isinstance(source, Path) else source
    try:
        return VideoCapture(_open_opencv_capture(source))
    except cv2.error as error:
        raise OSError(f"无法打开视频或摄像头：{source}") from error


def _open_opencv_capture(source: str | int) -> cv2.VideoCapture:
    capture = cv2.VideoCapture(source)
    if capture.isOpened() or os.name != "nt" or not isinstance(source, str):
        return capture

    # Some Windows OpenCV backends need an ASCII path to an existing video.
    from ctypes import create_unicode_buffer, windll

    capture.release()
    short_path = create_unicode_buffer(32768)
    size = windll.kernel32.GetShortPathNameW(source, short_path, len(short_path))
    if 0 < size < len(short_path) and short_path.value != source:
        return cv2.VideoCapture(short_path.value)
    return capture
