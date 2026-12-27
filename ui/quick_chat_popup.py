from __future__ import annotations

import html
from PySide6.QtCore import Qt, QTimer, Signal
from ui.voice_wave_widget import VoiceWaveWidget
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)


class QuickChatPopup(QWidget):
    """Lightweight floating chat popup opened when double-clicking MIZU girl."""

    message_sent = Signal(str)
    mic_toggled = Signal()
    dashboard_requested = Signal()
    voice_output_toggled = Signal(bool)
    hands_free_toggled = Signal(bool)
    permission_decided = Signal(bool)

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(340, 410)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        card = QFrame()
        card.setStyleSheet(
            "QFrame { background: #F7FAFF; border: 1px solid #C8DAFF; border-radius: 14px; }"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        title = QLabel("MIZU Quick Chat")
        title.setStyleSheet("font-size: 13px; font-weight: 800; color: #1E3A5F; border: none;")
        self.voice_btn = QPushButton("Voice: On")
        self.voice_btn.setCheckable(True)
        self.voice_btn.setChecked(True)
        self.voice_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_btn.setStyleSheet(
            "QPushButton { background: #E6F0FF; color: #1E3A5F; border: none; border-radius: 8px; padding: 3px 8px; font-size: 11px; }"
        )
        self.voice_btn.clicked.connect(self._on_voice_toggle)

        dash_btn = QPushButton("Dashboard")
        dash_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dash_btn.setStyleSheet(
            "QPushButton { background: #E6F0FF; color: #1E3A5F; border: none; border-radius: 8px; padding: 3px 8px; font-size: 11px; }"
        )
        dash_btn.clicked.connect(self.dashboard_requested.emit)

        close_btn = QPushButton("X")
        close_btn.setFixedWidth(24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            "QPushButton { background: #FFE8E8; color: #9B2C2C; border: none; border-radius: 8px; padding: 3px; font-weight: 700; }"
        )
        close_btn.clicked.connect(self.hide)

        hdr.addWidget(title)
        hdr.addStretch(1)
        self.hf_btn = QPushButton("HF: On")
        self.hf_btn.setToolTip("Hands-Free Wake Word Mode (Hey MIZU / OK MIZU)")
        self.hf_btn.setCheckable(True)
        self.hf_btn.setChecked(True)
        self.hf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hf_btn.setStyleSheet("QPushButton { background: #E3F9EC; color: #166534; border: none; border-radius: 8px; padding: 3px 7px; font-size: 11px; font-weight: 700; }")
        self.hf_btn.clicked.connect(self._on_hf_toggle)
        hdr.addWidget(self.hf_btn)
        hdr.addWidget(self.voice_btn)
        hdr.addWidget(dash_btn)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        # Chat log
        self.chat_log = QTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_log.setStyleSheet(
            "QTextEdit { background: #FFFFFF; border: 1px solid #DCE8FF; border-radius: 10px; padding: 6px; font-size: 12px; color: #1B2B41; }"
        )
        self.chat_log.append("<b>MIZU:</b> Hey! Type or press Mic to talk, or ask me to open apps/music.")
        layout.addWidget(self.chat_log, 1)

        # Permission bar (hidden until an automation action asks permission)
        self.perm_frame = QFrame()
        self.perm_frame.setVisible(False)
        self.perm_frame.setStyleSheet(
            "QFrame { background: #FFF8E6; border: 1px solid #F6D27A; border-radius: 10px; }"
        )
        perm_lay = QHBoxLayout(self.perm_frame)
        perm_lay.setContentsMargins(8, 6, 8, 6)
        self.perm_label = QLabel("Allow action?")
        self.perm_label.setWordWrap(True)
        self.perm_label.setStyleSheet("color: #6B4F00; font-size: 11px; font-weight: 600; border: none;")
        allow_btn = QPushButton("Allow")
        allow_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        allow_btn.setStyleSheet("QPushButton { background: #2E8B57; color: white; border: none; border-radius: 7px; padding: 4px 10px; font-weight: 700; font-size: 11px; }")
        allow_btn.clicked.connect(lambda: self._decide_perm(True))
        deny_btn = QPushButton("Cancel")
        deny_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        deny_btn.setStyleSheet("QPushButton { background: #E5E7EB; color: #374151; border: none; border-radius: 7px; padding: 4px 8px; font-size: 11px; }")
        deny_btn.clicked.connect(lambda: self._decide_perm(False))
        perm_lay.addWidget(self.perm_label, 1)
        perm_lay.addWidget(allow_btn)
        perm_lay.addWidget(deny_btn)
        layout.addWidget(self.perm_frame)

        # Status line (e.g. "Listening..." / "Transcribing...")
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #4A6FA5; font-size: 11px; border: none;")
        self.wave = VoiceWaveWidget()
        layout.addWidget(self.wave)
        layout.addWidget(self.status_lbl)

        # Input row: Mic + Text + Send
        row = QHBoxLayout()
        row.setSpacing(6)
        self.mic_btn = QPushButton("Mic")
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.setMinimumWidth(46)
        self.mic_btn.setStyleSheet(
            "QPushButton { background: #E6F0FF; color: #1E3A5F; border: 1px solid #B6D0FF; border-radius: 8px; padding: 6px 8px; font-weight: 700; font-size: 11px; }"
        )
        self.mic_btn.clicked.connect(self.mic_toggled.emit)

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Ask or say a command...")
        self.input_box.setStyleSheet(
            "QLineEdit { background: #FFFFFF; border: 1px solid #C8DAFF; border-radius: 8px; padding: 6px 8px; font-size: 12px; color: #1B2B41; }"
        )
        self.input_box.returnPressed.connect(self._send)

        self.send_btn = QPushButton("Send")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setStyleSheet(
            "QPushButton { background: #4F7DF3; color: white; border: none; border-radius: 8px; padding: 6px 12px; font-weight: 700; font-size: 11px; }"
        )
        self.send_btn.clicked.connect(self._send)

        row.addWidget(self.mic_btn)
        row.addWidget(self.input_box, 1)
        row.addWidget(self.send_btn)
        layout.addLayout(row)

        outer.addWidget(card)

    def set_voice_state(self, enabled: bool):
        self.voice_btn.blockSignals(True)
        self.voice_btn.setChecked(bool(enabled))
        self.voice_btn.setText("Voice: On" if enabled else "Voice: Off")
        self.voice_btn.blockSignals(False)


    def set_hands_free_state(self, enabled: bool):
        self.hf_btn.blockSignals(True)
        self.hf_btn.setChecked(bool(enabled))
        self.hf_btn.setText("HF: On" if enabled else "HF: Off")
        color = "#E3F9EC; color: #166534" if enabled else "#F3F4F6; color: #6B7280"
        self.hf_btn.setStyleSheet(
            f"QPushButton {{ background: {color}; border: none; border-radius: 8px; padding: 3px 7px; font-size: 11px; font-weight: 700; }}"
        )
        self.hf_btn.blockSignals(False)

    def _on_hf_toggle(self):
        on = self.hf_btn.isChecked()
        self.set_hands_free_state(on)
        self.hands_free_toggled.emit(on)

    def _on_voice_toggle(self):
        on = self.voice_btn.isChecked()
        self.voice_btn.setText("Voice: On" if on else "Voice: Off")
        self.voice_output_toggled.emit(on)

    def set_mic_recording(self, recording: bool):
        if recording:
            self.mic_btn.setText("Stop")
            self.mic_btn.setStyleSheet(
                "QPushButton { background: #DC2626; color: white; border: none; border-radius: 8px; padding: 6px 8px; font-weight: 700; font-size: 11px; }"
            )
            self.status_lbl.setText("Listening... click Stop when done.")
        else:
            self.mic_btn.setText("Mic")
            self.mic_btn.setStyleSheet(
                "QPushButton { background: #E6F0FF; color: #1E3A5F; border: 1px solid #B6D0FF; border-radius: 8px; padding: 6px 8px; font-weight: 700; font-size: 11px; }"
            )

    def set_status(self, msg: str):
        self.status_lbl.setText(msg)
        low = (msg or '').lower()
        if 'understanding' in low or 'transcrib' in low:
            self.wave.set_mode('thinking')
        elif 'off' in low or 'error' in low:
            self.wave.set_mode('off')
        elif 'listening' in low:
            self.wave.set_mode('listening')
        else:
            self.wave.set_mode('idle')

    def set_voice_level(self, level: float):
        self.wave.set_level(level)

    def append_user(self, text: str):
        self.chat_log.append(f"<b>You:</b> {html.escape(text)}")
        self._scroll_bottom()

    def append_reply(self, text: str):
        safe = html.escape(text).replace("\n", "<br>")
        self.chat_log.append(f"<b>MIZU:</b> {safe}")
        self._scroll_bottom()

    def show_permission(self, description: str):
        self.perm_label.setText(f"Allow: {description}?")
        self.perm_frame.setVisible(True)

    def _decide_perm(self, allowed: bool):
        self.perm_frame.setVisible(False)
        self.permission_decided.emit(allowed)

    def _send(self):
        text = self.input_box.text().strip()
        if not text:
            return
        self.input_box.clear()
        self.append_user(text)
        self.message_sent.emit(text)

    def _scroll_bottom(self):
        sb = self.chat_log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def show_near(self, target_widget: QWidget):
        geo = target_widget.frameGeometry()
        x = max(12, geo.left() - self.width() - 8)
        y = max(12, geo.top() - 20)
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(50, self.input_box.setFocus)
