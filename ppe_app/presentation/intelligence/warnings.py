from functools import partial
import logging
from time import monotonic

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from ppe_app.application.ports import EventRepository
from ppe_app.domain.models import EventRecord

from ..labels import SOURCE_LABELS
from .request_page import RequestPage, period_selector


_AUTO_INTERVAL_SECONDS = 60
logger = logging.getLogger(__name__)


class SmartWarningsPage(RequestPage):
    def __init__(self, service, events: EventRepository):
        super().__init__()
        self._service = service
        self._events = events
        self._latest_alert = None
        self._last_auto_request = float("-inf")
        self._request_label = ""

        self.period = period_selector()
        self.analyze_button = QPushButton("分析最新预警")
        self.analyze_button.setEnabled(False)
        self.analyze_button.setToolTip("分析 SQLite 中最新的一条违规预警。")
        self.analyze_button.clicked.connect(self._analyze_latest)
        self.summary_button = QPushButton("汇总时段内预警")
        self.summary_button.clicked.connect(self._summarize)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("统计范围"))
        controls.addWidget(self.period)
        controls.addWidget(self.analyze_button)
        controls.addWidget(self.summary_button)
        controls.addStretch()

        self.auto_check = QCheckBox("自动分析新预警（每分钟最多一次）")
        self.auto_check.setToolTip("完整预警记录可在预警页查看。智能分析繁忙时不会排队。")
        self.latest = QLabel("暂无已保存的预警。识别到违规并保存后，可分析最新预警。")
        self.latest.setObjectName("latestAlert")
        self.latest.setTextFormat(Qt.PlainText)
        self.latest.setWordWrap(True)
        self.status = QLabel("统计范围用于时段汇总和历史参考。")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("分析结果将在这里显示。")

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.auto_check)
        layout.addWidget(self.latest)
        layout.addWidget(self.status)
        layout.addWidget(self.output, 1)
        self.refresh_latest_alert()

    def refresh_latest_alert(self):
        try:
            warnings = self._events.query(limit=1, violations_only=True)
        except Exception as error:
            logger.error("Could not load the latest warning (%s)", type(error).__name__)
            if self._latest_alert is None:
                self.latest.setText("暂时无法读取已保存的预警记录。")
            return
        self._set_latest_alert(warnings[0] if warnings else None)

    def _set_latest_alert(self, event: EventRecord | None):
        self._latest_alert = event
        self.analyze_button.setEnabled(event is not None and not self.is_running())
        level = event.alert_level if event else None
        self.latest.setProperty("alertLevel", level.value if level else "")
        self.latest.style().unpolish(self.latest)
        self.latest.style().polish(self.latest)
        if event is None:
            self.latest.setText("暂无已保存的预警。识别到违规并保存后，可分析最新预警。")
            return
        violations = "、".join(event.violation_types)
        source = SOURCE_LABELS.get(event.source_type, "识别")
        level_text = level.label if level else "预警"
        duration = f"，连续 {event.violation_seconds:g} 秒" if event.violation_seconds > 0 else ""
        self.latest.setText(
            f"最新预警 #{event.id}  {level_text}  {event.detected_at}  {source}  {violations}，"
            f"区域内 {event.violation_count} 人{duration}"
        )

    def accept_warning(self, event: EventRecord):
        previous = self._latest_alert
        if previous is not None and (event.detected_at, event.id) < (previous.detected_at, previous.id):
            return
        self._set_latest_alert(event)
        if not self.isEnabled() or self.is_running() or not self.auto_check.isChecked():
            return
        now = monotonic()
        if now - self._last_auto_request >= _AUTO_INTERVAL_SECONDS:
            self._last_auto_request = now
            self._analyze_latest()

    def _analyze_latest(self):
        if self._latest_alert is None or self.is_running():
            return
        event = self._latest_alert
        self._request_label = f"预警 #{event.id}"
        self._start_request(partial(self._service.analyze_alert, event, days=self.period.currentData()))

    def _summarize(self):
        if self.is_running():
            return
        self._request_label = f"{self.period.currentText()}预警汇总"
        self._start_request(partial(self._service.summarize, days=self.period.currentData()))

    def _set_busy(self, busy):
        self.period.setEnabled(not busy)
        self.summary_button.setEnabled(not busy)
        self.analyze_button.setEnabled(not busy and self._latest_alert is not None)
        if busy:
            self.output.clear()
            self.status.setText(f"正在分析 {self._request_label}…")

    def _show_result(self, result):
        self.output.setPlainText(result)
        self.status.setText(f"{self._request_label}分析完成。处置建议需经现场复核。")

    def _show_error(self, error):
        self.status.setText(f"{self._request_label}分析失败。{error}")
