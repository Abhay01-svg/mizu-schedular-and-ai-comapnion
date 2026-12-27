from datetime import datetime, timedelta
from PySide6.QtCore import Qt, QTimer, Signal, QDateTime, QRectF
from PySide6.QtGui import QPainter, QPen, QColor, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox,
    QDateTimeEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QTabWidget, QMessageBox, QFrame
)

from countdown.countdown_manager import format_seconds


def format_reverse_clock(total_seconds: int) -> str:
    sec = max(0, int(total_seconds))
    days, rem = divmod(sec, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}:{mins:02d}:{secs:02d}"
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


class ReverseClockWidget(QWidget):
    """Round circular countdown clock sweeping in reverse (counter-clockwise)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(210, 210)
        self._progress = 1.0  # 1.0 = full circle, shrinks to 0.0
        self._text = "00:00:00"
        self._sub = "Ready"

    def set_state(self, progress: float, text: str, sub: str = ""):
        self._progress = max(0.0, min(1.0, float(progress)))
        self._text = text
        self._sub = sub
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(16, 16, self.width() - 32, self.height() - 32)

        # Soft background ring
        track_pen = QPen(QColor("#dcebf8"), 12)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawEllipse(rect)

        # Reverse progress arc (starts at 12 o'clock, shrinks counter-clockwise)
        if self._progress > 0:
            arc_pen = QPen(QColor("#4a9be0"), 12)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            start_angle = 90 * 16
            span_angle = int(self._progress * 360 * 16)
            painter.drawArc(rect, start_angle, span_angle)

        # Inner center fill
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(rect.adjusted(10, 10, -10, -10))

        # Big reverse digits
        painter.setPen(QColor("#1f3352"))
        font = QFont("Consolas", 18, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(rect.adjusted(0, -10, 0, -10), Qt.AlignmentFlag.AlignCenter, self._text)

        # Small status below digits
        painter.setPen(QColor("#667d9c"))
        sub_font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(sub_font)
        painter.drawText(rect.adjusted(0, 26, 0, 26), Qt.AlignmentFlag.AlignCenter, self._sub)


class CountdownsPage(QWidget):
    status_message = Signal(str)

    def __init__(self, countdown_manager):
        super().__init__()
        self.manager = countdown_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        title = QLabel("Countdowns")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Round reverse countdown clock for events and quick focus/break timers.")
        subtitle.setObjectName("Muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Round Reverse Clock Card
        clock_card = QFrame()
        clock_card.setObjectName("Card")
        cc_row = QHBoxLayout(clock_card)
        cc_row.setContentsMargins(20, 10, 20, 10)
        cc_row.setSpacing(20)

        self.round_clock = ReverseClockWidget()
        cc_row.addWidget(self.round_clock)

        info_col = QVBoxLayout()
        info_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.clock_title = QLabel("No active countdown")
        self.clock_title.setStyleSheet("font-size: 20px; font-weight: 800; color: #1f3352;")
        self.clock_sub = QLabel("Start a timer or add an event countdown below.")
        self.clock_sub.setObjectName("Muted")
        self.clock_sub.setWordWrap(True)
        info_col.addWidget(self.clock_title)
        info_col.addWidget(self.clock_sub)
        cc_row.addLayout(info_col, 1)
        layout.addWidget(clock_card)

        # Tabs for Duration Timer vs Event Date Countdown
        tabs = QTabWidget()

        dur_tab = QWidget()
        dur_layout = QVBoxLayout(dur_tab)
        dur_layout.setContentsMargins(12, 10, 12, 10)
        dur_layout.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.dur_title = QLineEdit()
        self.dur_title.setPlaceholderText("Timer name (e.g., Focus Session, Tea, Study)")
        self.hours_spin = QSpinBox()
        self.hours_spin.setRange(0, 99)
        self.hours_spin.setSuffix(" h")
        self.mins_spin = QSpinBox()
        self.mins_spin.setRange(0, 59)
        self.mins_spin.setValue(25)
        self.mins_spin.setSuffix(" m")
        self.secs_spin = QSpinBox()
        self.secs_spin.setRange(0, 59)
        self.secs_spin.setSuffix(" s")
        self.start_dur_btn = QPushButton("▶  Start Timer")
        self.start_dur_btn.setObjectName("PrimaryButton")
        self.start_dur_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_dur_btn.clicked.connect(self._add_duration)
        row1.addWidget(self.dur_title, 2)
        row1.addWidget(self.hours_spin)
        row1.addWidget(self.mins_spin)
        row1.addWidget(self.secs_spin)
        row1.addWidget(self.start_dur_btn)
        dur_layout.addLayout(row1)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        preset_row.addWidget(QLabel("Quick presets:"))
        for label, secs in (("1 min", 60), ("5 min", 300), ("10 min", 600), ("15 min", 900), ("25 min", 1500), ("1 hour", 3600)):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, l=label, s=secs: self._quick_preset(l, s))
            preset_row.addWidget(btn)
        preset_row.addStretch(1)
        dur_layout.addLayout(preset_row)

        ev_tab = QWidget()
        ev_layout = QHBoxLayout(ev_tab)
        ev_layout.setContentsMargins(12, 10, 12, 10)
        ev_layout.setSpacing(8)
        self.ev_title = QLineEdit()
        self.ev_title.setPlaceholderText("Event name (e.g., Exam Day, Trip, Launch)")
        self.ev_dt = QDateTimeEdit()
        self.ev_dt.setCalendarPopup(True)
        self.ev_dt.setDateTime(QDateTime.currentDateTime().addDays(7))
        self.add_ev_btn = QPushButton("＋  Add Event Countdown")
        self.add_ev_btn.setObjectName("PrimaryButton")
        self.add_ev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_ev_btn.clicked.connect(self._add_event)
        ev_layout.addWidget(self.ev_title, 2)
        ev_layout.addWidget(self.ev_dt)
        ev_layout.addWidget(self.add_ev_btn)

        tabs.addTab(dur_tab, "⏱  Quick Timer")
        tabs.addTab(ev_tab, "📅  Event Countdown")
        layout.addWidget(tabs)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Title", "Type", "Remaining", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._update_reverse_clock)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_start = QPushButton("▶  Start / Resume")
        self.btn_pause = QPushButton("⏸  Pause")
        self.btn_reset = QPushButton("↺  Reset")
        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setObjectName("DangerButton")
        for b in (self.btn_start, self.btn_pause, self.btn_reset, self.btn_delete):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.clicked.connect(self._start_selected)
        self.btn_pause.clicked.connect(self._pause_selected)
        self.btn_reset.clicked.connect(self._reset_selected)
        self.btn_delete.clicked.connect(self._delete_selected)
        actions.addWidget(self.btn_start)
        actions.addWidget(self.btn_pause)
        actions.addWidget(self.btn_reset)
        actions.addStretch(1)
        actions.addWidget(self.btn_delete)
        layout.addLayout(actions)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._tick_display)
        self._tick_timer.start()

        self.refresh()

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _update_reverse_clock(self, rows=None, now=None):
        now = now or datetime.now()
        rows = rows if rows is not None else self.manager.db.get_countdowns()
        if not rows:
            self.clock_title.setText("No active countdown")
            self.clock_sub.setText("Start a timer or add an event countdown below.")
            self.round_clock.set_state(0.0, "00:00:00", "Idle")
            return

        selected_id = self._selected_id()
        chosen = next((r for r in rows if r["id"] == selected_id), None) if selected_id is not None else None
        if chosen is None:
            running = [r for r in rows if r["status"] == "running"]
            chosen = running[0] if running else rows[0]

        rem = self.manager.get_remaining_seconds(chosen, now)
        total = max(1, int(chosen["duration_seconds"] or rem or 1))
        progress = rem / total if chosen["status"] != "completed" else 0.0
        self.clock_title.setText(chosen["title"])

        if chosen["status"] == "running":
            if chosen["mode"] == "event" and chosen["target_at"]:
                tgt = datetime.fromisoformat(chosen["target_at"]).strftime("%d %b %Y, %I:%M %p")
                self.clock_sub.setText(f"Counting down to {tgt}")
            else:
                self.clock_sub.setText("Reverse countdown running live…")
            sub_tag = "Running"
        elif chosen["status"] == "paused":
            self.clock_sub.setText("Paused — click Start / Resume to continue.")
            sub_tag = "Paused"
        elif chosen["status"] == "completed":
            self.clock_sub.setText("Completed! 🎉")
            sub_tag = "Done!"
        else:
            self.clock_sub.setText("Ready to start.")
            sub_tag = "Ready"

        self.round_clock.set_state(progress, format_reverse_clock(rem), sub_tag)

    def _add_duration(self):
        secs = self.hours_spin.value() * 3600 + self.mins_spin.value() * 60 + self.secs_spin.value()
        if secs <= 0:
            QMessageBox.information(self, "Invalid Duration", "Please pick a duration greater than 0 seconds.")
            return
        title = self.dur_title.text().strip() or f"Timer ({format_seconds(secs)})"
        self.manager.add_duration(title, secs, start_now=True)
        self.dur_title.clear()
        self.status_message.emit(f"Countdown started: {title}.")
        self.refresh()

    def _quick_preset(self, label: str, secs: int):
        title = self.dur_title.text().strip() or label
        self.manager.add_duration(title, secs, start_now=True)
        self.dur_title.clear()
        self.status_message.emit(f"Started {title}.")
        self.refresh()

    def _add_event(self):
        title = self.ev_title.text().strip() or "Event Countdown"
        qdt = self.ev_dt.dateTime().toPython()
        if not isinstance(qdt, datetime):
            qdt = datetime.now() + timedelta(days=7)
        self.manager.add_event(title, qdt)
        self.ev_title.clear()
        self.status_message.emit(f"Event countdown added: {title}.")
        self.refresh()

    def _start_selected(self):
        cid = self._selected_id()
        if cid is None:
            self.status_message.emit("Select a countdown row first to start/resume it.")
            return
        self.manager.start(cid)
        self.refresh()

    def _pause_selected(self):
        cid = self._selected_id()
        if cid is None:
            self.status_message.emit("Select a running countdown row first to pause it.")
            return
        self.manager.pause(cid)
        self.refresh()

    def _reset_selected(self):
        cid = self._selected_id()
        if cid is None:
            self.status_message.emit("Select a timer row first to reset it.")
            return
        self.manager.reset(cid)
        self.refresh()

    def _delete_selected(self):
        cid = self._selected_id()
        if cid is None:
            self.status_message.emit("Select a countdown row first to delete it.")
            return
        if QMessageBox.question(self, "Delete Countdown", "Delete the selected countdown?") == QMessageBox.StandardButton.Yes:
            self.manager.delete(cid)
            self.status_message.emit("Countdown deleted.")
            self.refresh()

    def _tick_display(self):
        if self.isVisible():
            self.refresh()

    def refresh(self):
        selected_id = self._selected_id()
        rows = self.manager.db.get_countdowns()
        now = datetime.now()
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            title_item = QTableWidgetItem(row["title"])
            title_item.setData(Qt.ItemDataRole.UserRole, row["id"])
            kind = "Event" if row["mode"] == "event" else "Timer"
            rem = self.manager.get_remaining_seconds(row, now)
            rem_item = QTableWidgetItem(format_seconds(rem))
            rem_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_map = {"running": "Running", "paused": "Paused", "idle": "Ready", "completed": "Done!"}
            self.table.setItem(r, 0, title_item)
            self.table.setItem(r, 1, QTableWidgetItem(kind))
            self.table.setItem(r, 2, rem_item)
            self.table.setItem(r, 3, QTableWidgetItem(status_map.get(row["status"], row["status"])))
            if selected_id is not None and row["id"] == selected_id:
                self.table.selectRow(r)
        self.table.blockSignals(False)
        self._update_reverse_clock(rows, now)
