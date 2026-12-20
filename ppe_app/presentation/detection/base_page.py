from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from ppe_app.application.recognition import RecognitionRunner
from ppe_app.application.run_support import RunCallbacks, RunControl
from ppe_app.application.settings import SettingsService
from ppe_app.domain.models import DetectionResult, EventRecord, RecognitionMode, RecognitionSettings
from ppe_app.infrastructure.persistence.events import SqliteEventRepository
from ppe_app.infrastructure.vision.overlay import draw_annotations
from ppe_app.presentation.detection.preview import DetectionPreview
from ppe_app.presentation.detection.worker import RecognitionWorker


class DetectionPage(QWidget):
    """Shared controls and lifecycle for the four recognition sources."""

    mode: RecognitionMode = "image"
    source_filter = "所有文件 (*.*)"
    source_title = "选择文件"
    restart_allowed = True

    def __init__(
        self,
        runner: RecognitionRunner,
        events: SqliteEventRepository,
        settings: SettingsService,
    ):
        super().__init__()
        self._runner = runner
        self._events = events
        self._settings_service = settings
        self._settings = settings.snapshot()
        self._worker: RecognitionWorker | None = None
        self._control: RunControl | None = None
        self._current_source = None
        self._last_result: DetectionResult | None = None
        self._last_annotated = None
        self._warning_count = 0
        self._build_ui()
        self.update_settings(self._settings)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.preview = DetectionPreview()
        self.preview.region_changed.connect(self._on_region_changed)
        layout.addWidget(self.preview, 1)

        self.summary_label = QLabel("检测目标 0 · 区域内违规人员 0 · 推理 -- ms")
        self.summary_label.setStyleSheet("color: #334155; font-weight: 600;")
        layout.addWidget(self.summary_label)

        controls = QHBoxLayout()
        self.start_button = QPushButton("开始识别")
        self.start_button.setProperty("variant", "secondary")
        self.start_button.clicked.connect(self.start)
        self.restart_button = QPushButton("重新识别")
        self.restart_button.setProperty("variant", "secondary")
        self.restart_button.clicked.connect(self.restart)
        self.restart_button.setVisible(self.restart_allowed)
        self.stop_button = QPushButton("停止")
        self.stop_button.setProperty("variant", "danger")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        controls.addWidget(self.start_button)
        controls.addWidget(self.restart_button)
        controls.addWidget(self.stop_button)
        controls.addStretch()
        self.hint_label = QLabel("拖动画面可划定检测区域，右键清除")
        self.hint_label.setStyleSheet("color: #64748b;")
        controls.addWidget(self.hint_label)
        layout.addLayout(controls)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status_label = QLabel("请选择输入并开始识别。")
        self.status_label.setStyleSheet("color: #475569;")
        layout.addWidget(self.status_label)
        self.storage_label = QLabel("记录将保存到本地 SQLite 与 data/captures。")
        self.storage_label.setStyleSheet("color: #64748b;")
        layout.addWidget(self.storage_label)

    def update_settings(self, settings: RecognitionSettings) -> None:
        self._settings = settings
        self.preview.set_region(settings.region)

    def _on_region_changed(self, region) -> None:
        if self._control is not None:
            self._control.set_region(region)
        self._settings = RecognitionSettings(**{**self._settings.__dict__, "region": region})

    def start(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        source = self.choose_source()
        if source is None:
            return
        self._current_source = source
        self._launch(source)

    def restart(self) -> None:
        if self._current_source is None:
            self.status_label.setText("请先选择输入文件。")
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._launch(self._current_source)

    def _launch(self, source) -> None:
        self._last_result = None
        self._last_annotated = None
        self._warning_count = 0
        self.summary_label.setText("检测目标 0 · 区域内违规人员 0 · 推理 -- ms")
        self.progress.setValue(0)
        self.status_label.setText("正在启动识别…")
        self.start_button.setEnabled(False)
        self.restart_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self._control = RunControl(self._settings.region)
        callbacks = RunCallbacks(
            frame=self._on_frame,
            warning=self._on_warning,
            record_changed=self._on_record_changed,
            storage_error=self._on_storage_error,
            progress=self._on_progress,
        )
        self._worker = RecognitionWorker(
            self._runner, self.mode, source, self._settings, callbacks, self._control
        )
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def stop(self) -> None:
        if self._control is not None:
            self._control.stop()
        self.status_label.setText("正在停止…")

    def stop_run(self) -> None:
        if self._control is not None:
            self._control.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(3000)

    def choose_source(self):
        raise NotImplementedError

    def _on_frame(self, result: DetectionResult) -> None:
        self._last_result = result
        annotated = draw_annotations(result.frame, result.detections, frozenset(), self._control.region if self._control else None)
        self._last_annotated = annotated
        self.preview.show_frame(annotated)
        self.summary_label.setText(
            f"检测目标 {len(result.detections)} · 区域内违规人员 {result.violation_count} · "
            f"推理 {result.inference_ms:.1f} ms"
        )

    def _on_warning(self, event: EventRecord) -> None:
        self._warning_count += 1
        level = event.alert_level
        self.status_label.setText(f"已保存{level.label if level else '预警'}记录，抓拍已写入 data/captures。")
        if self._settings.alert_sound:
            from PyQt5.QtMultimedia import QSoundEffect
            QSoundEffect.play()

    def _on_record_changed(self) -> None:
        pass

    def _on_storage_error(self, message: str) -> None:
        self.status_label.setText(message)
        QMessageBox.warning(self, "存储提示", message)

    def _on_progress(self, current: int, total: int, message: str) -> None:
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(current)
        else:
            self.progress.setRange(0, 0)
        self.status_label.setText(message)

    def _on_finished(self) -> None:
        self.start_button.setEnabled(True)
        self.restart_button.setEnabled(self.restart_allowed and self._current_source is not None)
        self.stop_button.setEnabled(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        if self._worker is not None:
            self.status_label.setText(self._worker.summary)
        self._worker = None
        self._control = None

    def _on_failed(self, message: str) -> None:
        self.start_button.setEnabled(True)
        self.restart_button.setEnabled(self.restart_allowed and self._current_source is not None)
        self.stop_button.setEnabled(False)
        self.status_label.setText(message)
        QMessageBox.warning(self, "识别失败", message)
        self._worker = None
        self._control = None
