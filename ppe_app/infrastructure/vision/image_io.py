"""Read and write images using Unicode-safe filesystem APIs."""

from pathlib import Path

import cv2
import numpy as np


IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"})


def list_images(directory: Path) -> list[Path]:
    return sorted(
        (path for path in directory.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS),
        key=lambda path: path.name.casefold(),
    )


def read_image(path: str | Path) -> np.ndarray:
    image_path = Path(path)
    data = np.fromfile(image_path, dtype=np.uint8)
    if not data.size:
        raise ValueError(f"图片文件为空：{image_path}")
    try:
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    except cv2.error as error:
        raise ValueError(f"无法解码图片：{image_path}") from error
    if image is None:
        raise ValueError(f"无法解码图片：{image_path}")
    return image


def write_image(path: str | Path, frame: np.ndarray) -> None:
    image_path = Path(path)
    suffix = image_path.suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png"):
        raise ValueError("保存图片时请使用 .jpg、.jpeg 或 .png 扩展名。")
    try:
        ok, encoded = cv2.imencode(suffix, frame)
    except cv2.error as error:
        raise OSError(f"无法编码图片：{image_path}") from error
    if not ok:
        raise OSError(f"无法编码图片：{image_path}")
    image_path.write_bytes(encoded.tobytes())
