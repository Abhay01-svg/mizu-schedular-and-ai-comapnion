from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QComboBox,
    QSlider, QPushButton, QGroupBox, QFormLayout, QLineEdit, QScrollArea
)


class SettingsPage(QWidget):
    settings_changed = Signal(dict)
    test_voice_requested = Signal(dict)
    stop_voice_requested = Signal()
    backup_requested = Signal()

    def __init__(self, settings: dict, data_dir: Path):
        super().__init__()
        self.settings = dict(settings or {})
        self.data_dir = data_dir

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        scroll.setWidget(content)
        outer.addWidget(scroll)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Configure MIZU's voice, appearance, app behavior, and local backups.")
        subtitle.setObjectName("Muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Voice section
        voice_box = QGroupBox("Voice (Offline Windows SAPI5)")
        vform = QFormLayout(voice_box)
        self.voice_enabled = QCheckBox("Speak reminders aloud")
        self.speak_companion = QCheckBox("Speak companion chat replies aloud")
        self.voice_combo = QComboBox()
        self.voice_combo.addItem("Windows default voice", "")

        self.rate_slider = QSlider(Qt.Orientation.Horizontal)
        self.rate_slider.setRange(120, 230)
        self.rate_label = QLabel()
        self.rate_slider.valueChanged.connect(lambda v: self.rate_label.setText(f"{v} wpm"))
        rate_row = QHBoxLayout()
        rate_row.addWidget(self.rate_slider, 1)
        rate_row.addWidget(self.rate_label)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_label = QLabel()
        self.volume_slider.valueChanged.connect(lambda v: self.volume_label.setText(f"{v}%"))
        vol_row = QHBoxLayout()
        vol_row.addWidget(self.volume_slider, 1)
        vol_row.addWidget(self.volume_label)

        btn_row = QHBoxLayout()
        self.test_btn = QPushButton("▶  Test Voice")
        self.test_btn.setObjectName("PrimaryButton")
        self.stop_btn = QPushButton("■  Stop")
        for b in (self.test_btn, self.stop_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_btn.clicked.connect(self._on_test_voice)
        self.stop_btn.clicked.connect(self.stop_voice_requested.emit)
        btn_row.addWidget(self.test_btn)
        btn_row.addWidget(self.stop_btn)
        btn_row.addStretch(1)

        vform.addRow(self.voice_enabled)
        vform.addRow(self.speak_companion)
        vform.addRow("Voice", self.voice_combo)
        vform.addRow("Speaking speed", rate_row)
        vform.addRow("Volume", vol_row)
        vform.addRow("", btn_row)
        layout.addWidget(voice_box)

        # Appearance section
        app_box = QGroupBox("Appearance & Personalization")
        aform = QFormLayout(app_box)
        self.user_name_input = QLineEdit()
        self.user_name_input.setPlaceholderText("Optional name for dashboard greeting")
        self.accent_combo = QComboBox()
        self.accent_combo.addItem("Pastel Sky Blue (Default)", "sky")
        self.accent_combo.addItem("Soft Ice Blue", "ice")
        self.accent_combo.addItem("Gentle Periwinkle", "periwinkle")
        self.compact_chk = QCheckBox("Compact spacing mode")

        aform.addRow("Display name", self.user_name_input)
        aform.addRow("Accent theme", self.accent_combo)
        aform.addRow(self.compact_chk)
        layout.addWidget(app_box)

        # Application behavior section
        beh_box = QGroupBox("Application Behavior")
        bform = QFormLayout(beh_box)
        self.start_min_chk = QCheckBox("Start minimized to system tray")
        self.tray_notif_chk = QCheckBox("Show system tray notifications")
        info_lbl = QLabel("Closing the main window keeps MIZU running quietly in the Windows system tray. Use tray → Exit MIZU to quit completely.")
        info_lbl.setWordWrap(True)
        info_lbl.setObjectName("Muted")
        bform.addRow(self.start_min_chk)
        bform.addRow(self.tray_notif_chk)
        bform.addRow(info_lbl)
        layout.addWidget(beh_box)

        # Data & Backup section
        data_box = QGroupBox("Local Data & Safety Backup")
        dform = QFormLayout(data_box)
        self.path_label = QLabel(str(self.data_dir))
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setObjectName("Muted")
        self.backup_btn = QPushButton("Create SQLite Backup Now")
        self.backup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.backup_btn.clicked.connect(self.backup_requested.emit)
        self.backup_status = QLabel("Automatic pre-Build05 backup runs safely before migration.")
        self.backup_status.setObjectName("Muted")
        dform.addRow("Data folder", self.path_label)
        dform.addRow("", self.backup_btn)
        dform.addRow("", self.backup_status)
        layout.addWidget(data_box)

        layout.addStretch(1)

        self.load_settings(self.settings)

        # Connect signals after loading
        self.voice_enabled.toggled.connect(self._emit_settings)
        self.speak_companion.toggled.connect(self._emit_settings)
        self.voice_combo.currentIndexChanged.connect(self._emit_settings)
        self.rate_slider.valueChanged.connect(self._emit_settings)
        self.volume_slider.valueChanged.connect(self._emit_settings)
        self.user_name_input.editingFinished.connect(self._emit_settings)
        self.accent_combo.currentIndexChanged.connect(self._emit_settings)
        self.compact_chk.toggled.connect(self._emit_settings)
        self.start_min_chk.toggled.connect(self._emit_settings)
        self.tray_notif_chk.toggled.connect(self._emit_settings)

    def load_settings(self, settings: dict):
        self.settings = dict(settings or {})
        self.voice_enabled.setChecked(bool(self.settings.get("enabled", True)))
        self.speak_companion.setChecked(bool(self.settings.get("speak_companion_replies", True)))
        rate = int(self.settings.get("rate", 160))
        vol = int(self.settings.get("volume", 85))
        self.rate_slider.setValue(rate)
        self.rate_label.setText(f"{rate} wpm")
        self.volume_slider.setValue(vol)
        self.volume_label.setText(f"{vol}%")
        self.user_name_input.setText(str(self.settings.get("user_name", "") or ""))
        idx = self.accent_combo.findData(self.settings.get("theme_accent", "sky"))
        self.accent_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.compact_chk.setChecked(bool(self.settings.get("compact_mode", False)))
        self.start_min_chk.setChecked(bool(self.settings.get("start_minimized", False)))
        self.tray_notif_chk.setChecked(bool(self.settings.get("tray_notifications", True)))

    def current_settings(self) -> dict:
        return {
            "enabled": self.voice_enabled.isChecked(),
            "speak_companion_replies": self.speak_companion.isChecked(),
            "voice_id": self.voice_combo.currentData() or "",
            "rate": self.rate_slider.value(),
            "volume": self.volume_slider.value(),
            "user_name": self.user_name_input.text().strip(),
            "theme_accent": self.accent_combo.currentData() or "sky",
            "compact_mode": self.compact_chk.isChecked(),
            "start_minimized": self.start_min_chk.isChecked(),
            "tray_notifications": self.tray_notif_chk.isChecked(),
        }

    def _emit_settings(self, *_):
        self.settings_changed.emit(self.current_settings())

    def _on_test_voice(self):
        current = self.current_settings()
        self.settings_changed.emit(current)
        self.test_voice_requested.emit(current)

    def set_voices(self, voices: list):
        selected = self.settings.get("voice_id", "")
        self.voice_combo.blockSignals(True)
        self.voice_combo.clear()
        self.voice_combo.addItem("Windows default voice", "")
        for voice in voices:
            self.voice_combo.addItem(voice.get("name", "Windows voice"), voice.get("id", ""))
        index = self.voice_combo.findData(selected)
        if index < 0 and not selected:
            female_hints = ("zira", "hazel", "aria", "jenny", "female", "heera", "kalpana", "veena")
            for i, voice in enumerate(voices, start=1):
                if any(hint in voice.get("name", "").lower() for hint in female_hints):
                    index = i
                    break
        if index >= 0:
            self.voice_combo.setCurrentIndex(index)
        self.voice_combo.blockSignals(False)
        if not selected and index > 0:
            self._emit_settings()
