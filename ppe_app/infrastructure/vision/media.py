"""Media adapter supplied to application recognition jobs."""

from .image_io import list_images, read_image
from .video_io import open_capture


class OpenCvMedia:
    list_images = staticmethod(list_images)
    read_image = staticmethod(read_image)
    open_capture = staticmethod(open_capture)
