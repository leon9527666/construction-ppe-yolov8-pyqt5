from .base_page import DetectionPage


VIDEO_FILTER = "视频文件 (*.mp4 *.avi *.mov *.mkv *.wmv *.m4v *.webm);;所有文件 (*)"


class VideoPage(DetectionPage):
    mode = "video"

    def _source_actions(self):
        return (("选择视频", self._choose_video),)

    def _choose_video(self):
        self._choose_file("选择视频", VIDEO_FILTER)
