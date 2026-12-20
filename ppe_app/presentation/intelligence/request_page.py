import logging
from collections.abc import Callable

from PyQt5.QtCore import QThread
from PyQt5.QtWidgets import QComboBox, QWidget

from ppe_app.application.intelligence import IntelligenceError


logger = logging.getLogger(__name__)


def period_selector():
    combo = QComboBox()
    for days in (1, 7, 30):
        combo.addItem(f"最近 {days} 天", days)
    combo.setCurrentIndex(1)
    return combo


class _RequestThread(QThread):
    def __init__(self, request: Callable[[], str], parent):
        super().__init__(parent)
        self._request = request
        self.result = ""
        self.error = ""

    def run(self):
        try:
            self.result = self._request()
        except IntelligenceError as error:
            self.error = str(error)
        except Exception as error:
            logger.error("Intelligence request failed (%s)", type(error).__name__)
            self.error = "智能分析失败，请稍后重试。"


class RequestPage(QWidget):
    """Run one intelligence request at a time and update widgets on the GUI thread."""

    def __init__(self):
        super().__init__()
        self._worker = None

    def is_running(self):
        return self._worker is not None

    def _start_request(self, request: Callable[[], str]):
        if self.is_running():
            return
        self._worker = _RequestThread(request, self)
        self._worker.finished.connect(self._finish_request)
        self._set_busy(True)
        self._worker.start()

    def _finish_request(self):
        worker = self._worker
        self._worker = None
        self._set_busy(False)
        if worker.error:
            self._show_error(worker.error)
        else:
            self._show_result(worker.result)
        worker.deleteLater()
