from datetime import datetime, timedelta
from PySide6.QtCore import QObject, Signal


class ReminderManager(QObject):
    reminder_due = Signal(dict)
    reminders_changed = Signal()

    def __init__(self, database, character):
        super().__init__()
        self.db = database
        self.character = character
        self.paused = False
        self.active_reminder_id = None
        self._last_check_second = None

    def add(self, title, due_at, interval_minutes=0, repeat_occurrences=0, description=""):
        rid = self.db.add_reminder(title.strip(), due_at, interval_minutes, repeat_occurrences, description.strip())
        self.reminders_changed.emit()
        return rid

    def update(self, reminder_id, title, due_at, interval_minutes=0, repeat_occurrences=0, description="", enabled=None):
        self.db.update_reminder(
            reminder_id,
            title.strip(),
            due_at,
            interval_minutes,
            repeat_occurrences,
            description.strip(),
            enabled=enabled,
        )
        if self.active_reminder_id == reminder_id and enabled is False:
            self.active_reminder_id = None
        self.reminders_changed.emit()

    def delete(self, reminder_id):
        self.db.delete(reminder_id)
        if self.active_reminder_id == reminder_id:
            self.active_reminder_id = None
            if self.character:
                self.character.dismiss_active_view()
        self.reminders_changed.emit()

    def set_enabled(self, reminder_id, enabled):
        self.db.set_enabled(reminder_id, enabled)
        if not enabled and self.active_reminder_id == reminder_id:
            self.active_reminder_id = None
        self.reminders_changed.emit()

    def check_due(self):
        if self.paused or self.active_reminder_id is not None:
            return
        now = datetime.now()
        # Fire at most one due reminder at a time; queued reminders remain due.
        for row in self.db.get_enabled():
            due = datetime.fromisoformat(row["due_at"])
            if due <= now:
                data = dict(row)
                self.active_reminder_id = row["id"]
                self.reminder_due.emit(data)
                break

    def reconcile_startup(self):
        # Do not burst old reminders. The normal due check surfaces only one at a time.
        self.check_due()

    def complete(self, reminder_id):
        row = self.db.get(reminder_id)
        if not row:
            self.active_reminder_id = None
            return
        self.db.record(reminder_id, row["title"], "completed")
        completed = self.db.increment_completed(reminder_id)
        total = int(row["repeat_occurrences"] or 0)
        if row["interval_minutes"] > 0 and (total == 0 or completed < total):
            self.db.update_due(reminder_id, datetime.now() + timedelta(minutes=row["interval_minutes"]))
        else:
            self.db.set_enabled(reminder_id, False)
        self.active_reminder_id = None
        self.reminders_changed.emit()

    def snooze(self, reminder_id, minutes=10):
        row = self.db.get(reminder_id)
        if row:
            self.db.record(reminder_id, row["title"], f"snoozed_{minutes}m")
            self.db.update_due(reminder_id, datetime.now() + timedelta(minutes=minutes))
        self.active_reminder_id = None
        self.reminders_changed.emit()

    def dismiss(self, reminder_id):
        row = self.db.get(reminder_id)
        if row:
            self.db.record(reminder_id, row["title"], "dismissed")
            # Dismiss closes this notification but does not complete the reminder.
            # Move the next attempt forward by 10 minutes to avoid an immediate loop.
            self.db.update_due(reminder_id, datetime.now() + timedelta(minutes=10))
        self.active_reminder_id = None
        self.reminders_changed.emit()

    def pause_all(self):
        self.paused = True
        self.reminders_changed.emit()

    def resume_all(self):
        self.paused = False
        self.reminders_changed.emit()
        self.check_due()
