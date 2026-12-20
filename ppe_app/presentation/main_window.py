from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ppe_app.application.intelligence import AssistantService, SmartWarningsService
from ppe_app.application.recognition import RecognitionRunner
from ppe_app.application.settings import SettingsService
from ppe_app.domain.models import Region

from .detection import BatchPage, CameraPage, PhotoPage, VideoPage
from .intelligence import AssistantPage, SmartWarningsPage
from .labels import APP_TITLE, SOURCE_LABELS
from .pages.records import RecordsPage
from .pages.settings import SettingsPage
from .pages.warnings import WarningsPage
from .style import WINDOW_STYLE


class MainWindow(QMainWindow):
    def __init__(
        self,
        runner: RecognitionRunner,
        settings_service: SettingsService,
        assistant_service: AssistantService,
        warnings_service: SmartWarningsService,
    ):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 820)
        self.setMinimumSize(1080, 700)
        self.setStyleSheet(WINDOW_STYLE)

        self._settings_service = settings_service
        self._runner = runner
        self._active_region: Region | None = None
        self._detection_pages: dict[str, object] = {}

        self._tabs = QTabWidget()
        self._tabs.setDocumentMode(True)
        self._tabs.currentChanged.connect(self._on_tab_changed)

        self._photo_page = PhotoPage(runner, settings_service.get)
        self._video_page = VideoPage(runner, settings_service.get)
        self._camera_page = CameraPage(runner, settings_service.get)
        self._batch_page = BatchPage(runner, settings_service.get)
        for mode, page in (
            ("image", self._photo_page),
            ("video", self._video_page),
            ("camera", self._camera_page),
            ("batch", self._batch_page),
        ):
            page.region_selected.connect(self._set_region)
            page.record_changed.connect(self._refresh_records)
            self._detection_pages[mode] = page

        self._warnings_page = WarningsPage()
        self._records_page = RecordsPage()
        self._smart_warnings_page = SmartWarningsPage(warnings_service)
        self._assistant_page = AssistantPage(assistant_service)
        self._settings_page = SettingsPage(settings_service)

        self._tabs.addTab(self._photo_page, SOURCE_LABELS["image"] + "识别")
        self._tabs.addTab(self._video_page, SOURCE_LABELS["video"] + "识别")
        self._tabs.addTab(self._camera_page, SOURCE_LABELS["camera"] + "识别")
        self._tabs.addTab(self._batch_page, SOURCE_LABELS["batch"] + "识别")
        self._tabs.addTab(self._warnings_page, "预警")
        self._tabs.addTab(self._smart_warnings_page, "智能预警")
        self._tabs.addTab(self._records_page, "识别记录")
        self._tabs.addTab(self._assistant_page, "智能助手")
        self._tabs.addTab(self._settings_page, "设置")

        content = QWidget()
        content.setObjectName("ppeContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.addWidget(self._tabs)
        self.setCentralWidget(content)

        self._alert_status = QLabel("本次预警 0 次")
        self._alert_status.setObjectName("alertStatus")
        self._alert_status.setProperty("alertLevel", "notice")
        self.statusBar().addPermanentWidget(self._alert_status)

        self._warnings_page.warning_received.connect(self._on_warning)
        self._records_page.records_changed.connect(self._refresh_warnings)
        self._smart_warnings_page.warnings_changed.connect(self._refresh_warnings)
        self._settings_page.settings_saved.connect(self._on_settings_saved)
        self._refresh_records()
        self._refresh_warnings()

    def _on_tab_changed(self, index: int) -> None:
        widget = self._tabs.widget(index)
        if widget is self._records_page:
            self._refresh_records()
        elif widget is self._warnings_page:
            self._refresh_warnings()
        elif widget is self._smart_warnings_page:
            self._smart_warnings_page.refresh()
        elif widget is self._assistant_page:
            self._assistant_page.refresh()

    def _set_region(self, region) -> None:
        self._active_region = region
        for page in self._detection_pages.values():
            page.set_region(region)

    def _on_warning(self, event) -> None:
        self._warnings_page.add_event(event)
        self._refresh_warnings()

    def _refresh_records(self) -> None:
        self._records_page.refresh()

    def _refresh_warnings(self) -> None:
        events = self._warnings_page.events()
        self._alert_status.setText(f"本次预警 {len(events)} 次")
        level = events[0].alert_level.value if events else "notice"
        self._alert_status.setProperty("alertLevel", level)
        self._alert_status.style().unpolish(self._alert_status)
        self._alert_status.style().polish(self._alert_status)

    def _on_settings_saved(self) -> None:
        for page in self._detection_pages.values():
            page.set_region(self._active_region)

    def closeEvent(self, event) -> None:
        for page in self._detection_pages.values():
            if page.is_running():
                page.stop()
        super().closeEvent(event)
