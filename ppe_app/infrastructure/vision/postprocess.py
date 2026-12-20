from __future__ import annotations

import numpy as np

from ppe_app.domain.models import CLASS_NAMES, Detection


def decode_detections(
    output: np.ndarray,
    ratio: float,
    pad_x: float,
    pad_y: float,
    width: int,
    height: int,
    confidence: float,
    iou: float,
) -> list[Detection]:
    if output.ndim != 3 or output.shape[:2] != (1, 4 + len(CLASS_NAMES)):
        raise ValueError("ONNX 输出形状不符合 YOLOv8 检测模型。")
    predictions = output[0].T
    boxes = predictions[:, :4]
    scores = predictions[:, 4:]
    class_ids = scores.argmax(axis=1)
    class_scores = scores[np.arange(len(predictions)), class_ids]
    keep = class_scores >= confidence
    if not np.any(keep):
        return []

    boxes, class_scores, class_ids = boxes[keep], class_scores[keep], class_ids[keep]
    xyxy = np.empty_like(boxes)
    xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
    xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
    xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
    xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
    indexes = _nms(xyxy, class_scores, iou)

    detections = []
    for index in indexes:
        left, top, right, bottom = xyxy[index]
        left = max(0, min(width - 1, round((left - pad_x) / ratio)))
        top = max(0, min(height - 1, round((top - pad_y) / ratio)))
        right = max(0, min(width - 1, round((right - pad_x) / ratio)))
        bottom = max(0, min(height - 1, round((bottom - pad_y) / ratio)))
        if right <= left or bottom <= top:
            continue
        detections.append(
            Detection(int(class_ids[index]), float(class_scores[index]), (left, top, right, bottom))
        )
    return detections


def _nms(boxes: np.ndarray, scores: np.ndarray, threshold: float) -> list[int]:
    order = scores.argsort()[::-1]
    kept = []
    while len(order):
        current = int(order[0])
        kept.append(current)
        if len(order) == 1:
            break
        remaining = order[1:]
        xx1 = np.maximum(boxes[current, 0], boxes[remaining, 0])
        yy1 = np.maximum(boxes[current, 1], boxes[remaining, 1])
        xx2 = np.minimum(boxes[current, 2], boxes[remaining, 2])
        yy2 = np.minimum(boxes[current, 3], boxes[remaining, 3])
        intersection = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        area_current = (boxes[current, 2] - boxes[current, 0]) * (boxes[current, 3] - boxes[current, 1])
        area_remaining = (boxes[remaining, 2] - boxes[remaining, 0]) * (boxes[remaining, 3] - boxes[remaining, 1])
        union = area_current + area_remaining - intersection
        iou = np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)
        order = remaining[iou <= threshold]
    return kept
