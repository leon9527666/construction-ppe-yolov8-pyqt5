from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ppe_app.domain.models import CLASS_NAMES_ZH, Detection, Region

_FONT_CANDIDATES = (
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
)


def draw_annotations(
    frame: np.ndarray,
    detections: list[Detection],
    active_indexes: frozenset[int],
    region: Region | None,
) -> np.ndarray:
    canvas = frame.copy()
    if region is not None:
        height, width = canvas.shape[:2]
        left, top, right, bottom = region
        cv2.rectangle(
            canvas,
            (round(left * (width - 1)), round(top * (height - 1))),
            (round(right * (width - 1)), round(bottom * (height - 1))),
            (0, 200, 255),
            2,
        )

    font = _load_font(max(18, round(canvas.shape[0] / 45)))
    pil_image = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_image)
    for index, detection in enumerate(detections):
        left, top, right, bottom = detection.box
        active = index in active_indexes
        color = (0, 0, 230) if active else (0, 180, 0)
        cv2.rectangle(canvas, (left, top), (right, bottom), color, 2)
        label = f"{CLASS_NAMES_ZH[detection.class_id]} {detection.confidence:.2f}"
        text_box = draw.textbbox((0, 0), label, font=font)
        text_width, text_height = text_box[2] - text_box[0], text_box[3] - text_box[1]
        text_top = max(0, top - text_height - 6)
        draw.rectangle((left, text_top, left + text_width + 10, text_top + text_height + 6), fill=color)
        draw.text((left + 5, text_top + 2), label, font=font, fill=(255, 255, 255))
    return cv2.cvtColor(np.asarray(pil_image), cv2.COLOR_RGB2BGR)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    return ImageFont.load_default()
