"""Calculate violations and estimated workers in a detection region."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .models import CLASS_NAMES_ZH, VIOLATION_IDS, Detection, Region


@dataclass(frozen=True, slots=True)
class ComplianceReport:
    violation_count: int
    violation_types: tuple[str, ...]
    active_indexes: frozenset[int]
    pixel_region: Region | None


def assess_compliance(
    detections: Sequence[Detection],
    region: Region | None,
    *,
    width: int,
    height: int,
) -> ComplianceReport:
    pixel_region = _scale_region(region, width, height) if region is not None else None
    active = [
        (index, detection)
        for index, detection in enumerate(detections)
        if detection.class_id in VIOLATION_IDS
        and (pixel_region is None or _contains(pixel_region, detection.center))
    ]
    violation_boxes = [detection for _, detection in active]
    violation_ids = {detection.class_id for detection in violation_boxes}
    return ComplianceReport(
        violation_count=len(violation_boxes) - _count_head_torso_pairs(violation_boxes),
        violation_types=tuple(CLASS_NAMES_ZH[index] for index in VIOLATION_IDS if index in violation_ids),
        active_indexes=frozenset(index for index, _ in active),
        pixel_region=pixel_region,
    )


def _scale_region(region: Region, width: int, height: int) -> Region:
    left, top, right, bottom = region
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("检测区域必须为有效的归一化矩形。")
    return left * (width - 1), top * (height - 1), right * (width - 1), bottom * (height - 1)


def _contains(region: Region, point: tuple[float, float]) -> bool:
    left, top, right, bottom = region
    x, y = point
    return left <= x <= right and top <= y <= bottom


def _count_head_torso_pairs(detections: Sequence[Detection]) -> int:
    """Associate an uncovered head with the nearest compatible uncovered torso."""
    heads = [(index, item) for index, item in enumerate(detections) if item.class_id == 1]
    torsos = [(index, item) for index, item in enumerate(detections) if item.class_id == 2]
    candidates = []
    for head_index, head in heads:
        head_x, head_y = head.center
        head_width = head.box[2] - head.box[0]
        head_height = head.box[3] - head.box[1]
        for torso_index, torso in torsos:
            torso_x, _ = torso.center
            left, top, right, bottom = torso.box
            torso_width, torso_height = right - left, bottom - top
            if not left - head_width / 4 <= head_x <= right + head_width / 4:
                continue
            if not top - head_height * 2 <= head_y <= top + torso_height * 0.4:
                continue
            if torso_width <= 0 or not 0.12 <= head_width / torso_width <= 1.05:
                continue
            score = (
                abs(head_x - torso_x) / torso_width
                + abs(head_y - top) / max(head_height, torso_height, 1)
            )
            candidates.append((score, head_index, torso_index))

    used_heads, used_torsos = set(), set()
    for _, head_index, torso_index in sorted(candidates):
        if head_index in used_heads or torso_index in used_torsos:
            continue
        used_heads.add(head_index)
        used_torsos.add(torso_index)
    return len(used_heads)
