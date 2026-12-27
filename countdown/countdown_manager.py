from __future__ import annotations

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


def format_seconds(total_seconds: int) -> str:
    sec = max(0, int(total_seconds))
    days, rem = divmod(sec, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}:{mins:02d}:{secs:02d}"
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


class CountdownManager(QObject):
    countdown_finished = Signal(dict)
    countdowns_changed = Signal()

    def __init__(self, database):
        super().__init__()
        self.db = database

    def add_duration(self, title: str, duration_seconds: int, start_now: bool = True):
        dur = max(1, int(duration_seconds))
        if start_now:
            target = datetime.now() + timedelta(seconds=dur)
            status = "running"
        else:
            target = ""
            status = "idle"
        cid = self.db.add_countdown(title, mode="duration", duration_seconds=dur, target_at=target, status=status)
        self.countdowns_changed.emit()
        return cid

    def add_event(self, title: str, target_at: datetime):
        now = datetime.now()
        diff = (target_at - now).total_seconds()
        rem = max(0, int(diff))
        status = "running" if diff > 0 else "completed"
        cid = self.db.add_countdown(title, mode="event", duration_seconds=rem, target_at=target_at, status=status)
        self.countdowns_changed.emit()
        return cid

    def start(self, countdown_id: int):
        row = self.db.get_countdown(countdown_id)
        if not row:
            return
        if row["mode"] == "event":
            if row["target_at"]:
                self.db.update_countdown_state(countdown_id, status="running", notified=False)
        else:
            rem = int(row["remaining_seconds"]) or int(row["duration_seconds"])
            if rem <= 0:
                return
            target = datetime.now() + timedelta(seconds=rem)
            self.db.update_countdown_state(countdown_id, remaining_seconds=rem, target_at=target, status="running", notified=False)
        self.countdowns_changed.emit()

    def pause(self, countdown_id: int):
        row = self.db.get_countdown(countdown_id)
        if not row or row["status"] != "running":
            return
        rem = self.get_remaining_seconds(row)
        self.db.update_countdown_state(countdown_id, remaining_seconds=rem, status="paused")
        self.countdowns_changed.emit()

    def reset(self, countdown_id: int):
        row = self.db.get_countdown(countdown_id)
        if not row or row["mode"] != "duration":
            return
        self.db.update_countdown_state(
            countdown_id,
            remaining_seconds=int(row["duration_seconds"]),
            target_at="",
            status="idle",
            notified=False,
        )
        self.countdowns_changed.emit()

    def delete(self, countdown_id: int):
        self.db.delete_countdown(countdown_id)
        self.countdowns_changed.emit()

    def get_remaining_seconds(self, row, now: datetime | None = None) -> int:
        now = now or datetime.now()
        if row["status"] == "completed":
            return 0
        if row["status"] in ("paused", "idle") and row["mode"] == "duration":
            return max(0, int(row["remaining_seconds"]))
        if row["target_at"]:
            try:
                target = datetime.fromisoformat(row["target_at"])
                return max(0, int((target - now).total_seconds()))
            except ValueError:
                return 0
        return max(0, int(row["remaining_seconds"]))

    def get_active_summaries(self, now: datetime | None = None) -> list[str]:
        now = now or datetime.now()
        summaries = []
        for row in self.db.get_countdowns():
            if row["status"] == "running":
                rem = self.get_remaining_seconds(row, now)
                summaries.append(f"{row['title']} ({format_seconds(rem)} left)")
        return summaries

    def check_finished(self, now: datetime | None = None):
        now = now or datetime.now()
        finished = []
        for row in self.db.get_countdowns():
            if row["status"] != "running":
                continue
            rem = self.get_remaining_seconds(row, now)
            if rem <= 0:
                self.db.update_countdown_state(row["id"], remaining_seconds=0, status="completed", notified=True)
                data = dict(row)
                finished.append(data)
                self.countdown_finished.emit(data)
        if finished:
            self.countdowns_changed.emit()
        return finished
