from __future__ import annotations

from PyQt5.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QWidget


class DetectionPreview(QWidget):
    """Display a frame and let the user draw a normalized detection region."""

    region_changed = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._region = None
        self._drawing = False
        self._start = QPoint()
        self._current = QPoint()
        self.setMinimumHeight(360)
        self.setMouseTracking(True)

    def show_frame(self, frame) -> None:
        import cv2

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width = rgb.shape[:2]
        image = QImage_from_array(rgb)
        self._pixmap = QPixmap.fromImage(image)
        self.update()

    def set_region(self, region) -> None:
        self._region = region
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(245, 247, 250))
        if self._pixmap is None:
            painter.setPen(QColor(100, 116, 139))
            painter.drawText(self.rect(), Qt.AlignCenter, "选择图片、视频或摄像头后在此显示画面")
            return

        scaled = self._pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        self._image_rect = QRect(x, y, scaled.width(), scaled.height())
        painter.drawPixmap(x, y, scaled)
        if self._region is not None:
            left, top, right, bottom = self._region
            rect = QRect(
                x + round(left * scaled.width()), y + round(top * scaled.height()),
                round((right - left) * scaled.width()), round((bottom - top) * scaled.height()),
            )
            painter.setPen(QPen(QColor(255, 170, 0), 2))
            painter.setBrush(QColor(255, 170, 0, 35))
            painter.drawRect(rect)
        if self._drawing:
            painter.setPen(QPen(QColor(255, 170, 0), 2, Qt.DashLine))
            painter.drawRect(QRect(self._start, self._current).normalized())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._pixmap is not None:
            self._drawing = True
            self._start = event.pos()
            self._current = event.pos()
        elif event.button() == Qt.RightButton:
            self._region = None
            self.region_changed.emit(None)
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._drawing:
            self._current = event.pos()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if not self._drawing or event.button() != Qt.LeftButton:
            return
        self._drawing = False
        rect = QRect(self._start, self._current).normalized()
        image_rect = getattr(self, "_image_rect", None)
        if image_rect is None or not image_rect.contains(rect.center()):
            self.update()
            return
        if rect.width() < 8 or rect.height() < 8:
            self.update()
            return
        left = max(0.0, min(1.0, (rect.left() - image_rect.left()) / image_rect.width()))
        top = max(0.0, min(1.0, (rect.top() - image_rect.top()) / image_rect.height()))
        right = max(0.0, min(1.0, (rect.right() - image_rect.left()) / image_rect.width()))
        bottom = max(0.0, min(1.0, (rect.bottom() - image_rect.top()) / image_rect.height()))
        if right - left < 0.01 or bottom - top < 0.01:
            self.update()
            return
        self._region = (left, top, right, bottom)
        self.region_changed.emit(self._region)
        self.update()


def QImage_from_array(rgb):
    from PyQt5.QtGui import QImage

    height, width, channels = rgb.shape
    return QImage(rgb.data, width, height, channels * width, QImage.Format_RGB888).copy()
