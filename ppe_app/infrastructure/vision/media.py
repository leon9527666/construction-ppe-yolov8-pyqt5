from __future__ import annotations

from pathlib import Path

from .image_io import read_image
from .video_io import OpenCvCapture


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


class OpenCvMedia:
    def read_image(self, path: Path):
        return read_image(path)

    def open_capture(self, source: str | int):
        return OpenCvCapture(source)

    def list_images(self, directory: Path) -> list[Path]:
        if not directory.is_dir():
            raise ValueError("批量识别路径必须是图片文件夹。")
        return sorted(
            path for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        )
