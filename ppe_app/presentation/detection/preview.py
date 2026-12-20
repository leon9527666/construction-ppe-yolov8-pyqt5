import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QImage, QPainter, QPalette, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget


class DetectionPreview(QWidget):
    region_selected = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setToolTip("在画面上拖动鼠标左键划定检测区域，单击右键清除。")
        self._image = QImage()
        self._start = None
        self._end = None

    def set_frame(self, frame):
        pixels = np.ascontiguousarray(frame)
        height, width = pixels.shape[:2]
        self._image = QImage(pixels.data, width, height, pixels.strides[0], QImage.Format_BGR888).copy()
        self.update()

    def _image_rect(self):
        size = self._image.size().scaled(self.size(), Qt.KeepAspectRatio)
        return QRectF(
            (self.width() - size.width()) / 2,
            (self.height() - size.height()) / 2,
            size.width(),
            size.height(),
        )

    def _normalized_point(self, position):
        rect = self._image_rect()
        x = (position.x() - rect.x()) / rect.width()
        y = (position.y() - rect.y()) / rect.height()
        return QPointF(max(0.0, min(1.0, x)), max(0.0, min(1.0, y)))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.palette().brush(QPalette.Base))
        if self._image.isNull():
            painter.setPen(self.palette().color(QPalette.Text))
            painter.drawText(self.rect(), Qt.AlignCenter, "选择输入后显示检测画面")
            return

        rect = self._image_rect()
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(rect, self._image)
        if self._start is not None and self._end is not None:
            pen = QPen(self.palette().color(QPalette.Highlight), 2, Qt.DashLine)
            painter.setPen(pen)
            start = QPointF(rect.x() + self._start.x() * rect.width(), rect.y() + self._start.y() * rect.height())
            end = QPointF(rect.x() + self._end.x() * rect.width(), rect.y() + self._end.y() * rect.height())
            painter.drawRect(QRectF(start, end).normalized())

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.region_selected.emit(None)
            return
        if event.button() == Qt.LeftButton and not self._image.isNull() and self._image_rect().contains(event.localPos()):
            self._start = self._normalized_point(event.localPos())
            self._end = self._start
            self.update()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._start is not None:
            self._end = self._normalized_point(event.localPos())
            self.update()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._start is not None:
            rect = QRectF(self._start, self._normalized_point(event.localPos())).normalized()
            self._start = None
            self._end = None
            self.update()
            if rect.width() >= 0.01 and rect.height() >= 0.01:
                self.region_selected.emit((rect.left(), rect.top(), rect.right(), rect.bottom()))
            return
        super().mouseReleaseEvent(event)
