from collections.abc import Callable
from pathlib import Path

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QLabel, QMainWindow, QTabWidget

from ppe_app.application.intelligence import IntelligenceService
from ppe_app.application.ports import EventRepository
from ppe_app.application.recognition import RecognitionRunner
from ppe_app.application.settings import SettingsService
from ppe_app.domain.models import EventRecord, Region

from .detection import BatchPage, CameraPage, PhotoPage, VideoPage
from .intelligence import AssistantPage, SmartWarningsPage
from .labels import APP_TITLE, SOURCE_LABELS
from .pages.records import RecordsPage
from .pages.settings import SettingsPage
from .pages.warnings import WarningsPage
from .style import WINDOW_STYLE


DETECTION_TABS = (
    ("image", SOURCE_LABELS["image"] + "识别", PhotoPage),
    ("video", SOURCE_LABELS["video"] + "识别", VideoPage),
    ("camera", SOURCE_LABELS["camera"] + "识别", CameraPage),
    ("batch", SOURCE_LABELS["batch"] + "识别", BatchPage),
)


class MainWindow(QMainWindow):
    def __init__(
        self, runner: RecognitionRunner, events: EventRepository, settings: SettingsService,
        model_path: Path, intelligence: IntelligenceService, save_ai_key: Callable[[str], None]
    ):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setStyleSheet(WINDOW_STYLE)
        self.resize(1100, 720)
        self.setMinimumSize(850, 540)
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self._settings = settings
        self.settings_page = SettingsPage(settings, model_path, save_ai_key=save_ai_key)
        self.warnings_page = WarningsPage(events)
        self.smart_warnings_page = SmartWarningsPage(intelligence, events)
        self.assistant_page = AssistantPage(intelligence)
        self.records_page = RecordsPage(events)
        self.detection_pages = {}
        for mode, title, page_type in DETECTION_TABS:
            page = page_type(runner, settings.snapshot)
            page.warning.connect(self._record_warning)
            page.record_changed.connect(self._queue_records_refresh)
            page.region_selected.connect(self._save_drawn_region)
            self.tabs.addTab(page, title)
            self.detection_pages[mode] = page
        self.tabs.addTab(self.warnings_page, "预警")
        self.tabs.addTab(self.smart_warnings_page, "智能预警")
        self.tabs.addTab(self.records_page, "识别记录")
        self.tabs.addTab(self.assistant_page, "智能助手")
        self.tabs.addTab(self.settings_page, "设置")
        self.warnings_page.rules_requested.connect(lambda: self.tabs.setCurrentWidget(self.settings_page))
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.settings_page.region_changed.connect(self._update_live_region)

        self.warning_status = QLabel("本次预警 0 次")
        self.warning_status.setObjectName("alertStatus")
        self.statusBar().addPermanentWidget(self.warning_status)
        self.statusBar().showMessage("CPU 模型已就绪")
        self._refresh_records = QTimer(self)
        self._refresh_records.setSingleShot(True)
        self._refresh_records.setInterval(250)
        self._refresh_records.timeout.connect(self._refresh_visible_records)
        self._closing = False
        self._close_timer = QTimer(self)
        self._close_timer.setInterval(80)
        self._close_timer.timeout.connect(self._finish_close)

    def _on_tab_changed(self, index):
        page = self.tabs.widget(index)
        if page is self.records_page:
            self.records_page.refresh()
        elif page is self.warnings_page:
            self.warnings_page.refresh()
        elif page is self.smart_warnings_page:
            self.smart_warnings_page.refresh_latest_alert()

    def _record_warning(self, event: EventRecord):
        self.warnings_page.add_event(event)
        if not self._closing:
            self.smart_warnings_page.accept_warning(event)
        level = event.alert_level
        level_name = level.label if level else "预警"
        self.warning_status.setProperty("alertLevel", level.value if level else "")
        self.warning_status.style().unpolish(self.warning_status)
        self.warning_status.style().polish(self.warning_status)
        self.warning_status.setText(f"本次预警 {self.warnings_page.count} 次  ·  {level_name}")
        violations = "、".join(event.violation_types)
        self.statusBar().showMessage(f"{level_name}  {violations}，区域内 {event.violation_count} 人", 8000)
        if self._settings.snapshot().alert_sound and not self._closing:
            QApplication.beep()
        self._queue_records_refresh()

    def _queue_records_refresh(self):
        if self.tabs.currentWidget() is self.records_page and not self._refresh_records.isActive():
            self._refresh_records.start()

    def _refresh_visible_records(self):
        if self.tabs.currentWidget() is self.records_page:
            self.records_page.refresh()

    def _update_live_region(self, region: Region | None):
        for page in self.detection_pages.values():
            page.set_region(region)

    def _save_drawn_region(self, region: Region | None):
        if self.settings_page.apply_region_from_preview(region):
            message = "已保存检测区域" if region is not None else "已取消检测区域限制"
            self.statusBar().showMessage(message, 6000)
        else:
            self.statusBar().showMessage("无法保存检测区域，请查看设置页", 6000)

    def _intelligence_running(self):
        return self.smart_warnings_page.is_running() or self.assistant_page.is_running()

    def _finish_close(self):
        if not self._intelligence_running() and all(not page.is_running() for page in self.detection_pages.values()):
            self._close_timer.stop()
            self.close()

    def closeEvent(self, event):
        active_pages = [page for page in self.detection_pages.values() if page.is_running()]
        if not active_pages and not self._intelligence_running():
            super().closeEvent(event)
            return

        event.ignore()
        if not self._closing:
            self._closing = True
            for page in active_pages:
                page.stop()
            self.tabs.setEnabled(False)
            self.statusBar().showMessage("正在结束后台任务，请稍候…")
            self._close_timer.start()
