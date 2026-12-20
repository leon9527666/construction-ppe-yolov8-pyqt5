from __future__ import annotations

from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from ppe_app.domain.models import RecognitionMode, RecognitionSettings

from .ports import Detector, EventRepository, MediaReader
from .recording import RunRecording
from .run_support import RunCallbacks, RunControl

if TYPE_CHECKING:
    import numpy as np

RecognitionSource = Path | tuple[Path, ...] | int


class RecognitionError(Exception):
    """A recognition problem with a message safe to show in the UI."""


class RecognitionRunner:
    def __init__(self, detector: Detector, media: MediaReader, events: EventRepository):
        self._detector = detector
        self._media = media
        self._events = events

    def run(
        self,
        mode: RecognitionMode,
        source: RecognitionSource,
        settings: RecognitionSettings,
        callbacks: RunCallbacks,
        control: RunControl,
    ) -> str:
        recording = RunRecording(mode, self._events, settings, callbacks)

        def recognize(
            frame: np.ndarray, source_name: str, stream_seconds: float | None = None
        ) -> None:
            region = control.region
            result = self._detector.detect(frame, settings.confidence, settings.iou, region)
            callbacks.frame(result)
            recording.accept(result, source_name, stream_seconds=stream_seconds, region=region)

        if mode == "image" and isinstance(source, Path):
            if control.stopped:
                return "图片识别已停止。"
            try:
                image = self._media.read_image(source)
            except (OSError, ValueError) as error:
                raise RecognitionError("无法读取图片，请确认文件存在且可以打开。") from error
            recognize(image, str(source))
            return "图片识别完成。"
        if mode == "batch" and isinstance(source, (Path, tuple)):
            return self._run_batch(source, recognize, callbacks, control)
        if (mode == "video" and isinstance(source, Path)) or (mode == "camera" and isinstance(source, int)):
            return self._run_stream(source, recognize, recording, callbacks, control)
        raise RecognitionError("输入类型与识别模式不匹配。")

    def _run_batch(self, source, recognize, callbacks, control):
        try:
            paths = self._media.list_images(source) if isinstance(source, Path) else source
        except OSError as error:
            raise RecognitionError("无法读取所选文件夹。") from error
        if not paths:
            raise RecognitionError("所选文件夹内没有可识别的图片。")

        callbacks.progress(0, len(paths), f"准备识别 {len(paths)} 张图片。")
        processed = failed = 0
        first_error = ""
        for index, path in enumerate(paths, start=1):
            if control.stopped:
                break
            try:
                image = self._media.read_image(path)
            except (OSError, ValueError):
                failed += 1
                if not first_error:
                    first_error = path.name
            else:
                recognize(image, str(path))
                processed += 1
            callbacks.progress(index, len(paths), f"批量识别 {index}/{len(paths)}")

        prefix = "批量识别已停止。" if control.stopped else "批量识别完成。"
        summary = f"{prefix} 成功 {processed} 张，读取失败 {failed} 张。"
        return summary + (f" 首个失败文件 {first_error}。" if first_error else "")

    def _run_stream(self, source, recognize, recording, callbacks, control):
        if control.stopped:
            return "识别已停止。"
        is_video = isinstance(source, Path)
        capture_source = str(source) if is_video else source
        source_name = str(source) if is_video else f"摄像头 {source}"
        source_label = "所选视频" if is_video else source_name
        try:
            capture = self._media.open_capture(capture_source)
        except (OSError, ValueError) as error:
            raise RecognitionError(f"无法打开{source_label}。") from error
        frames = 0
        try:
            if not capture.isOpened():
                raise RecognitionError(f"无法打开{source_label}。")

            total = capture.frame_count if is_video else 0
            fps = capture.fps if is_video else 0
            interval = 1 / fps if 1 <= fps <= 240 else 0
            callbacks.progress(0, total, "正在识别视频。" if is_video else "摄像头运行中。")

            while not control.stopped:
                started = monotonic()
                try:
                    ready, frame = capture.read()
                except (OSError, ValueError) as error:
                    raise RecognitionError(f"无法读取{source_label}的画面。") from error
                if not ready or frame is None:
                    if not is_video:
                        raise RecognitionError(f"无法读取{source_label}的画面。")
                    if not frames:
                        raise RecognitionError("视频中没有可读取的画面。")
                    break

                # Use media time for files so slow inference cannot inflate a short violation.
                if is_video:
                    stream_seconds = frames / fps if fps > 0 else None
                else:
                    stream_seconds = monotonic()
                recognize(frame, source_name, stream_seconds)
                frames += 1
                if frames % 5 == 0:
                    callbacks.progress(frames, total, f"已识别 {frames} 帧。")
                if interval:
                    control.wait(max(0, interval - (monotonic() - started)))

            prefix = "识别已停止。" if control.stopped else "视频识别完成。"
            message = f"{prefix} 共识别 {frames} 帧。"
            callbacks.progress(frames, total, message)
            return message
        finally:
            capture.release()
            recording.finish_stream(source_name, frames)
