from pathlib import Path

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from ppe_app.domain.models import AlertLevel, EventRecord

from ..labels import SOURCE_LABELS

EVENT_HEADERS = ("时间", "等级", "来源", "文件 / 设备", "违规类型", "区域违规人数", "持续秒数", "抓拍")
LEVEL_COLORS = {
    AlertLevel.NOTICE: ("#dbeafe", "#1e40af"),
    AlertLevel.WARNING: ("#fef3c7", "#854d0e"),
    AlertLevel.CRITICAL: ("#fee2e2", "#991b1b"),
}
_CAPTURE_ROLE = Qt.UserRole
_ORDER_ROLE = Qt.UserRole + 1


def alert_level_filter() -> QComboBox:
    selector = QComboBox()
    selector.addItem("全部等级", None)
    for level in AlertLevel:
        selector.addItem(level.label, level.value)
    return selector


def selected_alert_level(selector: QComboBox) -> AlertLevel | None:
    value = selector.currentData()
    return AlertLevel(value) if value is not None else None


def event_source_name(event: EventRecord) -> str:
    return event.source_name if event.source_type == "camera" else Path(event.source_name).name


class EventTable(QTableWidget):
    def __init__(self):
        super().__init__(0, len(EVENT_HEADERS))
        self.setHorizontalHeaderLabels(EVENT_HEADERS)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(33)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self.cellDoubleClicked.connect(lambda row, _column: self.open_capture(row))

    def set_events(self, events: list[EventRecord]):
        self.clearSelection()
        self.setRowCount(len(events))
        for row, event in enumerate(events):
            self._set_event(row, event)

    def insert_recent_event(self, event: EventRecord, limit: int):
        order = (event.detected_at, event.id)
        for row in range(self.rowCount()):
            current = tuple(self.item(row, 0).data(_ORDER_ROLE))
            if order == current:
                return
            if order > current:
                break
        else:
            row = self.rowCount()

        if row < limit:
            self.insertRow(row)
            self._set_event(row, event)
            if self.rowCount() > limit:
                self.removeRow(limit)

    def _set_event(self, row: int, event: EventRecord):
        level = event.alert_level
        values = (
            event.detected_at,
            level.label if level else "—",
            SOURCE_LABELS.get(event.source_type, event.source_type),
            event_source_name(event),
            "、".join(event.violation_types) or "无违规",
            str(event.violation_count),
            f"{event.violation_seconds:.1f}" if level else "—",
            "有抓拍" if event.capture_path else "—",
        )
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            if column in (0, 1, 2, 5, 6, 7):
                item.setTextAlignment(Qt.AlignCenter)
            if column == 0:
                item.setData(_CAPTURE_ROLE, event.capture_path)
                item.setData(_ORDER_ROLE, (event.detected_at, event.id))
            elif column == 1 and level is not None:
                background, foreground = LEVEL_COLORS[level]
                item.setBackground(QColor(background))
                item.setForeground(QColor(foreground))
                font = QFont(self.font())
                font.setBold(True)
                item.setFont(font)
            self.setItem(row, column, item)

    def capture_at(self, row):
        item = self.item(row, 0) if row >= 0 else None
        return item.data(_CAPTURE_ROLE) if item is not None else None

    def capture_button(self):
        button = QPushButton("查看抓拍")
        button.setEnabled(False)
        button.clicked.connect(lambda: self.open_capture())
        self.itemSelectionChanged.connect(
            lambda: button.setEnabled(bool(self.selectedItems() and self.capture_at(self.currentRow())))
        )
        return button

    def open_capture(self, row=None):
        row = self.currentRow() if row is None else row
        filename = self.capture_at(row)
        if not filename:
            return
        if not Path(filename).is_file():
            QMessageBox.warning(self, "抓拍文件缺失", "找不到这条记录的抓拍图片。")
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(filename)):
            QMessageBox.warning(self, "无法打开抓拍", "无法打开这条记录的抓拍图片。")
