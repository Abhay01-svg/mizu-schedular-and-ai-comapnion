from datetime import datetime
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView
)


class DashboardPage(QWidget):
    navigate_requested = Signal(str)
    toggle_character_requested = Signal()
    toggle_pause_requested = Signal()
    test_voice_requested = Signal()

    def __init__(self, reminder_manager, period_manager, settings, alarm_manager=None, countdown_manager=None, birthday_manager=None):
        super().__init__()
        self.manager = reminder_manager
        self.db = reminder_manager.db
        self.period_manager = period_manager
        self.alarm_manager = alarm_manager
        self.countdown_manager = countdown_manager
        self.birthday_manager = birthday_manager
        self.settings = settings or {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(16)

        # Top greeting & live clock banner
        header = QFrame()
        header.setObjectName("Card")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 16, 20, 16)

        greet_col = QVBoxLayout()
        greet_col.setSpacing(4)
        self.greeting_label = QLabel("Good day!")
        self.greeting_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel("Here's your calm overview for today.")
        self.subtitle_label.setObjectName("Muted")
        greet_col.addWidget(self.greeting_label)
        greet_col.addWidget(self.subtitle_label)

        clock_col = QVBoxLayout()
        clock_col.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.time_label = QLabel()
        self.time_label.setStyleSheet("font-size: 24px; font-weight: 800; color: #3678b5;")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.date_label = QLabel()
        self.date_label.setObjectName("Muted")
        self.date_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        clock_col.addWidget(self.time_label)
        clock_col.addWidget(self.date_label)

        header_layout.addLayout(greet_col, 1)
        header_layout.addLayout(clock_col)
        layout.addWidget(header)

        # Stat cards row
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_active = self._make_stat_card("Active Reminders", "0")
        self.stat_alarms = self._make_stat_card("Active Alarms", "0")
        self.stat_countdowns = self._make_stat_card("Running Timers", "0")
        self.stat_birthday = self._make_stat_card("Next Birthday", "—")
        for card, _ in (self.stat_active, self.stat_alarms, self.stat_countdowns, self.stat_birthday):
            stats_row.addWidget(card, 1)
        layout.addLayout(stats_row)

        # Middle split: Upcoming reminders + Quick actions
        middle = QHBoxLayout()
        middle.setSpacing(14)

        upcoming_card = QFrame()
        upcoming_card.setObjectName("Card")
        up_layout = QVBoxLayout(upcoming_card)
        up_layout.setContentsMargins(16, 14, 16, 14)
        up_layout.setSpacing(10)

        up_header = QHBoxLayout()
        up_title = QLabel("Upcoming Tasks")
        up_title.setObjectName("SectionTitle")
        view_all_btn = QPushButton("Manage all →")
        view_all_btn.clicked.connect(lambda: self.navigate_requested.emit("reminders"))
        up_header.addWidget(up_title)
        up_header.addStretch(1)
        up_header.addWidget(view_all_btn)
        up_layout.addLayout(up_header)

        self.upcoming_table = QTableWidget(0, 3)
        self.upcoming_table.setHorizontalHeaderLabels(["Reminder", "Next Due", "Repeat"])
        self.upcoming_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.upcoming_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.upcoming_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.upcoming_table.verticalHeader().setVisible(False)
        self.upcoming_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.upcoming_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.upcoming_table.setAlternatingRowColors(True)
        up_layout.addWidget(self.upcoming_table, 1)

        actions_card = QFrame()
        actions_card.setObjectName("Card")
        actions_card.setMinimumWidth(235)
        actions_card.setMaximumWidth(270)
        act_layout = QVBoxLayout(actions_card)
        act_layout.setContentsMargins(16, 14, 16, 14)
        act_layout.setSpacing(8)

        act_title = QLabel("Quick Actions")
        act_title.setObjectName("SectionTitle")
        act_layout.addWidget(act_title)

        btn_new = QPushButton("＋  New Reminder")
        btn_new.setObjectName("PrimaryButton")
        btn_new.clicked.connect(lambda: self.navigate_requested.emit("reminders"))

        btn_alarm = QPushButton("⏰  Set Alarm")
        btn_alarm.clicked.connect(lambda: self.navigate_requested.emit("alarms"))

        btn_cd = QPushButton("⏱  Start Countdown")
        btn_cd.clicked.connect(lambda: self.navigate_requested.emit("countdowns"))

        btn_bd = QPushButton("🎂  Birthdays")
        btn_bd.clicked.connect(lambda: self.navigate_requested.emit("birthdays"))

        self.btn_char = QPushButton("✨  Show / Hide MIZU")
        self.btn_char.clicked.connect(self.toggle_character_requested.emit)

        self.btn_pause = QPushButton("⏸  Pause Reminders")
        self.btn_pause.clicked.connect(self.toggle_pause_requested.emit)

        btn_chat = QPushButton("💬  Talk to MIZU")
        btn_chat.clicked.connect(lambda: self.navigate_requested.emit("character"))

        for b in (btn_new, btn_alarm, btn_cd, btn_bd, self.btn_char, self.btn_pause, btn_chat):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            act_layout.addWidget(b)
        act_layout.addStretch(1)

        middle.addWidget(upcoming_card, 1)
        middle.addWidget(actions_card)
        layout.addLayout(middle, 1)

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()

        self._update_clock()
        self.refresh()

    def _make_stat_card(self, label: str, value: str):
        card = QFrame()
        card.setObjectName("StatCard")
        col = QVBoxLayout(card)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(4)
        val_label = QLabel(value)
        val_label.setObjectName("StatValue")
        name_label = QLabel(label)
        name_label.setObjectName("StatLabel")
        col.addWidget(val_label)
        col.addWidget(name_label)
        return card, val_label

    def update_settings(self, settings: dict):
        self.settings = settings or {}
        self._update_clock()

    def _update_clock(self):
        now = datetime.now()
        hour = now.hour
        if hour < 12:
            greet = "Good morning"
        elif hour < 17:
            greet = "Good afternoon"
        else:
            greet = "Good evening"
        user_name = (self.settings.get("user_name") or "").strip()
        self.greeting_label.setText(f"{greet}, {user_name}!" if user_name else f"{greet}!")
        self.time_label.setText(now.strftime("%I:%M:%S %p"))
        self.date_label.setText(now.strftime("%A, %d %B %Y"))

    def refresh(self):
        stats = self.db.get_stats()
        self.stat_active[1].setText(str(stats["active"]))
        self.stat_alarms[1].setText(str(stats.get("alarms_active", 0)))
        self.stat_countdowns[1].setText(str(stats.get("countdowns_running", 0)))

        if self.birthday_manager is not None:
            upcoming_bds = self.birthday_manager.get_upcoming(1)
            if upcoming_bds:
                b = upcoming_bds[0]
                label = "Today!" if b["days_until"] == 0 else f"{b['days_until']}d"
                self.stat_birthday[1].setText(f"{b['name']} ({label})")
                self.stat_birthday[1].setStyleSheet("font-size: 16px; font-weight: 800; color: #3678b5;")
            else:
                self.stat_birthday[1].setText("None")
                self.stat_birthday[1].setStyleSheet("font-size: 20px; font-weight: 800; color: #3678b5;")
        else:
            self.stat_birthday[1].setText("—")

        self.btn_pause.setText("▶  Resume Reminders" if self.manager.paused else "⏸  Pause Reminders")
        self.subtitle_label.setText(
            "Reminders are currently paused."
            if self.manager.paused
            else f"All services active · {stats['due_today']} due today · {stats['completed']} completed"
        )

        rows = self.db.get_upcoming(8)
        self.upcoming_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            due = datetime.fromisoformat(row["due_at"])
            repeat = "One-time" if row["interval_minutes"] == 0 else f"Every {row['interval_minutes']} min"
            self.upcoming_table.setItem(r, 0, QTableWidgetItem(row["title"]))
            self.upcoming_table.setItem(r, 1, QTableWidgetItem(due.strftime("%d %b, %I:%M %p")))
            self.upcoming_table.setItem(r, 2, QTableWidgetItem(repeat))
            if row["description"]:
                self.upcoming_table.item(r, 0).setToolTip(row["description"])
