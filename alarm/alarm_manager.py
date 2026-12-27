from __future__ import annotations

import json
from datetime import datetime, timedelta

try:
    from PySide6.QtCore import QObject, Signal
except ImportError:  # pragma: no cover - allows headless unit tests without PySide6
    class QObject:  # type: ignore
        def __init__(self, *args, **kwargs):
            pass

    class _DummySignal:
        def __init__(self, *args, **kwargs):
            self._slots = []

        def connect(self, fn):
            self._slots.append(fn)

        def emit(self, *args):
            for fn in list(self._slots):
                fn(*args)

    def Signal(*args, **kwargs):  # type: ignore
        return _DummySignal()


DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def format_alarm_days(days_json: str) -> str:
    try:
        days = sorted({int(d) for d in json.loads(days_json or "[]") if 0 <= int(d) <= 6})
    except Exception:
        days = []
    if not days:
        return "Once"
    if days == [0, 1, 2, 3, 4, 5, 6]:
        return "Every day"
    if days == [0, 1, 2, 3, 4]:
        return "Weekdays"
    if days == [5, 6]:
        return "Weekends"
    return ", ".join(DAY_NAMES[d] for d in days)


class AlarmManager(QObject):
    alarm_due = Signal(dict)
    alarms_changed = Signal()

    def __init__(self, database):
        super().__init__()
        self.db = database

    def add(self, label: str, time_hhmm: str, days=None, enabled: bool = True, sound_enabled: bool = True):
        aid = self.db.add_alarm(label, time_hhmm, days=days, enabled=enabled, sound_enabled=sound_enabled)
        self.alarms_changed.emit()
        return aid

    def update(self, alarm_id: int, label: str, time_hhmm: str, days=None, enabled=None, sound_enabled=None):
        self.db.update_alarm(alarm_id, label, time_hhmm, days=days, enabled=enabled, sound_enabled=sound_enabled)
        self.alarms_changed.emit()

    def set_enabled(self, alarm_id: int, enabled: bool):
        self.db.set_alarm_enabled(alarm_id, enabled)
        self.alarms_changed.emit()

    def delete(self, alarm_id: int):
        self.db.delete_alarm(alarm_id)
        self.alarms_changed.emit()

    def snooze(self, alarm_id: int, minutes: int = 5):
        until = datetime.now() + timedelta(minutes=int(minutes))
        self.db.set_alarm_snooze(alarm_id, until.isoformat(timespec="seconds"))
        self.alarms_changed.emit()

    def check_due(self, now: datetime | None = None):
        now = now or datetime.now()
        minute_stamp = now.strftime("%Y-%m-%d %H:%M")
        hhmm = now.strftime("%H:%M")
        weekday = now.weekday()

        due_alarms = []
        for row in self.db.get_alarms(enabled_only=True):
            # 1) Check snooze target first
            snooze_str = row["snooze_until"] or ""
            if snooze_str:
                try:
                    snooze_dt = datetime.fromisoformat(snooze_str)
                except ValueError:
                    snooze_dt = None
                if snooze_dt and snooze_dt <= now:
                    self.db.mark_alarm_triggered(row["id"], minute_stamp)
                    data = dict(row)
                    due_alarms.append(data)
                    self.alarm_due.emit(data)
                    continue

            # 2) Normal scheduled trigger (once per minute)
            if row["last_triggered"] == minute_stamp:
                continue
            if row["time_hhmm"] != hhmm:
                continue

            try:
                days = json.loads(row["days_json"] or "[]")
            except Exception:
                days = []
            if days and weekday not in days:
                continue

            self.db.mark_alarm_triggered(row["id"], minute_stamp)
            if not days:
                # One-time alarm automatically disables after ringing
                self.db.set_alarm_enabled(row["id"], False)
            data = dict(row)
            due_alarms.append(data)
            self.alarm_due.emit(data)

        if due_alarms:
            self.alarms_changed.emit()
        return due_alarms
