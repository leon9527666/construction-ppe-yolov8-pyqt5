from functools import partial

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from ppe_app.application.intelligence import MAX_HISTORY_MESSAGES, MAX_QUESTION

from .request_page import RequestPage, period_selector


class AssistantPage(RequestPage):
    def __init__(self, service):
        super().__init__()
        self._service = service
        self._history = []
        self._pending_question = ""

        self.period = period_selector()
        self.clear_button = QPushButton("清空对话")
        self.clear_button.clicked.connect(self._clear)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("记录范围"))
        controls.addWidget(self.period)
        controls.addStretch()
        controls.addWidget(self.clear_button)

        self.transcript = QPlainTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText("可向助手查询所选时段的违规统计、趋势和复核建议。")

        self.question = QLineEdit()
        self.question.setMaxLength(MAX_QUESTION)
        self.question.setPlaceholderText("例如，最近一周哪种违规最多？")
        self.question.returnPressed.connect(self._send)
        self.question.textChanged.connect(self._update_send_button)
        self.send_button = QPushButton("发送")
        self.send_button.setEnabled(False)
        self.send_button.clicked.connect(self._send)
        composer = QHBoxLayout()
        composer.addWidget(self.question, 1)
        composer.addWidget(self.send_button)

        self.status = QLabel("等待提问。")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.transcript, 1)
        layout.addLayout(composer)
        layout.addWidget(self.status)

    def _update_send_button(self):
        self.send_button.setEnabled(not self.is_running() and bool(self.question.text().strip()))

    def _send(self):
        question = self.question.text().strip()
        if not question or self.is_running():
            return
        self._pending_question = question
        self.question.clear()
        self.transcript.appendPlainText(f"你  {question}")
        self._start_request(
            partial(self._service.answer, question, days=self.period.currentData(), history=tuple(self._history))
        )

    def _clear(self):
        self._history.clear()
        self._pending_question = ""
        self.transcript.clear()
        self.question.clear()
        self.status.setText("等待提问。")
        self.question.setFocus()

    def _set_busy(self, busy):
        self.clear_button.setEnabled(not busy)
        self.period.setEnabled(not busy)
        self.question.setEnabled(not busy)
        self._update_send_button()
        if busy:
            self.status.setText("DeepSeek 正在回答…")

    def _show_result(self, result):
        self.transcript.appendPlainText(f"DeepSeek  {result}\n")
        self._history.extend(
            (
                {"role": "user", "content": self._pending_question},
                {"role": "assistant", "content": result},
            )
        )
        del self._history[:-MAX_HISTORY_MESSAGES]
        self._pending_question = ""
        self.status.setText("回答完成。")
        self.question.setFocus()

    def _show_error(self, error):
        self.status.setText(f"回答失败。{error}")
        self.question.setText(self._pending_question)
        self._pending_question = ""
        self.question.setFocus()
