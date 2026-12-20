from collections.abc import Callable
from pathlib import Path

from PyQt5.QtCore import QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ppe_app.application.recognition import RecognitionRunner
from ppe_app.domain.models import RecognitionMode, RecognitionSettings, Region

from .preview import DetectionPreview
from .worker import RecognitionThread


IMAGE_FILTER = "图像文件 (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff);;所有文件 (*)"


class DetectionPage(QWidget):
    """Shared preview, progress, and job controls for a single source type."""

    warning = pyqtSignal(object)
    record_changed = pyqtSignal()
    region_selected = pyqtSignal(object)

    mode: RecognitionMode
    restart_allowed = True

    def __init__(
        self, runner: RecognitionRunner, get_settings: Callable[[], RecognitionSettings], parent=None,
    ):
        super().__init__(parent)
        self._runner = runner
        self._get_settings = get_settings
        self._worker = None
        self._source = None

        self._preview = DetectionPreview()
        self._preview.region_selected.connect(self.region_selected)
        self._status = QLabel("等待开始识别。")
        self._status.setWordWrap(True)
        self._summary = QLabel("检测目标 0    区域内违规人员 0")
        self._summary.setWordWrap(True)
        self._storage_status = QLabel()
        self._storage_status.setWordWrap(True)
        self._source_label = QLabel()
        self._source_label.setWordWrap(True)
        self._source_label.hide()
        self._progress = QProgressBar()
        self._progress.hide()

        buttons = QHBoxLayout()
        self._start_buttons = []
        for caption, action in self._source_actions():
            button = QPushButton(caption)
            button.clicked.connect(action)
            self._start_buttons.append(button)
            buttons.addWidget(button)

        self._restart_button = None
        if self.restart_allowed:
            self._restart_button = QPushButton("重新识别")
            self._restart_button.setEnabled(False)
            self._restart_button.clicked.connect(self._restart)
            buttons.addWidget(self._restart_button)

        self._stop_button = QPushButton("停止")
        self._stop_button.setEnabled(False)
        self._stop_button.clicked.connect(self.stop)
        buttons.addWidget(self._stop_button)
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(buttons)
        layout.addWidget(self._source_label)
        layout.addWidget(self._preview, 1)
        layout.addWidget(QLabel("拖动画面可划定检测区域，右键清除。"))
        layout.addWidget(self._summary)
        layout.addWidget(self._progress)
        layout.addWidget(self._status)
        layout.addWidget(self._storage_status)

        self._refresh = QTimer(self)
        self._refresh.setInterval(35)
        self._refresh.timeout.connect(self._show_latest_frame)

    def _choose_file(self, title, file_filter):
        path, _ = QFileDialog.getOpenFileName(self, title, "", file_filter)
        if path:
            self.start(path)

    def _prepare_source(self, source, settings):
        return Path(source).resolve() if source is not None else None

    def _describe_source(self, source):
        return ""

    def _restart(self):
        if self._source is not None:
            self.start(self._source)

    def _set_running(self, running):
        for button in self._start_buttons:
            button.setEnabled(not running)
        self._stop_button.setEnabled(running)
        if self._restart_button is not None:
            self._restart_button.setEnabled(not running and self._source is not None)

    def start(self, source=None):
        if self._worker is not None:
            return False
        settings = self._get_settings()
        source = self._prepare_source(source, settings)
        if source is None:
            return False

        self._source = source
        self._storage_status.clear()
        self._summary.setText("检测目标 0    区域内违规人员 0")
        description = self._describe_source(source)
        self._source_label.setText(description)
        self._source_label.setVisible(bool(description))
        self._status.setText("正在启动识别。")
        self._progress.hide()

        worker = RecognitionThread(self._runner, self.mode, source, settings, self)
        worker.warning.connect(self._on_warning, Qt.QueuedConnection)
        worker.record_changed.connect(self._on_record_changed, Qt.QueuedConnection)
        worker.storage_error.connect(self._storage_status.setText, Qt.QueuedConnection)
        worker.progress.connect(self._show_progress, Qt.QueuedConnection)
        worker.status.connect(self._status.setText, Qt.QueuedConnection)
        worker.finished.connect(self._finished, Qt.QueuedConnection)
        self._worker = worker
        self._set_running(True)
        self._refresh.start()
        worker.start()
        return True

    def stop(self):
        if self.is_running():
            self._worker.stop()
            self._stop_button.setEnabled(False)
            self._status.setText("正在停止识别。")

    def is_running(self):
        return self._worker is not None and self._worker.isRunning()

    def set_region(self, region: Region | None):
        if self._worker is not None:
            self._worker.set_region(region)

    @pyqtSlot(object)
    def _on_warning(self, event):
        self.warning.emit(event)

    @pyqtSlot()
    def _on_record_changed(self):
        self.record_changed.emit()

    @pyqtSlot(int, int, str)
    def _show_progress(self, current, total, message):
        if total > 0:
            self._progress.setRange(0, max(current, total))
            self._progress.setValue(current)
            self._progress.show()
        self._status.setText(message)

    @pyqtSlot()
    def _show_latest_frame(self):
        if self._worker is None:
            return
        snapshot = self._worker.take_frame()
        if snapshot is None:
            return
        result = snapshot
        self._preview.set_frame(result.frame)
        summary = f"检测目标 {len(result.detections)}    区域内违规人员 {result.violation_count}"
        if result.violation_types:
            summary += f"    检测到 {'、'.join(result.violation_types)}"
        if result.inference_ms is not None:
            summary += f"    推理 {result.inference_ms:.0f} ms"
        self._summary.setText(summary)

    @pyqtSlot()
    def _finished(self):
        self._refresh.stop()
        self._show_latest_frame()
        worker = self._worker
        self._worker = None
        self._set_running(False)
        worker.deleteLater()
