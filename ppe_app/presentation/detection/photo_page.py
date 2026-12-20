from .base_page import IMAGE_FILTER, DetectionPage


class PhotoPage(DetectionPage):
    mode = "image"

    def _source_actions(self):
        return (("选择图片", self._choose_picture),)

    def _choose_picture(self):
        self._choose_file("选择图片", IMAGE_FILTER)
