import logging
from threading import Lock

from PyQt5.QtCore import QThread, pyqtSignal

from ppe_app.application.recognition import RecognitionError, RunCallbacks, RunControl


logger = logging.getLogger(__name__)


class RecognitionThread(QThread):
    """Bridge a recognition run to Qt without queuing every video frame."""

    warning = pyqtSignal(object)
    record_changed = pyqtSignal()
    storage_error = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)
    status = pyqtSignal(str)

    def __init__(self, runner, mode, source, settings, parent=None):
        super().__init__(parent)
        self._runner = runner
        self._mode = mode
        self._source = source
        self._settings = settings
        self._control = RunControl(settings.region)
        self._frame_lock = Lock()
        self._latest_frame = None

    def stop(self):
        self._control.stop()

    def set_region(self, region):
        self._control.set_region(region)

    def take_frame(self):
        with self._frame_lock:
            frame = self._latest_frame
            self._latest_frame = None
            return frame

    def _publish_frame(self, result):
        with self._frame_lock:
            self._latest_frame = result

    def run(self):
        callbacks = RunCallbacks(
            frame=self._publish_frame,
            warning=self.warning.emit,
            record_changed=self.record_changed.emit,
            storage_error=self.storage_error.emit,
            progress=self.progress.emit,
        )
        try:
            message = self._runner.run(self._mode, self._source, self._settings, callbacks, self._control)
        except RecognitionError as error:
            message = f"识别失败。{error}"
        except Exception:
            logger.exception("Recognition failed")
            message = "识别失败。请检查输入文件或设备后重试。"
        self.status.emit(message)
