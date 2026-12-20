import csv
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from ppe_app.application.ports import EventRepository
from ppe_app.domain.models import EventRecord

from ..labels import SOURCE_LABELS
from ..widgets.event_table import (
    EVENT_HEADERS, EventTable, alert_level_filter, event_source_name, selected_alert_level,
)

RECORD_LIMIT = 500
logger = logging.getLogger(__name__)


def _csv_text(value: str) -> str:
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _write_records_csv(path: Path, events: list[EventRecord]):
    with NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as handle:
        temporary_path = Path(handle.name)
        try:
            writer = csv.writer(handle)
            writer.writerow((*EVENT_HEADERS[:-1], "抓拍文件"))
            for event in events:
                writer.writerow((
                    event.detected_at,
                    event.alert_level.label if event.alert_level else "",
                    _csv_text(SOURCE_LABELS.get(event.source_type, event.source_type)),
                    _csv_text(event_source_name(event)),
                    _csv_text("、".join(event.violation_types) or "无违规"),
                    event.violation_count,
                    round(event.violation_seconds, 3) if event.alert_level else "",
                    _csv_text(Path(event.capture_path).name if event.capture_path else ""),
                ))
            handle.close()
            temporary_path.replace(path)
        finally:
            handle.close()
            temporary_path.unlink(missing_ok=True)


class RecordsPage(QWidget):
    def __init__(self, events: EventRepository):
        super().__init__()
        self._events = events
        self.date_filter = QCheckBox("限定日期")
        now = QDate.currentDate()
        self.start_date = self._date_edit(now.addDays(-30))
        self.end_date = self._date_edit(now)
        self.date_filter.toggled.connect(self.start_date.setEnabled)
        self.date_filter.toggled.connect(self.end_date.setEnabled)

        self.source_filter = QComboBox()
        self.source_filter.addItem("全部来源", None)
        for key, label in SOURCE_LABELS.items():
            self.source_filter.addItem(label, key)
        self.level_filter = alert_level_filter()
        self.violations_only = QCheckBox("仅显示违规")
        self.keyword = QLineEdit()
        self.keyword.setPlaceholderText("文件名、设备或违规类型")
        self.keyword.returnPressed.connect(self.refresh)
        find_button = QPushButton("查询")
        find_button.clicked.connect(self.refresh)

        filters = QHBoxLayout()
        filters.addWidget(self.date_filter)
        filters.addWidget(self.start_date)
        filters.addWidget(QLabel("至"))
        filters.addWidget(self.end_date)
        filters.addWidget(self.source_filter)
        filters.addWidget(self.level_filter)
        filters.addWidget(self.violations_only)
        filters.addWidget(self.keyword, 1)
        filters.addWidget(find_button)

        self.table = EventTable()
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        export_button = QPushButton("导出 CSV")
        export_button.clicked.connect(self.export_csv)
        footer = QHBoxLayout()
        footer.addWidget(self.summary, 1)
        footer.addWidget(self.table.capture_button())
        footer.addWidget(export_button)

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(footer)

    @staticmethod
    def _date_edit(value):
        date = QDateEdit(value)
        date.setCalendarPopup(True)
        date.setDisplayFormat("yyyy-MM-dd")
        date.setEnabled(False)
        return date

    def _load_events(self, limit: int | None) -> list[EventRecord] | None:
        start = end = None
        if self.date_filter.isChecked():
            start = self.start_date.date().toPyDate()
            end = self.end_date.date().toPyDate()
            if start > end:
                self.summary.setText("开始日期须在结束日期之前或与其相同。")
                return None
        try:
            return self._events.query(
                start=start,
                end=end,
                source_type=self.source_filter.currentData(),
                keyword=self.keyword.text().strip() or None,
                limit=limit,
                violations_only=self.violations_only.isChecked(),
                alert_level=selected_alert_level(self.level_filter),
            )
        except Exception:
            logger.exception("Could not query recognition records")
            self.summary.setText("查询失败，请检查记录数据库是否可用。")
            return None

    def refresh(self):
        events = self._load_events(RECORD_LIMIT)
        if events is None:
            return
        self.table.set_events(events)
        if len(events) == RECORD_LIMIT:
            self.summary.setText(f"显示最近 {RECORD_LIMIT} 条识别记录。导出包含全部匹配记录。")
        else:
            self.summary.setText(f"共 {len(events)} 条识别记录。")

    def export_csv(self):
        events = self._load_events(None)
        if events is None:
            return
        if not events:
            self.summary.setText("当前筛选没有可导出的记录。")
            return

        default_name = f"识别记录_{QDate.currentDate().toString('yyyyMMdd')}.csv"
        filename, _ = QFileDialog.getSaveFileName(self, "导出识别记录", default_name, "CSV 文件 (*.csv)")
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".csv")
        try:
            _write_records_csv(path, events)
        except OSError:
            logger.exception("Could not export recognition records")
            self.summary.setText("导出失败，请检查目标文件是否被占用及文件夹是否可写。")
            return
        self.summary.setText(f"已导出 {len(events)} 条记录至 {path.name}。")
