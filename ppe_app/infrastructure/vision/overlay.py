"""Render bounding boxes, confidence labels and the active region."""

from __future__ import annotations

from collections.abc import Sequence
from threading import local

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ppe_app.domain.compliance import ComplianceReport
from ppe_app.domain.models import VIOLATION_IDS, Detection


# OpenCV draws the boxes but its built-in fonts do not support Chinese text.
FONT_NAMES = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc", "PingFang.ttc")
_font_cache = local()


def _label_font(size: int) -> ImageFont.FreeTypeFont:
    if not hasattr(_font_cache, "fonts"):
        _font_cache.fonts = {}
    fonts = _font_cache.fonts
    if size not in fonts:
        for name in FONT_NAMES:
            try:
                fonts[size] = ImageFont.truetype(name, size)
                break
            except OSError:
                continue
        else:
            raise OSError("未找到支持中文的字体，请安装微软雅黑、黑体或 Noto Sans CJK。")
    return fonts[size]


def _draw_label(
    frame: np.ndarray,
    detection: Detection,
    color: tuple[int, int, int],
    font: ImageFont.FreeTypeFont,
    padding: int,
) -> None:
    label = f"{detection.label_zh} {detection.confidence:.0%}"
    x0, y0, x1, y1 = font.getbbox(label)
    width = x1 - x0 + 2 * padding
    height = y1 - y0 + 2 * padding

    patch = Image.new("RGB", (width, height), color[::-1])
    ImageDraw.Draw(patch).text((padding - x0, padding - y0), label, font=font, fill="white")

    frame_height, frame_width = frame.shape[:2]
    left, top, _, _ = detection.box
    x = max(0, min(left, frame_width - width))
    y = max(0, top - height)
    visible_width = min(width, frame_width - x)
    visible_height = min(height, frame_height - y)
    frame[y:y + visible_height, x:x + visible_width] = np.asarray(patch)[:visible_height, :visible_width, ::-1]


def draw_overlay(
    frame: np.ndarray, detections: Sequence[Detection], report: ComplianceReport
) -> np.ndarray:
    rendered = frame.copy()
    short_side = min(frame.shape[:2])
    thickness = max(1, round(short_side / 360))
    if report.pixel_region is not None:
        left, top, right, bottom = (round(value) for value in report.pixel_region)
        cv2.rectangle(rendered, (left, top), (right, bottom), (233, 163, 32), thickness)

    if not detections:
        return rendered

    font = _label_font(max(13, min(38, round(short_side / 37))))
    for index, detection in enumerate(detections):
        if index in report.active_indexes:
            color = (35, 42, 220)
        elif detection.class_id in VIOLATION_IDS:
            color = (30, 125, 229)
        else:
            color = (78, 168, 38)

        left, top, right, bottom = detection.box
        cv2.rectangle(rendered, (left, top), (right, bottom), color, thickness)
        _draw_label(rendered, detection, color, font, padding=thickness + 1)
    return rendered
