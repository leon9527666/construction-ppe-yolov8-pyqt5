from dataclasses import asdict, fields
from math import isfinite

from ppe_app.domain.models import RecognitionSettings

from .ports import SettingsRepository


class SettingsService:
    def __init__(self, repository: SettingsRepository):
        self._repository = repository
        saved = repository.load_settings()
        values = {field.name: saved[field.name] for field in fields(RecognitionSettings) if field.name in saved}
        if values.get("region") is not None:
            values["region"] = tuple(values["region"])
        self._current = RecognitionSettings(**values)

    def snapshot(self) -> RecognitionSettings:
        return self._current

    def save(self, settings: RecognitionSettings) -> None:
        if settings.region is not None:
            left, top, right, bottom = settings.region
            if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
                raise ValueError("检测区域须为有效矩形，坐标范围为 0% 至 100%。")
        notice = settings.alert_notice_people
        warning = settings.alert_warning_people
        duration = settings.alert_critical_seconds
        if type(notice) is not int or notice < 1:
            raise ValueError("提示级违规人数须为大于或等于 1 的整数。")
        if type(warning) is not int or warning <= notice:
            raise ValueError("警告级违规人数须大于提示级人数。")
        if type(duration) not in (float, int) or not isfinite(duration) or duration <= 0:
            raise ValueError("严重级持续时间须大于 0 秒。")
        self._repository.save_settings(asdict(settings))
        self._current = settings
