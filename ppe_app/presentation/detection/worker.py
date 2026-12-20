from __future__ import annotations

from PyQt5.QtCore import QThread, pyqtSignal

from ppe_app.application.recognition import RecognitionError, RecognitionRunner
from ppe_app.application.run_support import RunCallbacks, RunControl
from ppe_app.domain.models import RecognitionMode, RecognitionSettings


class RecognitionWorker(QThread):
    failed = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(
        self,
        runner: RecognitionRunner,
        mode: RecognitionMode,
        source,
        settings: RecognitionSettings,
        callbacks: RunCallbacks,
        control: RunControl,
    ):
        super().__init__()
        self._runner = runner
        self._mode = mode
        self._source = source
        self._settings = settings
        self._callbacks = callbacks
        self._control = control
        self.summary = "识别已结束。"

    def run(self) -> None:
        try:
            self.summary = self._runner.run(
                self._mode, self._source, self._settings, self._callbacks, self._control
            )
        except RecognitionError as error:
            self.failed.emit(str(error))
        except Exception:
            self.failed.emit("识别过程中发生未预期错误，请查看日志。")
        finally:
            self.finished.emit()
