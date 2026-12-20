import logging

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ppe_app.application.ports import EventRepository
from ppe_app.domain.models import EventRecord

from ..widgets.event_table import EventTable, alert_level_filter, selected_alert_level


WARNING_LIMIT = 100
logger = logging.getLogger(__name__)


class WarningsPage(QWidget):
    rules_requested = pyqtSignal()

    def __init__(self, events: EventRepository):
        super().__init__()
        self._events = events
        self.count = 0
        self.level_filter = alert_level_filter()
        self.level_filter.currentIndexChanged.connect(self.refresh)
        refresh_button = QPushButton("刷新")
        refresh_button.clicked.connect(self.refresh)
        rules_button = QPushButton("预警规则")
        rules_button.clicked.connect(self.rules_requested)
        filters = QHBoxLayout()
        filters.addWidget(self.level_filter)
        filters.addWidget(refresh_button)
        filters.addStretch()
        filters.addWidget(rules_button)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.table = EventTable()
        footer = QHBoxLayout()
        footer.addWidget(self.summary, 1)
        footer.addWidget(self.table.capture_button())

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(footer)
        self.refresh()

    def refresh(self):
        try:
            events = self._events.query(
                limit=WARNING_LIMIT, violations_only=True, alert_level=selected_alert_level(self.level_filter)
            )
        except Exception:
            logger.exception("Could not query warnings")
            self.summary.setText("无法读取已保存的预警记录。")
            return

        self.table.set_events(events)
        self._update_summary()

    def add_event(self, event: EventRecord):
        self.count += 1
        level = selected_alert_level(self.level_filter)
        if level is None or level == event.alert_level:
            self.table.insert_recent_event(event, WARNING_LIMIT)
            self._update_summary()

    def _update_summary(self):
        count = self.table.rowCount()
        if count == WARNING_LIMIT:
            self.summary.setText(f"显示最近 {WARNING_LIMIT} 条匹配的预警。")
        else:
            self.summary.setText(f"共 {count} 条预警。")
