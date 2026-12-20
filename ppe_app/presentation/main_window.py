from __future__ import annotations

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QMainWindow, QMessageBox, QTabWidget

from ppe_app.application.intelligence import IntelligenceService
from ppe_app.application.recognition import RecognitionRunner
from ppe_app.application.settings import SettingsService
from ppe_app.domain.models import AlertLevel, EventRecord
from ppe_app.infrastructure.persistence.events import SqliteEventRepository
from ppe_app.presentation.detection.batch_page import BatchDetectionPage
from ppe_app.presentation.detection.camera_page import CameraDetectionPage
from ppe_app.presentation.detection.photo_page import PhotoDetectionPage
from ppe_app.presentation.detection.video_page import VideoDetectionPage
from ppe_app.presentation.intelligence.assistant import AssistantPage
from ppe_app.presentation.intelligence.warnings import IntelligenceWarningsPage
from ppe_app.presentation.labels import APP_TITLE
from ppe_app.presentation.pages.records import RecordsPage
from ppe_app.presentation.pages.settings import SettingsPage
from ppe_app.presentation.pages.warnings import WarningsPage
from ppe_app.presentation.style import APP_STYLE


class MainWindow(QMainWindow):
    def __init__(
        self,
        runner: RecognitionRunner,
        events: SqliteEventRepository,
        settings: SettingsService,
        model_path,
        intelligence: IntelligenceService,
        save_api_key,
    ):
        super().__init__()
        self._events = events
        self._settings = settings
        self._warning_count = 0
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 820)
        self.setStyleSheet(APP_STYLE)

        self.tabs = QTabWidget()
        self.photo_page = PhotoDetectionPage(runner, events, settings)
        self.video_page = VideoDetectionPage(runner, events, settings)
        self.camera_page = CameraDetectionPage(runner, events, settings)
        self.batch_page = BatchDetectionPage(runner, events, settings)
        self.warnings_page = WarningsPage(events)
        self.intelligence_warnings_page = IntelligenceWarningsPage(events, intelligence)
        self.records_page = RecordsPage(events)
        self.settings_page = SettingsPage(settings, model_path, save_api_key)
        self.assistant_page = AssistantPage(events, intelligence)
        for page, title in [
            (self.photo_page, "照片识别"),
            (self.video_page, "视频识别"),
            (self.camera_page, "摄像头识别"),
            (self.batch_page, "批量识别"),
            (self.warnings_page, "预警"),
            (self.intelligence_warnings_page, "智能预警"),
            (self.records_page, "识别记录"),
            (self.assistant_page, "智能助手"),
            (self.settings_page, "设置"),
        ]:
            self.tabs.addTab(page, title)
        self.setCentralWidget(self.tabs)
        self.statusBar().showMessage("就绪")
        self.statusBar().setStyleSheet("QStatusBar { color: #475569; }")
        self.settings_page.settings_saved.connect(self._refresh_detection_settings)
        self.warnings_page.rule_requested.connect(lambda: self.tabs.setCurrentWidget(self.settings_page))
        self.intelligence_warnings_page.records_changed.connect(self.records_page.reload)
        self.records_page.records_changed.connect(self.warnings_page.reload)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        QTimer.singleShot(0, self._refresh_detection_settings)

    def _on_tab_changed(self, index: int) -> None:
        page = self.tabs.widget(index)
        if page in (self.warnings_page, self.intelligence_warnings_page, self.records_page):
            page.reload()

    def _refresh_detection_settings(self) -> None:
        settings = self._settings.snapshot()
        for page in (self.photo_page, self.video_page, self.camera_page, self.batch_page):
            page.update_settings(settings)

    def on_warning(self, event: EventRecord) -> None:
        self._warning_count += 1
        level = event.alert_level or AlertLevel.NOTICE
        self.statusBar().showMessage(f"本次预警 {self._warning_count} 次 · {level.label}", 8000)
        self.warnings_page.reload()
        self.records_page.reload()

    def on_record_changed(self) -> None:
        self.warnings_page.reload()
        self.records_page.reload()

    def on_storage_error(self, message: str) -> None:
        self.statusBar().showMessage(message, 10000)
        QMessageBox.warning(self, "存储提示", message)

    def closeEvent(self, event) -> None:
        for page in (self.photo_page, self.video_page, self.camera_page, self.batch_page):
            page.stop_run()
        super().closeEvent(event)
