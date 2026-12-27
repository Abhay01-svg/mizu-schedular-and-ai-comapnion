import html
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox,
    QSpinBox, QCheckBox, QPushButton, QGroupBox, QFormLayout, QLineEdit,
    QTextEdit, QFrame
)

from core.config import get_gemini_api_key


class CharacterPage(QWidget):
    character_settings_changed = Signal(dict)
    show_character_requested = Signal()
    hide_character_requested = Signal()
    preview_reminder_requested = Signal()
    companion_message_sent = Signal(str)
    clear_chat_requested = Signal()

    def __init__(self, image_path: Path, settings: dict):
        super().__init__()
        self.settings = settings or {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        title = QLabel("Character & Chat")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Customize MIZU's floating desktop position and chat with her anytime.")
        subtitle.setObjectName("Muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        columns = QHBoxLayout()
        columns.setSpacing(14)

        # Left column: Preview & Controls
        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        preview_card = QFrame()
        preview_card.setObjectName("Card")
        prev_layout = QHBoxLayout(preview_card)
        prev_layout.setContentsMargins(16, 12, 16, 12)
        self.preview_img = QLabel()
        pix = QPixmap(str(image_path))
        if not pix.isNull():
            self.preview_img.setPixmap(pix.scaled(
                125, 155, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
        self.preview_img.setAlignment(Qt.AlignmentFlag.AlignCenter)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)
        name = QLabel("MIZU  💧")
        name.setStyleSheet("font-size: 18px; font-weight: 800;")
        desc = QLabel(
            "Drag MIZU anywhere on your desktop to save a custom spot.\n"
            "Double-click her to bring this dashboard to the front."
        )
        desc.setWordWrap(True)
        desc.setObjectName("Muted")

        vis_row = QHBoxLayout()
        vis_row.setSpacing(6)
        self.show_btn = QPushButton("Show")
        self.show_btn.setObjectName("PrimaryButton")
        self.hide_btn = QPushButton("Hide")
        self.preview_btn = QPushButton("Preview")
        for b in (self.show_btn, self.hide_btn, self.preview_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_btn.clicked.connect(self.show_character_requested.emit)
        self.hide_btn.clicked.connect(self.hide_character_requested.emit)
        self.preview_btn.clicked.connect(self.preview_reminder_requested.emit)
        vis_row.addWidget(self.show_btn)
        vis_row.addWidget(self.hide_btn)
        vis_row.addWidget(self.preview_btn)

        info_col.addWidget(name)
        info_col.addWidget(desc)
        info_col.addStretch(1)
        info_col.addLayout(vis_row)

        prev_layout.addWidget(self.preview_img)
        prev_layout.addSpacing(10)
        prev_layout.addLayout(info_col, 1)
        left_col.addWidget(preview_card)

        pos_box = QGroupBox("Floating Position & Behavior")
        form = QFormLayout(pos_box)
        self.pos_combo = QComboBox()
        self.pos_combo.addItem("Bottom-Right (Default)", "bottom_right")
        self.pos_combo.addItem("Middle-Right", "middle_right")
        self.pos_combo.addItem("Top-Right", "top_right")
        self.pos_combo.addItem("Custom (Dragged)", "custom")

        self.x_spin = QSpinBox()
        self.x_spin.setRange(0, 7680)
        self.x_spin.setSuffix(" px")
        self.y_spin = QSpinBox()
        self.y_spin.setRange(0, 4320)
        self.y_spin.setSuffix(" px")

        xy_row = QHBoxLayout()
        xy_row.setSpacing(6)
        xy_row.addWidget(QLabel("X:"))
        xy_row.addWidget(self.x_spin, 1)
        xy_row.addWidget(QLabel("Y:"))
        xy_row.addWidget(self.y_spin, 1)
        self.apply_pos_btn = QPushButton("Apply")
        self.apply_pos_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_pos_btn.clicked.connect(self._emit_settings)
        xy_row.addWidget(self.apply_pos_btn)

        self.reset_pos_btn = QPushButton("Reset to Bottom-Right")
        self.reset_pos_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_pos_btn.clicked.connect(self._reset_position)

        self.animate_chk = QCheckBox("Gentle floating animation")
        self.ontop_chk = QCheckBox("Keep always on top")

        form.addRow("Preset", self.pos_combo)
        form.addRow("Custom coords", xy_row)
        form.addRow("", self.reset_pos_btn)
        form.addRow(self.animate_chk)
        form.addRow(self.ontop_chk)
        left_col.addWidget(pos_box)
        left_col.addStretch(1)

        # Right column: Clean Companion Chat (no API key or env var exposed in UI)
        self.chat_box = QGroupBox("Talk with MIZU")
        chat_layout = QVBoxLayout(self.chat_box)
        chat_layout.setSpacing(8)

        mode_row = QHBoxLayout()
        self.ai_badge = QLabel()
        self.ai_badge.setObjectName("BadgeLocal")
        self.clear_btn = QPushButton("Clear Chat")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._clear_chat)
        mode_row.addWidget(self.ai_badge)
        mode_row.addStretch(1)
        mode_row.addWidget(self.clear_btn)
        chat_layout.addLayout(mode_row)

        self.chat_log = QTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_log.setPlaceholderText("Your conversation with MIZU appears here…")
        self.chat_log.append("<b>MIZU:</b> Hi! I'm right here on your desktop. Ask me anything—or check your reminders, alarms, countdowns, or birthdays! 💧")
        chat_layout.addWidget(self.chat_log, 1)

        # Responsive 2-row grid so quick buttons never clip or overflow
        quick_grid = QGridLayout()
        quick_grid.setSpacing(6)
        quick_items = [
            ("Hi!", "Hi MIZU"),
            ("Reminders", "What is my next reminder?"),
            ("Alarms", "Show my active alarms"),
            ("Birthdays", "Any upcoming birthdays?"),
            ("Timers", "Any running countdowns?"),
            ("Time", "What time is it?"),
        ]
        for idx, (label, prompt) in enumerate(quick_items):
            qb = QPushButton(label)
            qb.setCursor(Qt.CursorShape.PointingHandCursor)
            qb.clicked.connect(lambda _=False, p=prompt: self._send_quick(p))
            quick_grid.addWidget(qb, idx // 3, idx % 3)
        chat_layout.addLayout(quick_grid)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Ask MIZU anything…")
        self.chat_input.returnPressed.connect(self._send_chat)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setMinimumWidth(84)
        self.send_btn.clicked.connect(self._send_chat)
        input_row.addWidget(self.chat_input, 1)
        input_row.addWidget(self.send_btn)
        chat_layout.addLayout(input_row)

        columns.addLayout(left_col, 1)
        columns.addWidget(self.chat_box, 1)
        layout.addLayout(columns, 1)

        self.load_settings(self.settings)

        self.pos_combo.currentIndexChanged.connect(self._on_preset_changed)
        self.animate_chk.toggled.connect(self._emit_settings)
        self.ontop_chk.toggled.connect(self._emit_settings)

    def update_ai_badge(self, settings: dict | None = None):
        if get_gemini_api_key():
            self.ai_badge.setText("● AI Ready")
        else:
            self.ai_badge.setText("● Offline Mode")

    def load_settings(self, settings: dict):
        self.settings = settings or {}
        mode = self.settings.get("character_position", "bottom_right")
        for widget in (self.pos_combo, self.animate_chk, self.ontop_chk):
            widget.blockSignals(True)
        idx = self.pos_combo.findData(mode)
        self.pos_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.x_spin.setValue(int(self.settings.get("character_x") or 0))
        self.y_spin.setValue(int(self.settings.get("character_y") or 0))
        self.animate_chk.setChecked(bool(self.settings.get("character_animate", True)))
        self.ontop_chk.setChecked(bool(self.settings.get("character_always_on_top", True)))
        self.x_spin.setEnabled(mode == "custom")
        self.y_spin.setEnabled(mode == "custom")
        for widget in (self.pos_combo, self.animate_chk, self.ontop_chk):
            widget.blockSignals(False)
        self.update_ai_badge()

    def update_custom_coords(self, x: int, y: int):
        self.pos_combo.blockSignals(True)
        idx = self.pos_combo.findData("custom")
        self.pos_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.pos_combo.blockSignals(False)
        self.x_spin.setValue(int(x))
        self.y_spin.setValue(int(y))
        self.x_spin.setEnabled(True)
        self.y_spin.setEnabled(True)

    def _on_preset_changed(self):
        mode = self.pos_combo.currentData()
        self.x_spin.setEnabled(mode == "custom")
        self.y_spin.setEnabled(mode == "custom")
        self._emit_settings()

    def _reset_position(self):
        self.pos_combo.setCurrentIndex(0)
        self._emit_settings()

    def _emit_settings(self, *_):
        mode = self.pos_combo.currentData() or "bottom_right"
        data = {
            "character_position": mode,
            "character_x": self.x_spin.value() if mode == "custom" else None,
            "character_y": self.y_spin.value() if mode == "custom" else None,
            "character_animate": self.animate_chk.isChecked(),
            "character_always_on_top": self.ontop_chk.isChecked(),
        }
        self.character_settings_changed.emit(data)

    def _send_quick(self, prompt: str):
        self.chat_input.setText(prompt)
        self._send_chat()

    def _send_chat(self):
        text = self.chat_input.text().strip()
        if not text:
            return
        self.chat_input.clear()
        safe = html.escape(text).replace("\n", "<br>")
        self.chat_log.append(f"<b>You:</b> {safe}")
        self.send_btn.setEnabled(False)
        self.send_btn.setText("Sending…")
        self._set_sending_state(True)
        self.companion_message_sent.emit(text)

    def append_reply(self, reply: str):
        self._set_sending_state(False)
        safe = html.escape(reply).replace("\n", "<br>")
        self.chat_log.append(f"<b>MIZU:</b> {safe}")
        self.send_btn.setEnabled(True)
        self.send_btn.setText("Send")

    def _clear_chat(self):
        self.chat_log.clear()
        self.chat_log.append("<b>MIZU:</b> Fresh start! What would you like to talk about? 💧")
        self.clear_chat_requested.emit()

    def _set_sending_state(self, busy: bool):
        self.send_btn.setEnabled(not busy)
        self.send_btn.setText("?" if busy else "Send")
        if busy:
            QTimer.singleShot(12000, lambda: self._set_sending_state(False))
