"""Build the model input while preserving source image geometry."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class Letterbox:
    scale: float
    left: int
    top: int
    source_width: int
    source_height: int


def prepare_input(
    frame: np.ndarray, width: int, height: int
) -> tuple[np.ndarray, Letterbox]:
    source_height, source_width = frame.shape[:2]
    scale = min(width / source_width, height / source_height)
    resized_width = max(1, round(source_width * scale))
    resized_height = max(1, round(source_height * scale))
    left = (width - resized_width) // 2
    top = (height - resized_height) // 2
    canvas = np.full((height, width, 3), 114, dtype=np.uint8)
    resized = cv2.resize(frame, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
    canvas[top : top + resized_height, left : left + resized_width] = resized
    tensor = cv2.dnn.blobFromImage(canvas, scalefactor=1 / 255, swapRB=True)
    return tensor, Letterbox(scale, left, top, source_width, source_height)
