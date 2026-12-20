import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QPushButton,
    QInputDialog, QLineEdit, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ppe_app.application.settings import SettingsService
from ppe_app.domain.models import RecognitionSettings, Region


logger = logging.getLogger(__name__)


class SettingsPage(QWidget):
    region_changed = pyqtSignal(object)

    def __init__(
        self, settings: SettingsService, model_path: Path, *, save_ai_key: Callable[[str], None]
    ):
        super().__init__()
        self._settings = settings
        self._save_ai_key = save_ai_key

        self.confidence = self._decimal(0.01, 1.0, 0.05)
        self.iou = self._decimal(0.01, 1.0, 0.05)
        self.cooldown = self._decimal(0.0, 300.0, 1.0)
        self.cooldown.setSuffix(" 秒")
        self.camera_index = QSpinBox()
        self.camera_index.setRange(0, 32)
        self.alert_sound = QCheckBox("启用声音告警")
        self.alert_sound.setToolTip("每次生成预警记录时播放系统提示音。")

        general = QGroupBox("识别设置")
        general_form = QFormLayout(general)
        general_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        model_name = QLabel(model_path.name)
        general_form.addRow("模型", model_name)
        general_form.addRow("推理设备", QLabel("CPU"))
        general_form.addRow("置信度阈值", self.confidence)
        general_form.addRow("NMS IoU 阈值", self.iou)
        general_form.addRow("摄像头编号", self.camera_index)
        ai_key_button = QPushButton("设置 API Key")
        ai_key_button.clicked.connect(self._edit_ai_key)
        general_form.addRow("DeepSeek", ai_key_button)

        alerts = QGroupBox("多级预警规则")
        alert_form = QFormLayout(alerts)
        alert_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.notice_people = QSpinBox()
        self.notice_people.setRange(1, 999)
        self.notice_people.setSuffix(" 人")
        self.warning_people = QSpinBox()
        self.warning_people.setRange(2, 1000)
        self.warning_people.setSuffix(" 人")
        self.critical_seconds = self._decimal(0.1, 3600.0, 1.0)
        self.critical_seconds.setSuffix(" 秒")
        alert_form.addRow("提示：区域违规人数达到", self.notice_people)
        alert_form.addRow("警告：区域违规人数达到", self.warning_people)
        alert_form.addRow("严重：区域违规连续达到", self.critical_seconds)
        alert_form.addRow("视频与摄像头重复预警间隔", self.cooldown)
        alert_form.addRow("声音", self.alert_sound)

        region_group = QGroupBox("检测区域")
        region_layout = QVBoxLayout(region_group)
        self.region_enabled = QCheckBox("启用矩形检测区域")
        region_layout.addWidget(self.region_enabled)
        region_note = QLabel("在识别画面的预览中拖出矩形，或填写下方坐标。坐标按画面宽高的百分比计算。")
        region_note.setWordWrap(True)
        region_layout.addWidget(region_note)
        coordinates = QHBoxLayout()
        self.region_fields = []
        for title in ("左", "上", "右", "下"):
            field = self._decimal(0.0, 100.0, 1.0)
            field.setSuffix(" %")
            self.region_fields.append(field)
            self.region_enabled.toggled.connect(field.setEnabled)
            coordinates.addWidget(QLabel(title))
            coordinates.addWidget(field)
        coordinates.addStretch()
        region_layout.addLayout(coordinates)

        save_button = QPushButton("保存设置")
        save_button.setObjectName("saveRecognitionSettings")
        save_button.clicked.connect(self.save)
        reset_button = QPushButton("恢复默认值")
        reset_button.clicked.connect(self.reset)
        self.message = QLabel("识别参数在下次开始识别时生效。")
        self.message.setWordWrap(True)
        actions = QHBoxLayout()
        actions.addWidget(save_button)
        actions.addWidget(reset_button)
        actions.addWidget(self.message, 1)

        panels = QHBoxLayout()
        panels.addWidget(general, 1)
        panels.addWidget(alerts, 1)
        rule_note = QLabel("严重按视频或摄像头画面连续计时，违规中断时重新计时。预警升级立即提示并抓拍。")
        rule_note.setObjectName("fieldHelp")
        rule_note.setWordWrap(True)
        content = QWidget()
        content.setObjectName("ppeContent")
        content_layout = QVBoxLayout(content)
        content_layout.addLayout(panels)
        content_layout.addWidget(rule_note)\n        content_layout.addWidget(region_group)
        content_layout.addLayout(actions)
        content_layout.addStretch()
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        self._populate(self._settings.snapshot())

    def _edit_ai_key(self):
        key, accepted = QInputDialog.getText(
            self, "DeepSeek API Key", "输入要保存的 API Key", QLineEdit.Password
        )
        if accepted:
            try:
                self._save_ai_key(key)
            except ValueError as error:
                self.message.setText(str(error))
            except OSError:
                self.message.setText("无法通过 Windows 保存密钥，可通过 DEEPSEEK_API_KEY 注入。")
            else:
                self.message.setText("DeepSeek API Key 已保存在当前 Windows 用户下。")

    @staticmethod
    def _decimal(minimum, maximum, step):
        box = QDoubleSpinBox()
        box.setRange(minimum, maximum)
        box.setSingleStep(step)
        box.setDecimals(2)
        return box

    def _set_region_fields(self, region):
        self.region_enabled.setChecked(region is not None)
        coordinates = region if region is not None else (0.0, 0.0, 1.0, 1.0)
        for field, fraction in zip(self.region_fields, coordinates):
            field.setValue(100 * fraction)
            field.setEnabled(region is not None)

    def _populate(self, settings: RecognitionSettings):
        self.confidence.setValue(settings.confidence)
        self.iou.setValue(settings.iou)
        self.cooldown.setValue(settings.alert_cooldown_seconds)
        self.camera_index.setValue(settings.camera_index)
        self.alert_sound.setChecked(settings.alert_sound)
        self.notice_people.setValue(settings.alert_notice_people)
        self.warning_people.setValue(settings.alert_warning_people)
        self.critical_seconds.setValue(settings.alert_critical_seconds)
        self._set_region_fields(settings.region)

    def _persist(self, settings: RecognitionSettings) -> bool:
        try:
            self._settings.save(settings)
        except ValueError as error:
            self.message.setText(str(error))
            return False
        except Exception:
            logger.exception("Could not save recognition settings")
            self.message.setText("保存设置失败，请检查存储是否可写。")
            return False
        return True

    def save(self):
        region = None
        if self.region_enabled.isChecked():
            region = tuple(field.value() / 100 for field in self.region_fields)
            left, top, right, bottom = region
            if left >= right or top >= bottom:
                self.message.setText("左边须小于右边，上边须小于下边。")
                return
        settings = RecognitionSettings(
            confidence=self.confidence.value(),
            iou=self.iou.value(),
            alert_cooldown_seconds=self.cooldown.value(),
            camera_index=self.camera_index.value(),
            alert_sound=self.alert_sound.isChecked(),
            alert_notice_people=self.notice_people.value(),
            alert_warning_people=self.warning_people.value(),
            alert_critical_seconds=self.critical_seconds.value(),
            region=region,
        )
        previous_region = self._settings.snapshot().region
        if self._persist(settings):
            if region != previous_region:
                self.region_changed.emit(region)
            self.message.setText("设置已保存。区域立即更新，其余参数下次识别生效。")

    def reset(self):
        self._populate(RecognitionSettings())
        self.message.setText("已恢复默认值。点击保存设置后应用。")

    def apply_region_from_preview(self, region: Region | None) -> bool:
        region = tuple(region) if region is not None else None
        if region == self._settings.snapshot().region:
            return True
        if not self._persist(replace(self._settings.snapshot(), region=region)):
            return False
        self._set_region_fields(region)
        self.region_changed.emit(region)
        self.message.setText("已保存检测区域。正在运行的识别也会使用该区域。")
        return True
