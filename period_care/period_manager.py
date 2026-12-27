import json
from datetime import date, datetime, timedelta
from PySide6.QtCore import QObject, Signal


class PeriodCareManager(QObject):
    pad_due = Signal(str)
    advance_due = Signal(int)
    end_confirmation_due = Signal()
    data_changed = Signal()

    def __init__(self, database):
        super().__init__()
        self.db = database

    def profile(self):
        row = self.db.get_period_profile()
        data = dict(row)
        try:
            data["pad_times_list"] = json.loads(data.get("pad_times", "[]"))
        except (TypeError, ValueError):
            data["pad_times_list"] = ["08:00", "12:00", "16:00", "20:00"]
        return data

    def predicted_cycle_length(self):
        """Blend user-configured cycle length with observed historical average."""
        profile = self.profile()
        configured = int(profile["cycle_length"])
        cycles = self.db.get_period_cycles()
        starts = [date.fromisoformat(row["start_date"]) for row in cycles]
        intervals = [(starts[i] - starts[i - 1]).days for i in range(1, len(starts))]
        intervals = [n for n in intervals[-6:] if 15 <= n <= 60]
        if not intervals:
            return configured
        observed = round(sum(intervals) / len(intervals))
        return max(15, min(60, round((configured + observed) / 2)))

    def next_expected_start(self):
        cycles = self.db.get_period_cycles()
        if not cycles:
            return None
        latest = date.fromisoformat(cycles[-1]["start_date"])
        return latest + timedelta(days=self.predicted_cycle_length())

    def calendar_highlights(self):
        """Return date sets for calendar rendering: logged, predicted, advance."""
        profile = self.profile()
        duration = max(1, int(profile["period_duration"]))
        advance_days = max(0, int(profile["advance_days"]))
        cycles = self.db.get_period_cycles()
        logged = set()
        today = date.today()
        for row in cycles:
            start = date.fromisoformat(row["start_date"])
            if row["end_date"]:
                end = date.fromisoformat(row["end_date"])
            else:
                end = max(today, start + timedelta(days=duration - 1))
            cursor = start
            while cursor <= end and (cursor - start).days < 31:
                logged.add(cursor)
                cursor += timedelta(days=1)

        predicted = set()
        advance = set()
        expected = self.next_expected_start()
        if expected is not None:
            for offset in range(duration):
                predicted.add(expected + timedelta(days=offset))
            for offset in range(1, advance_days + 1):
                day = expected - timedelta(days=offset)
                if day not in logged:
                    advance.add(day)

        return {"logged": logged, "predicted": predicted, "advance": advance}

    def summary_status(self):
        profile = self.profile()
        if not profile["enabled"]:
            return "Paused"
        if profile["active"]:
            cycles = self.db.get_period_cycles()
            if cycles:
                started = date.fromisoformat(cycles[-1]["start_date"])
                expected_end = started + timedelta(days=int(profile["period_duration"]) - 1)
                if today >= expected_end and profile["end_prompted"] != today_text:
                    self.db.mark_period_end_prompt(today_text)
                    self.end_confirmation_due.emit()
            return
        expected = self.next_expected_start()
        if expected is not None:
            days_left = (expected - today).days
            if 0 <= days_left <= int(profile["advance_days"]) and profile["last_advance_alert"] != today_text:
                self.db.mark_period_advance_alert(today_text)
                self.advance_due.emit(days_left)


    def check(self):
        profile = self.profile()
        if not profile["enabled"]:
            return
        today = date.today()
        today_text = today.isoformat()
        if profile["active"]:
            cycles = self.db.get_period_cycles()
            if cycles:
                started = date.fromisoformat(cycles[-1]["start_date"])
                expected_end = started + timedelta(days=int(profile["period_duration"]) - 1)
                if today >= expected_end and profile["end_prompted"] != today_text:
                    self.db.mark_period_end_prompt(today_text)
                    self.end_confirmation_due.emit()
            return
        expected = self.next_expected_start()
        if expected is not None:
            days_left = (expected - today).days
            if 0 <= days_left <= int(profile["advance_days"]) and profile["last_advance_alert"] != today_text:
                self.db.mark_period_advance_alert(today_text)
                self.advance_due.emit(days_left)

    def start_period(self, start_date):
        """Record a period start date (fixes Build04 missing method)."""
        self.db.start_period(start_date)
        self.data_changed.emit()

    def start_today(self):
        self.start_period(date.today())

    def end_today(self):
        self.db.end_period(date.today())
        self.data_changed.emit()

    def still_ongoing(self):
        # Keep today's prompt marker so the user is not asked repeatedly.
        # The next check becomes eligible on the following calendar day.
        return None
