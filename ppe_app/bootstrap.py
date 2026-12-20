import logging
import sys
from pathlib import Path

from PyQt5.QtWidgets import QApplication, QMessageBox

from ppe_app.application.intelligence import IntelligenceService
from ppe_app.application.recognition import RecognitionRunner
from ppe_app.application.settings import SettingsService
from ppe_app.infrastructure.deepseek import DeepSeekClient
from ppe_app.infrastructure.deepseek_credentials import load_api_key, save_api_key
from ppe_app.infrastructure.persistence import SqliteDatabase, SqliteEventRepository, SqliteSettingsRepository
from ppe_app.infrastructure.persistence.intelligence import SqliteRecognitionAnalytics
from ppe_app.infrastructure.vision.detector import OnnxDetector
from ppe_app.infrastructure.vision.image_io import write_image
from ppe_app.infrastructure.vision.media import OpenCvMedia
from ppe_app.presentation.labels import APP_TITLE
from ppe_app.presentation.main_window import MainWindow


PROJECT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_DIR / "models" / "yolov8s_4type.onnx"
DATA_DIR = PROJECT_DIR / "data"


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    try:
        detector = OnnxDetector(MODEL_PATH)
        database = SqliteDatabase(DATA_DIR)
        events = SqliteEventRepository(database, write_image)
        settings = SettingsService(SqliteSettingsRepository(database))
        runner = RecognitionRunner(detector, OpenCvMedia(), events)
        intelligence = IntelligenceService(SqliteRecognitionAnalytics(database), DeepSeekClient(load_api_key))
        window = MainWindow(runner, events, settings, MODEL_PATH, intelligence, save_api_key)
    except Exception:
        logging.getLogger(__name__).exception("Could not start PPE recognition")
        QMessageBox.critical(None, "应用启动失败", "请检查模型文件、运行环境和数据存储。")
        return 1

    window.show()
    return app.exec_()
