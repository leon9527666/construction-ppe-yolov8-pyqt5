from .base_page import DetectionPage


class CameraPage(DetectionPage):
    mode = "camera"
    restart_allowed = False

    def _source_actions(self):
        return (("启动摄像头", self._start_camera),)

    def _start_camera(self):
        self.start()

    def _prepare_source(self, source, settings):
        return int(settings.camera_index if source is None else source)

    def _describe_source(self, source):
        return f"摄像头 {source}"
