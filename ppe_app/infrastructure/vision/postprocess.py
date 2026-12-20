"""Decode YOLOv8 box proposals and perform per-class NMS."""

from __future__ import annotations

import cv2
import numpy as np

from ppe_app.domain.models import CLASS_NAMES, Detection

from .preprocess import Letterbox


def decode_detections(
    output: np.ndarray,
    transform: Letterbox,
    confidence: float,
    iou: float,
) -> list[Detection]:
    if output.ndim != 3 or output.shape[:2] != (1, 4 + len(CLASS_NAMES)):
        raise ValueError(f"模型输出形状无效：{output.shape}")
    predictions = output[0].T
    class_ids = predictions[:, 4:].argmax(axis=1)
    scores = predictions[np.arange(len(predictions)), class_ids + 4]
    selected = np.isfinite(predictions).all(axis=1) & (scores >= confidence)
    class_ids = class_ids[selected]
    scores = scores[selected]

    x, y, box_width, box_height = predictions[selected, :4].T
    scale, left, top = transform.scale, transform.left, transform.top
    boxes = np.column_stack((
        (x - box_width / 2 - left) / scale,
        (y - box_height / 2 - top) / scale,
        (x + box_width / 2 - left) / scale,
        (y + box_height / 2 - top) / scale,
    ))
    boxes[:, 0::2] = boxes[:, 0::2].clip(0, transform.source_width - 1)
    boxes[:, 1::2] = boxes[:, 1::2].clip(0, transform.source_height - 1)
    boxes = boxes.round().astype(int)
    box_sizes = boxes[:, 2:4] - boxes[:, :2]
    valid = (box_sizes > 0).all(axis=1)
    nms_boxes = np.column_stack((boxes[:, :2], box_sizes))

    detections = []
    for class_id in range(len(CLASS_NAMES)):
        indices = np.flatnonzero((class_ids == class_id) & valid)
        if not len(indices):
            continue
        kept = cv2.dnn.NMSBoxes(
            nms_boxes[indices].tolist(), scores[indices].tolist(), 0.0, iou
        )
        for index in indices[np.asarray(kept, dtype=int).ravel()]:
            box = tuple(boxes[index].tolist())
            detections.append(Detection(class_id, float(scores[index]), box))
    return sorted(detections, key=lambda detection: detection.confidence, reverse=True)
