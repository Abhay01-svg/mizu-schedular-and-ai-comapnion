import json
from PySide6.QtCore import Qt, QTime, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTimeEdit,
    QCheckBox, QPushButton, QGroupBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox
)

from alarm.alarm_manager import DAY_NAMES, format_alarm_days


class AlarmsPage(QWidget):
    status_message = Signal(str)

    def __init__(self, alarm_manager):
        super().__init__()
        self.manager = alarm_manager
        self.editing_id = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        title = QLabel("Alarms")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Set one-time or repeating daily alarms with snooze and voice alerts.")
        subtitle.setObjectName("Muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Add / Edit form
        form_box = QGroupBox("Create / Edit Alarm")
        form_col = QVBoxLayout(form_box)
        form_col.setSpacing(10)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.label_input = QLineEdit()
        self.label_input.setPlaceholderText("Alarm label (e.g., Wake up, Morning walk, Medicine)")
        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("hh:mm AP")
        self.time_edit.setTime(QTime(7, 0))
        self.sound_chk = QCheckBox("Sound / Voice alert")
        self.sound_chk.setChecked(True)
        row1.addWidget(QLabel("Label:"))
        row1.addWidget(self.label_input, 2)
        row1.addWidget(QLabel("Time:"))
        row1.addWidget(self.time_edit)
        row1.addWidget(self.sound_chk)
        form_col.addLayout(row1)

        days_row = QHBoxLayout()
        days_row.setSpacing(8)
        days_row.addWidget(QLabel("Repeat:"))
        self.day_checks = []
        for idx, name in enumerate(DAY_NAMES):
            chk = QCheckBox(name)
            days_row.addWidget(chk)
            self.day_checks.append(chk)
        days_row.addStretch(1)
        form_col.addLayout(days_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        btn_once = QPushButton("Once")
        btn_daily = QPushButton("Every day")
        btn_weekdays = QPushButton("Weekdays")
        btn_once.clicked.connect(lambda: self._set_days([]))
        btn_daily.clicked.connect(lambda: self._set_days(list(range(7))))
        btn_weekdays.clicked.connect(lambda: self._set_days([0, 1, 2, 3, 4]))
        self.save_btn = QPushButton("＋  Add Alarm")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self._save_alarm)
        self.cancel_btn = QPushButton("Cancel Edit")
        self.cancel_btn.clicked.connect(self._reset_form)
        self.cancel_btn.hide()
        for b in (btn_once, btn_daily, btn_weekdays, self.save_btn, self.cancel_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        preset_row.addWidget(btn_once)
        preset_row.addWidget(btn_daily)
        preset_row.addWidget(btn_weekdays)
        preset_row.addStretch(1)
        preset_row.addWidget(self.cancel_btn)
        preset_row.addWidget(self.save_btn)
        form_col.addLayout(preset_row)

        layout.addWidget(form_box)

        # Alarms table
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Time", "Label", "Repeat", "Status", "Sound"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)

        # Action bar
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.toggle_btn = QPushButton("Toggle On / Off")
        self.edit_btn = QPushButton("Edit Selected")
        self.snooze_btn = QPushButton("Snooze 5m")
        self.delete_btn = QPushButton("Delete Selected")
        self.delete_btn.setObjectName("DangerButton")
        for b in (self.toggle_btn, self.edit_btn, self.snooze_btn, self.delete_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._toggle_selected)
        self.edit_btn.clicked.connect(self._edit_selected)
        self.snooze_btn.clicked.connect(self._snooze_selected)
        self.delete_btn.clicked.connect(self._delete_selected)
        actions.addWidget(self.toggle_btn)
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.snooze_btn)
        actions.addStretch(1)
        actions.addWidget(self.delete_btn)
        layout.addLayout(actions)

        self.refresh()

    def _set_days(self, days: list[int]):
        for idx, chk in enumerate(self.day_checks):
            chk.setChecked(idx in days)

    def _selected_days(self) -> list[int]:
        return [idx for idx, chk in enumerate(self.day_checks) if chk.isChecked()]

    def _selected_alarm_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _reset_form(self):
        self.editing_id = None
        self.label_input.clear()
        self.time_edit.setTime(QTime(7, 0))
        self.sound_chk.setChecked(True)
        self._set_days([])
        self.save_btn.setText("＋  Add Alarm")
        self.cancel_btn.hide()

    def _save_alarm(self):
        label = self.label_input.text().strip() or "Alarm"
        hhmm = self.time_edit.time().toString("HH:mm")
        days = self._selected_days()
        sound = self.sound_chk.isChecked()
        if self.editing_id is None:
            self.manager.add(label, hhmm, days=days, enabled=True, sound_enabled=sound)
            self.status_message.emit(f"Alarm added: {label} at {hhmm}.")
        else:
            self.manager.update(self.editing_id, label, hhmm, days=days, sound_enabled=sound)
            self.status_message.emit(f"Alarm updated: {label} at {hhmm}.")
        self._reset_form()
        self.refresh()

    def _toggle_selected(self):
        aid = self._selected_alarm_id()
        if aid is None:
            self.status_message.emit("Select an alarm row first to toggle it.")
            return
        row = self.manager.db.get_alarm(aid)
        if not row:
            return
        new_state = not bool(row["enabled"])
        self.manager.set_enabled(aid, new_state)
        self.status_message.emit(f"Alarm {'enabled' if new_state else 'disabled'}.")
        self.refresh()

    def _edit_selected(self):
        aid = self._selected_alarm_id()
        if aid is None:
            self.status_message.emit("Select an alarm row first to edit it.")
            return
        row = self.manager.db.get_alarm(aid)
        if not row:
            return
        self.editing_id = aid
        self.label_input.setText(row["label"])
        parts = row["time_hhmm"].split(":")
        if len(parts) == 2:
            self.time_edit.setTime(QTime(int(parts[0]), int(parts[1])))
        self.sound_chk.setChecked(bool(row["sound_enabled"]))
        try:
            days = json.loads(row["days_json"] or "[]")
        except Exception:
            days = []
        self._set_days(days)
        self.save_btn.setText("Save Alarm")
        self.cancel_btn.show()

    def _snooze_selected(self):
        aid = self._selected_alarm_id()
        if aid is None:
            self.status_message.emit("Select an alarm row first to snooze it.")
            return
        self.manager.snooze(aid, 5)
        self.status_message.emit("Alarm snoozed for 5 minutes.")
        self.refresh()

    def _delete_selected(self):
        aid = self._selected_alarm_id()
        if aid is None:
            self.status_message.emit("Select an alarm row first to delete it.")
            return
        answer = QMessageBox.question(self, "Delete Alarm", "Delete the selected alarm?")
        if answer == QMessageBox.StandardButton.Yes:
            self.manager.delete(aid)
            if self.editing_id == aid:
                self._reset_form()
            self.status_message.emit("Alarm deleted.")
            self.refresh()

    def refresh(self):
        rows = self.manager.db.get_alarms()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            t_item = QTableWidgetItem(row["time_hhmm"])
            t_item.setData(Qt.ItemDataRole.UserRole, row["id"])
            status = "Active" if row["enabled"] else "Off"
            if row["snooze_until"]:
                status = "Snoozed"
            self.table.setItem(r, 0, t_item)
            self.table.setItem(r, 1, QTableWidgetItem(row["label"]))
            self.table.setItem(r, 2, QTableWidgetItem(format_alarm_days(row["days_json"])))
            self.table.setItem(r, 3, QTableWidgetItem(status))
            self.table.setItem(r, 4, QTableWidgetItem("On" if row["sound_enabled"] else "Muted"))
