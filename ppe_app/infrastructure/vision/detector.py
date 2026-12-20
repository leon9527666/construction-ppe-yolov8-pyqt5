from __future__ import annotations

from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort

from ppe_app.domain.models import CLASS_NAMES, Detection, DetectionResult, Region
from ppe_app.domain.compliance import assess_compliance

from .postprocess import decode_detections
from .preprocess import preprocess_frame


class OnnxDetector:
    """YOLOv8 ONNX detector with a fixed three-channel input."""

    def __init__(self, model_path: str | Path):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"找不到检测模型：{path}")

        options = ort.SessionOptions()
        options.intra_op_num_threads = min(4, max(1, ort.get_device_count()))
        self._session = ort.InferenceSession(
            str(path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input_name = self._session.get_inputs()[0].name
        input_shape = self._session.get_inputs()[0].shape
        if len(input_shape) != 4 or input_shape[1] != 3:
            raise ValueError("模型输入必须是固定三通道图像。")
        self._input_height = input_shape[2] if isinstance(input_shape[2], int) else 640
        self._input_width = input_shape[3] if isinstance(input_shape[3], int) else 640

        metadata = self._session.get_modelmeta().custom_metadata_map
        names = metadata.get("names")
        if names:
            import ast

            try:
                expected = {index: name for index, name in enumerate(CLASS_NAMES)}
                if ast.literal_eval(names) != expected:
                    raise ValueError(f"模型类别顺序必须为 {CLASS_NAMES}。")
            except (SyntaxError, ValueError) as error:
                raise ValueError("模型元数据中的类别名称无法识别。") from error
        if metadata.get("task") not in (None, "detect"):
            raise ValueError("当前模型仅支持目标检测任务。")

    def detect(
        self,
        frame: np.ndarray,
        confidence: float = 0.25,
        iou: float = 0.45,
        region: Region | None = None,
    ) -> DetectionResult:
        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("检测输入必须是 BGR 三通道图像。")
        height, width = frame.shape[:2]
        input_tensor, ratio, (pad_x, pad_y) = preprocess_frame(
            frame, self._input_width, self._input_height
        )
        started = perf_counter()
        output = self._session.run(None, {self._input_name: input_tensor})[0]
        inference_ms = (perf_counter() - started) * 1000
        detections = decode_detections(
            output, ratio, pad_x, pad_y, width, height, confidence, iou
        )
        compliance = assess_compliance(
            detections, region, width=width, height=height
        )
        return DetectionResult(
            frame=frame,
            detections=detections,
            violation_count=compliance.violation_count,
            violation_types=compliance.violation_types,
            inference_ms=inference_ms,
        )
