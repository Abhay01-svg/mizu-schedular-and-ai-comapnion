from datetime import datetime
from PySide6.QtCore import Qt, QDateTime, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QDateTimeEdit,
    QSpinBox, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QGroupBox, QFrame
)


REPEAT_PRESETS = [
    ("One-time", 0),
    ("Every 30 minutes", 30),
    ("Hourly (60 min)", 60),
    ("Daily (1440 min)", 1440),
    ("Weekly (10080 min)", 10080),
    ("Custom interval", -1),
]


class RemindersPage(QWidget):
    status_message = Signal(str)

    def __init__(self, reminder_manager):
        super().__init__()
        self.manager = reminder_manager
        self.db = reminder_manager.db
        self._editing_id = None
        self._filter_status = "all"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        title = QLabel("Reminders")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Create, edit, filter, and schedule one-time or repeating reminders locally.")
        subtitle.setObjectName("Muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Create / Edit card
        self.form_box = QGroupBox("Create a reminder")
        form_layout = QVBoxLayout(self.form_box)
        form_layout.setSpacing(9)

        row1 = QHBoxLayout()
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("What should MIZU remind you?")
        self.due_input = QDateTimeEdit(QDateTime.currentDateTime().addSecs(300))
        self.due_input.setCalendarPopup(True)
        self.due_input.setDisplayFormat("dd MMM yyyy, hh:mm AP")
        row1.addWidget(self.title_input, 2)
        row1.addWidget(self.due_input, 1)
        form_layout.addLayout(row1)

        self.description_input = QLineEdit()
        self.description_input.setPlaceholderText("Optional description (details, location, or notes)")
        form_layout.addWidget(self.description_input)

        row2 = QHBoxLayout()
        self.preset_combo = QComboBox()
        for label, mins in REPEAT_PRESETS:
            self.preset_combo.addItem(label, mins)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(0, 10080)
        self.interval_spin.setSuffix(" min")
        self.interval_spin.setSpecialValueText("One-time")
        self.interval_spin.setValue(0)
        self.interval_spin.valueChanged.connect(self._sync_repeat_controls)

        self.repeat_count_spin = QSpinBox()
        self.repeat_count_spin.setRange(0, 1000)
        self.repeat_count_spin.setSpecialValueText("Unlimited")
        self.repeat_count_spin.setSuffix(" times")
        self.repeat_count_spin.setValue(0)

        self.save_btn = QPushButton("＋  Add Reminder")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_reminder)

        self.cancel_edit_btn = QPushButton("Cancel")
        self.cancel_edit_btn.clicked.connect(self.cancel_edit)
        self.cancel_edit_btn.hide()

        row2.addWidget(QLabel("Repeat:"))
        row2.addWidget(self.preset_combo, 1)
        row2.addWidget(self.interval_spin)
        row2.addWidget(QLabel("Count:"))
        row2.addWidget(self.repeat_count_spin)
        row2.addWidget(self.cancel_edit_btn)
        row2.addWidget(self.save_btn)
        form_layout.addLayout(row2)
        layout.addWidget(self.form_box)

        # Filter & search bar
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.btn_filter_all = self._make_filter_btn("All", "all", True)
        self.btn_filter_active = self._make_filter_btn("Active", "active", False)
        self.btn_filter_completed = self._make_filter_btn("Completed", "completed", False)
        filter_row.addWidget(self.btn_filter_all)
        filter_row.addWidget(self.btn_filter_active)
        filter_row.addWidget(self.btn_filter_completed)
        filter_row.addSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search reminders or descriptions…")
        self.search_input.textChanged.connect(self.refresh)
        filter_row.addWidget(self.search_input, 1)
        layout.addLayout(filter_row)

        # Reminders table
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Reminder", "Description", "Next Due", "Interval", "Count", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in range(2, 6):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.doubleClicked.connect(self.load_selected_for_edit)
        layout.addWidget(self.table, 1)

        # Action bar
        actions = QHBoxLayout()
        self.edit_btn = QPushButton("Edit selected")
        self.done_btn = QPushButton("Mark done")
        self.snooze_btn = QPushButton("Snooze 10m")
        self.toggle_btn = QPushButton("Enable / Disable")
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("DangerButton")
        self.refresh_btn = QPushButton("Refresh")

        self.edit_btn.clicked.connect(self.load_selected_for_edit)
        self.done_btn.clicked.connect(self.mark_selected_done)
        self.snooze_btn.clicked.connect(self.snooze_selected)
        self.toggle_btn.clicked.connect(self.toggle_selected)
        self.delete_btn.clicked.connect(self.delete_selected)
        self.refresh_btn.clicked.connect(self.refresh)

        for b in (self.edit_btn, self.done_btn, self.snooze_btn, self.toggle_btn, self.delete_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        actions.addWidget(self.refresh_btn)
        layout.addLayout(actions)

        self._sync_repeat_controls(self.interval_spin.value())
        self.refresh()

    def _make_filter_btn(self, text: str, key: str, checked: bool):
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self._set_filter(key))
        return btn

    def _set_filter(self, key: str):
        self._filter_status = key
        self.btn_filter_all.setChecked(key == "all")
        self.btn_filter_active.setChecked(key == "active")
        self.btn_filter_completed.setChecked(key == "completed")
        self.refresh()

    def _on_preset_changed(self):
        mins = self.preset_combo.currentData()
        if mins is not None and mins >= 0:
            self.interval_spin.blockSignals(True)
            self.interval_spin.setValue(int(mins))
            self.interval_spin.blockSignals(False)
            self._sync_repeat_controls(int(mins))

    def _sync_repeat_controls(self, minutes: int):
        self.repeat_count_spin.setEnabled(minutes > 0)
        # Keep preset combo aligned when manually edited
        self.preset_combo.blockSignals(True)
        matched = False
        for i in range(self.preset_combo.count()):
            if self.preset_combo.itemData(i) == minutes:
                self.preset_combo.setCurrentIndex(i)
                matched = True
                break
        if not matched:
            self.preset_combo.setCurrentIndex(self.preset_combo.count() - 1)
        self.preset_combo.blockSignals(False)

    def _selected_id(self):
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return None
        item = self.table.item(selected[0].row(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def save_reminder(self):
        title = self.title_input.text().strip()
        if not title:
            QMessageBox.warning(self, "Missing reminder", "Please enter a reminder title.")
            return
        due = self.due_input.dateTime().toPython()
        if self._editing_id is None and due <= datetime.now():
            QMessageBox.warning(self, "Choose a future time", "Set the reminder time in the future.")
            return
        interval = self.interval_spin.value()
        total = self.repeat_count_spin.value() if interval > 0 else 1
        description = self.description_input.text().strip()

        if self._editing_id is None:
            self.manager.add(title, due, interval, total, description)
            self.status_message.emit("Reminder saved locally.")
        else:
            self.manager.update(self._editing_id, title, due, interval, total, description)
            self.status_message.emit("Reminder updated.")
        self.cancel_edit()
        self.refresh()

    def load_selected_for_edit(self):
        rid = self._selected_id()
        if rid is None:
            return
        row = self.db.get(rid)
        if not row:
            return
        self._editing_id = rid
        self.form_box.setTitle(f"Edit reminder (#{rid})")
        self.title_input.setText(row["title"])
        self.description_input.setText(row["description"] or "")
        due = datetime.fromisoformat(row["due_at"])
        self.due_input.setDateTime(QDateTime(due.year, due.month, due.day, due.hour, due.minute, due.second))
        self.interval_spin.setValue(int(row["interval_minutes"] or 0))
        self.repeat_count_spin.setValue(int(row["repeat_occurrences"] or 0))
        self.save_btn.setText("Save Changes")
        self.cancel_edit_btn.show()
        self.title_input.setFocus()

    def cancel_edit(self):
        self._editing_id = None
        self.form_box.setTitle("Create a reminder")
        self.title_input.clear()
        self.description_input.clear()
        self.due_input.setDateTime(QDateTime.currentDateTime().addSecs(300))
        self.interval_spin.setValue(0)
        self.repeat_count_spin.setValue(0)
        self.save_btn.setText("＋  Add Reminder")
        self.cancel_edit_btn.hide()

    def mark_selected_done(self):
        rid = self._selected_id()
        if rid is None:
            return
        self.manager.complete(rid)
        self.status_message.emit("Reminder marked done.")
        self.refresh()

    def snooze_selected(self):
        rid = self._selected_id()
        if rid is None:
            return
        self.manager.snooze(rid, 10)
        self.status_message.emit("Reminder snoozed for 10 minutes.")
        self.refresh()

    def toggle_selected(self):
        rid = self._selected_id()
        if rid is None:
            return
        row = self.db.get(rid)
        if not row:
            return
        new_state = not bool(row["enabled"])
        self.manager.set_enabled(rid, new_state)
        self.status_message.emit("Reminder activated." if new_state else "Reminder marked completed/disabled.")
        self.refresh()

    def delete_selected(self):
        rid = self._selected_id()
        if rid is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete reminder",
            "Delete the selected reminder? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self._editing_id == rid:
            self.cancel_edit()
        self.manager.delete(rid)
        self.status_message.emit("Reminder deleted.")
        self.refresh()

    def refresh(self):
        rows = self.db.get_filtered(self._filter_status, self.search_input.text())
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            due = datetime.fromisoformat(row["due_at"])
            interval = "One-time" if row["interval_minutes"] == 0 else f"{row['interval_minutes']} min"
            if row["interval_minutes"] == 0:
                count_text = "—"
            elif row["repeat_occurrences"] == 0:
                count_text = f"{row['completed_occurrences']} / ∞"
            else:
                count_text = f"{row['completed_occurrences']} / {row['repeat_occurrences']}"
            status_text = "Active" if row["enabled"] else "Completed"
            values = [
                row["title"],
                row["description"] or "",
                due.strftime("%d %b %Y, %I:%M %p"),
                interval,
                count_text,
                status_text,
            ]
            for c, value in enumerate(values):
                item = QTableWidgetItem(value)
                self.table.setItem(r, c, item)
            self.table.item(r, 0).setData(Qt.ItemDataRole.UserRole, row["id"])
            if row["description"]:
                self.table.item(r, 0).setToolTip(row["description"])
