from pathlib import Path

from PyQt5.QtWidgets import QFileDialog

from .base_page import IMAGE_FILTER, DetectionPage


class BatchPage(DetectionPage):
    mode = "batch"

    def _source_actions(self):
        return (("选择多张图片", self._choose_images), ("选择图片文件夹", self._choose_folder))

    def _choose_images(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择多张图片", "", IMAGE_FILTER)
        if paths:
            self.start(paths)

    def _choose_folder(self):
        directory = QFileDialog.getExistingDirectory(self, "选择图片文件夹")
        if directory:
            self.start(directory)

    def _prepare_source(self, source, settings):
        if source is None:
            return None
        if not isinstance(source, (str, Path)):
            return tuple(Path(path).resolve() for path in source)
        path = Path(source).resolve()
        return (path,) if path.is_file() else path

    def _describe_source(self, source):
        return f"已选择 {len(source)} 张图片" if isinstance(source, tuple) else "已选择图片文件夹"
