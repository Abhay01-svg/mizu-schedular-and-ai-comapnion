from datetime import date, datetime
from PySide6.QtCore import Qt, QDate, Signal
from PySide6.QtGui import QTextCharFormat, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox, QLineEdit,
    QCheckBox, QPushButton, QDateEdit, QMessageBox, QFormLayout, QGroupBox,
    QCalendarWidget, QTableWidget, QTableWidgetItem, QHeaderView, QScrollArea
)


class PeriodCarePage(QWidget):
    status_message = Signal(str)

    def __init__(self, period_manager):
        super().__init__()
        self.manager = period_manager
        self.db = period_manager.db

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

        title = QLabel("Period Care  ♡")
        title.setObjectName("PageTitle")
        info = QLabel("Private and local on this computer. Predictions are estimates only, not medical advice.")
        info.setObjectName("Muted")
        info.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(info)

        # Two-column layout: Calendar on left, Controls on right
        columns = QHBoxLayout()
        columns.setSpacing(14)

        cal_group = QGroupBox("Cycle Calendar")
        cal_layout = QVBoxLayout(cal_group)
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setMinimumSize(330, 270)
        cal_layout.addWidget(self.calendar)

        legend = QLabel(
            "■ Logged cycle   ■ Predicted window   ■ Advance alert"
        )
        legend.setStyleSheet("color: #5b7290; font-size: 11px; font-weight: 600;")
        legend_html = (
            '<span style="color:#d46b88;">●</span> Logged cycle &nbsp;&nbsp;'
            '<span style="color:#5aa9e6;">●</span> Predicted window &nbsp;&nbsp;'
            '<span style="color:#d99a36;">●</span> Advance alert'
        )
        legend.setTextFormat(Qt.TextFormat.RichText)
        legend.setText(legend_html)
        cal_layout.addWidget(legend)

        self.prediction_label = QLabel()
        self.prediction_label.setWordWrap(True)
        self.prediction_label.setStyleSheet("color:#2a5580; font-weight:700; padding-top:4px;")
        cal_layout.addWidget(self.prediction_label)

        columns.addWidget(cal_group, 1)

        # Settings & actions column
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        settings_box = QGroupBox("Cycle & Reminder Settings")
        form = QFormLayout(settings_box)
        self.enabled_chk = QCheckBox("Enable Period Care")
        self.cycle_spin = QSpinBox()
        self.cycle_spin.setRange(15, 60)
        self.cycle_spin.setSuffix(" days")
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1, 15)
        self.duration_spin.setSuffix(" days")
        self.advance_spin = QSpinBox()
        self.advance_spin.setRange(0, 14)
        self.advance_spin.setSuffix(" days before est. start")

        form.addRow(self.enabled_chk)
        form.addRow("Cycle length", self.cycle_spin)
        form.addRow("Typical duration", self.duration_spin)
        form.addRow("Advance alert", self.advance_spin)

        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save_settings)
        form.addRow(self.save_btn)
        right_col.addWidget(settings_box)

        record_box = QGroupBox("Record Cycle")
        rec_form = QFormLayout(record_box)
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd MMM yyyy")
        self.start_date_edit.setDate(QDate.currentDate())
        rec_form.addRow("Start date", self.start_date_edit)

        btn_row1 = QHBoxLayout()
        self.start_btn = QPushButton("Record Start")
        self.end_btn = QPushButton("Ended Today")
        self.ongoing_btn = QPushButton("Still Ongoing")
        self.start_btn.clicked.connect(self.start_period)
        self.end_btn.clicked.connect(self.end_period)
        self.ongoing_btn.clicked.connect(self.still_ongoing)
        btn_row1.addWidget(self.start_btn)
        btn_row1.addWidget(self.end_btn)
        btn_row1.addWidget(self.ongoing_btn)
        rec_form.addRow(btn_row1)

        right_col.addWidget(record_box)
        columns.addLayout(right_col, 1)
        layout.addLayout(columns)

        # History table
        hist_box = QGroupBox("Recorded Cycle History")
        hist_layout = QVBoxLayout(hist_box)
        self.history_table = QTableWidget(0, 3)
        self.history_table.setHorizontalHeaderLabels(["Start Date", "End Date", "Status"])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setMaximumHeight(165)
        hist_layout.addWidget(self.history_table)

        hist_actions = QHBoxLayout()
        self.del_cycle_btn = QPushButton("Delete Selected Cycle")
        self.del_cycle_btn.clicked.connect(self.delete_selected_cycle)
        self.del_all_btn = QPushButton("Delete All Period Care Data")
        self.del_all_btn.setObjectName("DangerButton")
        self.del_all_btn.clicked.connect(self.delete_data)
        hist_actions.addWidget(self.del_cycle_btn)
        hist_actions.addStretch(1)
        hist_actions.addWidget(self.del_all_btn)
        hist_layout.addLayout(hist_actions)
        layout.addWidget(hist_box)

        self.refresh()

    def _apply_calendar_highlights(self):
        # Clear any prior date formatting
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())
        highlights = self.manager.calendar_highlights()

        fmt_logged = QTextCharFormat()
        fmt_logged.setBackground(QColor("#f9dce5"))
        fmt_logged.setForeground(QColor("#7d2440"))

        fmt_pred = QTextCharFormat()
        fmt_pred.setBackground(QColor("#d9eeff"))
        fmt_pred.setForeground(QColor("#1e4e79"))

        fmt_adv = QTextCharFormat()
        fmt_adv.setBackground(QColor("#fff1d6"))
        fmt_adv.setForeground(QColor("#8a5812"))

        for d in highlights["advance"]:
            self.calendar.setDateTextFormat(QDate(d.year, d.month, d.day), fmt_adv)
        for d in highlights["predicted"]:
            self.calendar.setDateTextFormat(QDate(d.year, d.month, d.day), fmt_pred)
        for d in highlights["logged"]:
            self.calendar.setDateTextFormat(QDate(d.year, d.month, d.day), fmt_logged)

    def _prediction_text(self):
        expected = self.manager.next_expected_start()
        if expected is None:
            return "Record a period start date to calculate your next estimate."
        blended = self.manager.predicted_cycle_length()
        return f"Estimated next start: {expected.strftime('%d %b %Y')} (blended cycle length: {blended} days)."

    def refresh(self):
        profile = self.manager.profile()
        self.enabled_chk.setChecked(bool(profile["enabled"]))
        self.cycle_spin.setValue(int(profile["cycle_length"]))
        self.duration_spin.setValue(int(profile["period_duration"]))
        self.advance_spin.setValue(int(profile["advance_days"]))
        self.prediction_label.setText(self._prediction_text())
        self._apply_calendar_highlights()

        cycles = list(reversed(self.db.get_period_cycles()))
        self.history_table.setRowCount(len(cycles))
        for r, row in enumerate(cycles):
            start_str = date.fromisoformat(row["start_date"]).strftime("%d %b %Y")
            if row["end_date"]:
                end_str = date.fromisoformat(row["end_date"]).strftime("%d %b %Y")
                status = "Logged"
            else:
                end_str = "—"
                status = "Ongoing"
            self.history_table.setItem(r, 0, QTableWidgetItem(start_str))
            self.history_table.setItem(r, 1, QTableWidgetItem(end_str))
            self.history_table.setItem(r, 2, QTableWidgetItem(status))
            self.history_table.item(r, 0).setData(Qt.ItemDataRole.UserRole, row["id"])

    def save_settings(self):
        self.db.save_period_profile(
            self.cycle_spin.value(),
            self.duration_spin.value(),
            self.advance_spin.value(),
            [],
            self.enabled_chk.isChecked(),
        )
        self.manager.data_changed.emit()
        self.refresh()
        self.status_message.emit("Period Care settings saved locally.")
        return True

    def start_period(self):
        if not self.save_settings():
            return
        selected_date = self.start_date_edit.date().toPython()
        if selected_date > date.today():
            QMessageBox.warning(self, "Invalid date", "A period start date cannot be in the future.")
            return
        self.manager.start_period(selected_date)
        self.refresh()
        self.status_message.emit("Period start date recorded.")

    def end_period(self):
        self.manager.end_today()
        self.refresh()
        self.status_message.emit("Period marked as ended.")

    def still_ongoing(self):
        self.manager.still_ongoing()
        self.status_message.emit("Okay. MIZU will check again tomorrow if needed.")

    def delete_selected_cycle(self):
        selected = self.history_table.selectionModel().selectedRows()
        if not selected:
            return
        cycle_id = self.history_table.item(selected[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        self.db.delete_period_cycle(cycle_id)
        self.manager.data_changed.emit()
        self.refresh()
        self.status_message.emit("Selected cycle record deleted.")

    def delete_data(self):
        answer = QMessageBox.question(
            self,
            "Delete Period Care data",
            "Permanently delete all saved cycle dates and Period Care settings? Other MIZU reminders will not be affected.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.db.delete_period_data()
            self.manager.data_changed.emit()
            self.refresh()
            self.status_message.emit("Period Care data deleted. Regular reminders are untouched.")
