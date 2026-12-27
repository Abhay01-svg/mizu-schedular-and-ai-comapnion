from __future__ import annotations

from datetime import date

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


def _safe_birthday_date(year: int, month: int, day: int) -> date:
    """Handle Feb 29 gracefully in non-leap years."""
    try:
        return date(year, month, day)
    except ValueError:
        return date(year, month, 28)


def next_birthday_date(birth_date: date, today: date | None = None) -> date:
    today = today or date.today()
    candidate = _safe_birthday_date(today.year, birth_date.month, birth_date.day)
    if candidate < today:
        candidate = _safe_birthday_date(today.year + 1, birth_date.month, birth_date.day)
    return candidate


def days_until_birthday(birth_date: date, today: date | None = None) -> int:
    today = today or date.today()
    return (next_birthday_date(birth_date, today) - today).days


def turning_age(birth_date: date, today: date | None = None) -> int:
    today = today or date.today()
    nxt = next_birthday_date(birth_date, today)
    return max(0, nxt.year - birth_date.year)


class BirthdayManager(QObject):
    birthday_due = Signal(dict)
    birthdays_changed = Signal()

    def __init__(self, database):
        super().__init__()
        self.db = database

    def add(self, name: str, birth_date: date, show_year: bool = True, note: str = "", remind_days_before: int = 1):
        bid = self.db.add_birthday(name, birth_date, show_year=show_year, note=note, remind_days_before=remind_days_before)
        self.birthdays_changed.emit()
        return bid

    def update(self, birthday_id: int, name: str, birth_date: date, show_year: bool = True, note: str = "", remind_days_before: int = 1):
        self.db.update_birthday(birthday_id, name, birth_date, show_year=show_year, note=note, remind_days_before=remind_days_before)
        self.birthdays_changed.emit()

    def delete(self, birthday_id: int):
        self.db.delete_birthday(birthday_id)
        self.birthdays_changed.emit()

    def get_upcoming(self, limit: int | None = None, today: date | None = None) -> list[dict]:
        today = today or date.today()
        items = []
        for row in self.db.get_birthdays():
            try:
                bdate = date.fromisoformat(row["birth_date"][:10])
            except ValueError:
                continue
            nxt = next_birthday_date(bdate, today)
            days_left = (nxt - today).days
            age = turning_age(bdate, today) if row["show_year"] else None
            items.append({
                "id": row["id"],
                "name": row["name"],
                "birth_date": bdate,
                "next_date": nxt,
                "days_until": days_left,
                "turning_age": age,
                "show_year": bool(row["show_year"]),
                "note": row["note"],
                "remind_days_before": int(row["remind_days_before"]),
                "last_notified_date": row["last_notified_date"],
            })
        items.sort(key=lambda x: (x["days_until"], x["name"].lower()))
        if limit is not None:
            return items[:int(limit)]
        return items

    def check_due(self, today: date | None = None) -> list[dict]:
        today = today or date.today()
        today_iso = today.isoformat()
        notified = []
        for item in self.get_upcoming(today=today):
            if item["last_notified_date"] == today_iso:
                continue
            days_left = item["days_until"]
            remind_before = item["remind_days_before"]
            if days_left == 0 or (remind_before > 0 and days_left == remind_before):
                self.db.mark_birthday_notified(item["id"], today_iso)
                notified.append(item)
                self.birthday_due.emit(item)
        if notified:
            self.birthdays_changed.emit()
        return notified
