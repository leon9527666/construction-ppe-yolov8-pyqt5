"""Run the four-class YOLOv8 model on the CPU."""

from __future__ import annotations

import ast
import os
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort

from ppe_app.domain.compliance import assess_compliance
from ppe_app.domain.models import CLASS_NAMES, DetectionResult, Region

from .overlay import draw_overlay
from .postprocess import decode_detections
from .preprocess import prepare_input


class OnnxDetector:
    def __init__(self, model_path: str | Path):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"找不到模型文件：{path}")

        options = ort.SessionOptions()
        options.intra_op_num_threads = min(4, os.cpu_count() or 1)
        self._session = ort.InferenceSession(
            str(path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        model_input, = self._session.get_inputs()
        self._input_name = model_input.name
        _, channels, self._height, self._width = model_input.shape
        if channels != 3 or not all(
            isinstance(side, int) and side > 0 for side in (self._height, self._width)
        ):
            raise ValueError("模型需要固定尺寸的三通道输入。")

        metadata = self._session.get_modelmeta().custom_metadata_map
        names = ast.literal_eval(metadata.get("names", "{}"))
        if names != dict(enumerate(CLASS_NAMES)) or metadata.get("task") != "detect":
            raise ValueError("模型的检测任务或四类标签顺序与系统要求不一致。")

    def detect(
        self,
        frame: np.ndarray,
        confidence: float = 0.25,
        iou: float = 0.45,
        region: Region | None = None,
    ) -> DetectionResult:
        if frame.ndim != 3 or frame.shape[2] != 3 or frame.dtype != np.uint8 or not frame.size:
            raise ValueError("识别需要非空的 8 位 BGR 图像。")
        if not 0 < confidence <= 1 or not 0 < iou <= 1:
            raise ValueError("置信度和 IoU 阈值须大于 0 且不超过 1。")

        tensor, transform = prepare_input(frame, self._width, self._height)
        started = perf_counter()
        output, = self._session.run(None, {self._input_name: tensor})
        inference_ms = (perf_counter() - started) * 1000
        detections = decode_detections(output, transform, confidence, iou)
        report = assess_compliance(
            detections, region, width=transform.source_width, height=transform.source_height
        )
        return DetectionResult(
            frame=draw_overlay(frame, detections, report),
            detections=detections,
            violation_count=report.violation_count,
            violation_types=report.violation_types,
            inference_ms=inference_ms,
        )
