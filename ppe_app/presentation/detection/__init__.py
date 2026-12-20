"""Detection pages and their shared preview/worker components."""

from .base_page import DetectionPage
from .batch_page import BatchDetectionPage
from .camera_page import CameraDetectionPage
from .photo_page import PhotoDetectionPage
from .video_page import VideoDetectionPage

__all__ = [
    "DetectionPage", "BatchDetectionPage", "CameraDetectionPage",
    "PhotoDetectionPage", "VideoDetectionPage",
]
