from datetime import date
from PySide6.QtCore import Qt, QDate, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QDateEdit,
    QSpinBox, QCheckBox, QPushButton, QGroupBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox
)


class BirthdaysPage(QWidget):
    status_message = Signal(str)

    def __init__(self, birthday_manager):
        super().__init__()
        self.manager = birthday_manager
        self.editing_id = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        title = QLabel("Birthdays")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Keep track of birthdays, turning ages, and advance reminders.")
        subtitle.setObjectName("Muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Add / Edit form
        form_box = QGroupBox("Add / Edit Birthday")
        form_col = QVBoxLayout(form_box)
        form_col.setSpacing(10)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Person's name")
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd MMM yyyy")
        self.date_edit.setDate(QDate(2000, 1, 1))
        self.show_year_chk = QCheckBox("Show turning age")
        self.show_year_chk.setChecked(True)
        row1.addWidget(QLabel("Name:"))
        row1.addWidget(self.name_input, 2)
        row1.addWidget(QLabel("Date:"))
        row1.addWidget(self.date_edit)
        row1.addWidget(self.show_year_chk)
        form_col.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Optional note / gift idea")
        self.remind_spin = QSpinBox()
        self.remind_spin.setRange(0, 30)
        self.remind_spin.setValue(1)
        self.remind_spin.setSuffix(" day(s) before")
        self.save_btn = QPushButton("＋  Add Birthday")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self._save_birthday)
        self.cancel_btn = QPushButton("Cancel Edit")
        self.cancel_btn.clicked.connect(self._reset_form)
        self.cancel_btn.hide()
        for b in (self.save_btn, self.cancel_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        row2.addWidget(QLabel("Note:"))
        row2.addWidget(self.note_input, 2)
        row2.addWidget(QLabel("Remind:"))
        row2.addWidget(self.remind_spin)
        row2.addWidget(self.cancel_btn)
        row2.addWidget(self.save_btn)
        form_col.addLayout(row2)

        layout.addWidget(form_box)

        # Upcoming birthdays table
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "Next Birthday", "Countdown", "Turning Age", "Note"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)

        # Actions
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.edit_btn = QPushButton("Edit Selected")
        self.delete_btn = QPushButton("Delete Selected")
        self.delete_btn.setObjectName("DangerButton")
        for b in (self.edit_btn, self.delete_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self._edit_selected)
        self.delete_btn.clicked.connect(self._delete_selected)
        actions.addWidget(self.edit_btn)
        actions.addStretch(1)
        actions.addWidget(self.delete_btn)
        layout.addLayout(actions)

        self.refresh()

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _reset_form(self):
        self.editing_id = None
        self.name_input.clear()
        self.note_input.clear()
        self.date_edit.setDate(QDate(2000, 1, 1))
        self.show_year_chk.setChecked(True)
        self.remind_spin.setValue(1)
        self.save_btn.setText("＋  Add Birthday")
        self.cancel_btn.hide()

    def _save_birthday(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.information(self, "Name Required", "Please enter the person's name.")
            return
        qd = self.date_edit.date()
        bdate = date(qd.year(), qd.month(), qd.day())
        show_year = self.show_year_chk.isChecked()
        note = self.note_input.text().strip()
        remind_before = self.remind_spin.value()

        if self.editing_id is None:
            self.manager.add(name, bdate, show_year=show_year, note=note, remind_days_before=remind_before)
            self.status_message.emit(f"Birthday saved for {name}.")
        else:
            self.manager.update(self.editing_id, name, bdate, show_year=show_year, note=note, remind_days_before=remind_before)
            self.status_message.emit(f"Birthday updated for {name}.")
        self._reset_form()
        self.refresh()

    def _edit_selected(self):
        bid = self._selected_id()
        if bid is None:
            self.status_message.emit("Select a birthday row first to edit it.")
            return
        row = self.manager.db.get_birthday(bid)
        if not row:
            return
        self.editing_id = bid
        self.name_input.setText(row["name"])
        bdate = date.fromisoformat(row["birth_date"][:10])
        self.date_edit.setDate(QDate(bdate.year, bdate.month, bdate.day))
        self.show_year_chk.setChecked(bool(row["show_year"]))
        self.note_input.setText(row["note"])
        self.remind_spin.setValue(int(row["remind_days_before"]))
        self.save_btn.setText("Save Birthday")
        self.cancel_btn.show()

    def _delete_selected(self):
        bid = self._selected_id()
        if bid is None:
            self.status_message.emit("Select a birthday row first to delete it.")
            return
        answer = QMessageBox.question(self, "Delete Birthday", "Delete the selected birthday?")
        if answer == QMessageBox.StandardButton.Yes:
            self.manager.delete(bid)
            if self.editing_id == bid:
                self._reset_form()
            self.status_message.emit("Birthday deleted.")
            self.refresh()

    def refresh(self):
        items = self.manager.get_upcoming()
        self.table.setRowCount(len(items))
        for r, item in enumerate(items):
            name_item = QTableWidgetItem(item["name"])
            name_item.setData(Qt.ItemDataRole.UserRole, item["id"])
            days_left = item["days_until"]
            if days_left == 0:
                cd_text = "Today! 🎉"
            elif days_left == 1:
                cd_text = "Tomorrow"
            else:
                cd_text = f"In {days_left} days"
            age_text = f"{item['turning_age']} yrs" if item["turning_age"] is not None else "—"
            self.table.setItem(r, 0, name_item)
            self.table.setItem(r, 1, QTableWidgetItem(item["next_date"].strftime("%d %b %Y")))
            self.table.setItem(r, 2, QTableWidgetItem(cd_text))
            self.table.setItem(r, 3, QTableWidgetItem(age_text))
            self.table.setItem(r, 4, QTableWidgetItem(item["note"]))
