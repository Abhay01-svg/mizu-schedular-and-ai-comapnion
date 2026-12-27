from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel,
    QPushButton, QStackedWidget
)

from core.config import get_gemini_api_key
from ui.theme import build_stylesheet
from ui.dashboard_page import DashboardPage
from ui.reminders_page import RemindersPage
from ui.alarms_page import AlarmsPage
from ui.countdowns_page import CountdownsPage
from ui.birthdays_page import BirthdaysPage
from ui.period_care_page import PeriodCarePage
from ui.character_page import CharacterPage
from ui.settings_page import SettingsPage


NAV_ITEMS = [
    ("dashboard", "⌂   Dashboard"),
    ("reminders", "◷   Reminders"),
    ("alarms", "⏰  Alarms"),
    ("countdowns", "⏱   Countdowns"),
    ("birthdays", "🎂  Birthdays"),
    ("period_care", "♡   Period Care"),
    ("character", "✨  Character & Chat"),
    ("settings", "⚙   Settings"),
]


class MainWindow(QMainWindow):
    """Desktop window with pastel blue + white sidebar UI and 8 pages."""

    settings_changed = Signal(dict)
    test_voice_requested = Signal(dict)
    stop_voice_requested = Signal()
    backup_requested = Signal()
    show_character_requested = Signal()
    hide_character_requested = Signal()
    toggle_character_requested = Signal()
    preview_reminder_requested = Signal()
    companion_message_sent = Signal(str)
    clear_chat_requested = Signal()
    toggle_pause_requested = Signal()

    def __init__(
        self,
        project_dir: Path,
        reminder_manager,
        period_manager,
        settings: dict,
        data_dir: Path,
        alarm_manager=None,
        countdown_manager=None,
        birthday_manager=None,
    ):
        super().__init__()
        self.project_dir = project_dir
        self.manager = reminder_manager
        self.period_manager = period_manager
        self.alarm_manager = alarm_manager
        self.countdown_manager = countdown_manager
        self.birthday_manager = birthday_manager
        self.settings = dict(settings or {})
        self.data_dir = data_dir

        self.setWindowTitle("MIZU — Desktop AI Companion")
        icon_path = project_dir / "assets" / "icons" / "mizu.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1100, 740)
        self.setMinimumSize(880, 620)

        root = QWidget()
        root.setObjectName("ContentArea")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 16)
        sb_layout.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        pix = QPixmap(str(icon_path))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_name = QLabel("MIZU")
        brand_name.setStyleSheet("font-size: 20px; font-weight: 800;")
        brand_sub = QLabel("Desktop AI Companion")
        brand_sub.setObjectName("Muted")
        brand_text.addWidget(brand_name)
        brand_text.addWidget(brand_sub)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand_text, 1)
        sb_layout.addLayout(brand_row)
        sb_layout.addSpacing(14)

        self.nav_buttons = {}
        for key, label in NAV_ITEMS:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.navigate_to(k))
            sb_layout.addWidget(btn)
            self.nav_buttons[key] = btn

        sb_layout.addStretch(1)

        self.mode_badge = QLabel("●  LOCAL • OFFLINE")
        self.mode_badge.setObjectName("BadgeLocal")
        self.mode_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb_layout.addWidget(self.mode_badge)
        sb_layout.addSpacing(4)
        ver_label = QLabel("Phase 1 · Build 05+")
        ver_label.setObjectName("Muted")
        ver_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb_layout.addWidget(ver_label)

        outer.addWidget(sidebar)

        # Main stacked pages
        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage(
            reminder_manager,
            period_manager,
            self.settings,
            alarm_manager=alarm_manager,
            countdown_manager=countdown_manager,
            birthday_manager=birthday_manager,
        )
        self.reminders_page = RemindersPage(reminder_manager)
        self.alarms_page = AlarmsPage(alarm_manager)
        self.countdowns_page = CountdownsPage(countdown_manager)
        self.birthdays_page = BirthdaysPage(birthday_manager)
        self.period_care_page = PeriodCarePage(period_manager)
        self.character_page = CharacterPage(project_dir / "assets" / "character" / "mizu_girl.png", self.settings)
        self.settings_page = SettingsPage(self.settings, data_dir)

        self.pages = {
            "dashboard": self.dashboard_page,
            "reminders": self.reminders_page,
            "alarms": self.alarms_page,
            "countdowns": self.countdowns_page,
            "birthdays": self.birthdays_page,
            "period_care": self.period_care_page,
            "character": self.character_page,
            "settings": self.settings_page,
        }
        for key, _ in NAV_ITEMS:
            self.stack.addWidget(self.pages[key])
        outer.addWidget(self.stack, 1)

        # Wire signals
        self.dashboard_page.navigate_requested.connect(self.navigate_to)
        self.dashboard_page.toggle_character_requested.connect(self.toggle_character_requested.emit)
        self.dashboard_page.toggle_pause_requested.connect(self.toggle_pause_requested.emit)
        self.dashboard_page.test_voice_requested.connect(lambda: self.test_voice_requested.emit(self.settings))

        self.reminders_page.status_message.connect(self.set_status)
        self.alarms_page.status_message.connect(self.set_status)
        self.countdowns_page.status_message.connect(self.set_status)
        self.birthdays_page.status_message.connect(self.set_status)
        self.period_care_page.status_message.connect(self.set_status)

        self.character_page.character_settings_changed.connect(self.settings_changed.emit)
        self.character_page.show_character_requested.connect(self.show_character_requested.emit)
        self.character_page.hide_character_requested.connect(self.hide_character_requested.emit)
        self.character_page.preview_reminder_requested.connect(self.preview_reminder_requested.emit)
        self.character_page.companion_message_sent.connect(self.companion_message_sent.emit)
        self.character_page.clear_chat_requested.connect(self.clear_chat_requested.emit)

        self.settings_page.settings_changed.connect(self.settings_changed.emit)
        self.settings_page.test_voice_requested.connect(self.test_voice_requested.emit)
        self.settings_page.stop_voice_requested.connect(self.stop_voice_requested.emit)
        self.settings_page.backup_requested.connect(self.backup_requested.emit)

        self.manager.reminders_changed.connect(self.refresh_all)
        if self.alarm_manager is not None:
            self.alarm_manager.alarms_changed.connect(self.refresh_all)
        if self.countdown_manager is not None:
            self.countdown_manager.countdowns_changed.connect(self.refresh_all)
        if self.birthday_manager is not None:
            self.birthday_manager.birthdays_changed.connect(self.refresh_all)
        if self.period_manager is not None:
            self.period_manager.data_changed.connect(self.refresh_all)

        self.status_bar = self.statusBar()
        self.set_status("MIZU runs locally. Close this window to keep her in the system tray.")

        self.apply_theme(self.settings)
        self.navigate_to("dashboard")

    def apply_theme(self, settings: dict):
        self.settings = dict(settings or {})
        accent = self.settings.get("theme_accent", "sky")
        compact = bool(self.settings.get("compact_mode", False))
        self.setStyleSheet(build_stylesheet(accent, compact))
        self.dashboard_page.update_settings(self.settings)
        self.character_page.update_ai_badge()
        if get_gemini_api_key():
            self.mode_badge.setText("●  AI • ONLINE")
        else:
            self.mode_badge.setText("●  LOCAL • OFFLINE")

    def navigate_to(self, key: str):
        if key not in self.pages:
            return
        self.stack.setCurrentWidget(self.pages[key])
        for nav_key, btn in self.nav_buttons.items():
            btn.setChecked(nav_key == key)
        if key == "dashboard":
            self.dashboard_page.refresh()
        elif key == "reminders":
            self.reminders_page.refresh()
        elif key == "alarms":
            self.alarms_page.refresh()
        elif key == "countdowns":
            self.countdowns_page.refresh()
        elif key == "birthdays":
            self.birthdays_page.refresh()
        elif key == "period_care":
            self.period_care_page.refresh()

    def refresh_all(self):
        self.dashboard_page.refresh()
        self.reminders_page.refresh()
        self.alarms_page.refresh()
        self.countdowns_page.refresh()
        self.birthdays_page.refresh()
        self.period_care_page.refresh()

    def set_status(self, message: str):
        self.status_bar.showMessage(message, 12000)

    def set_voices(self, voices: list):
        self.settings_page.set_voices(voices)
        self.set_status(f"Voice engine ready • {len(voices)} Windows voice(s) detected.")

    def show_and_raise(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        # Keep MIZU running in the system tray when the main window is closed.
        event.ignore()
        self.hide()
