import json
import sqlite3
from datetime import datetime, date
from pathlib import Path


def backup_sqlite_file(source_path: Path, target_path: Path) -> bool:
    """Safely back up a SQLite database (including committed WAL data) via SQLite's backup API."""
    source_path = Path(source_path)
    target_path = Path(target_path)
    if not source_path.exists():
        return False
    target_path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(source_path))
    target = sqlite3.connect(str(target_path))
    try:
        source.backup(target)
        return True
    finally:
        target.close()
        source.close()


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            due_at TEXT NOT NULL,
            interval_minutes INTEGER NOT NULL DEFAULT 0,
            repeat_occurrences INTEGER NOT NULL DEFAULT 0,
            completed_occurrences INTEGER NOT NULL DEFAULT 0,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reminder_id INTEGER,
            title TEXT NOT NULL,
            action TEXT NOT NULL,
            occurred_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS period_profile (
            id INTEGER PRIMARY KEY CHECK(id=1),
            cycle_length INTEGER NOT NULL DEFAULT 28,
            period_duration INTEGER NOT NULL DEFAULT 5,
            advance_days INTEGER NOT NULL DEFAULT 2,
            pad_times TEXT NOT NULL DEFAULT '["08:00","12:00","16:00","20:00"]',
            enabled INTEGER NOT NULL DEFAULT 1,
            active INTEGER NOT NULL DEFAULT 0,
            last_advance_alert TEXT NOT NULL DEFAULT '',
            end_prompted TEXT NOT NULL DEFAULT '',
            last_pad_slot TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS period_cycles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_date TEXT NOT NULL,
            end_date TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS period_pad_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reminder_date TEXT NOT NULL,
            slot TEXT NOT NULL,
            UNIQUE(reminder_date, slot)
        );
        CREATE TABLE IF NOT EXISTS alarms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL,
            time_hhmm TEXT NOT NULL,
            days_json TEXT NOT NULL DEFAULT '[]',
            enabled INTEGER NOT NULL DEFAULT 1,
            sound_enabled INTEGER NOT NULL DEFAULT 1,
            last_triggered TEXT NOT NULL DEFAULT '',
            snooze_until TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS countdowns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'duration',
            duration_seconds INTEGER NOT NULL DEFAULT 0,
            remaining_seconds INTEGER NOT NULL DEFAULT 0,
            target_at TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'idle',
            notified INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS birthdays (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            birth_date TEXT NOT NULL,
            show_year INTEGER NOT NULL DEFAULT 1,
            note TEXT NOT NULL DEFAULT '',
            remind_days_before INTEGER NOT NULL DEFAULT 1,
            last_notified_date TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        """)
        # Safe migration for databases created by Build01-Build03.
        columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(reminders)")}
        if "description" not in columns:
            self.conn.execute("ALTER TABLE reminders ADD COLUMN description TEXT NOT NULL DEFAULT ''")
        if "repeat_occurrences" not in columns:
            self.conn.execute("ALTER TABLE reminders ADD COLUMN repeat_occurrences INTEGER NOT NULL DEFAULT 0")
        if "completed_occurrences" not in columns:
            self.conn.execute("ALTER TABLE reminders ADD COLUMN completed_occurrences INTEGER NOT NULL DEFAULT 0")
        self.conn.execute("INSERT OR IGNORE INTO period_profile(id) VALUES(1)")
        self.conn.commit()

    def add_reminder(self, title, due_at, interval_minutes=0, repeat_occurrences=0, description=""):
        now = datetime.now().isoformat(timespec="seconds")
        cur = self.conn.execute(
            "INSERT INTO reminders(title, description, due_at, interval_minutes, repeat_occurrences, completed_occurrences, enabled, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (title, description or "", due_at.isoformat(timespec="seconds"), int(interval_minutes), int(repeat_occurrences), 0, 1, now)
        )
        self.conn.commit()
        return cur.lastrowid

    def update_reminder(self, reminder_id, title, due_at, interval_minutes=0, repeat_occurrences=0, description="", enabled=None):
        if enabled is None:
            self.conn.execute(
                "UPDATE reminders SET title=?, description=?, due_at=?, interval_minutes=?, repeat_occurrences=? WHERE id=?",
                (title, description or "", due_at.isoformat(timespec="seconds"), int(interval_minutes), int(repeat_occurrences), reminder_id)
            )
        else:
            self.conn.execute(
                "UPDATE reminders SET title=?, description=?, due_at=?, interval_minutes=?, repeat_occurrences=?, enabled=? WHERE id=?",
                (title, description or "", due_at.isoformat(timespec="seconds"), int(interval_minutes), int(repeat_occurrences), 1 if enabled else 0, reminder_id)
            )
        self.conn.commit()

    def get_enabled(self):
        return self.conn.execute(
            "SELECT * FROM reminders WHERE enabled=1 ORDER BY due_at"
        ).fetchall()

    def get_all(self):
        return self.conn.execute(
            "SELECT * FROM reminders ORDER BY enabled DESC, due_at"
        ).fetchall()

    def get_filtered(self, status="all", search=""):
        """status: 'all' | 'active' | 'completed'."""
        clauses = []
        params = []
        if status == "active":
            clauses.append("enabled=1")
        elif status == "completed":
            clauses.append("enabled=0")
        search = (search or "").strip()
        if search:
            like = f"%{search}%"
            clauses.append("(title LIKE ? OR description LIKE ?)")
            params.extend([like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM reminders {where} ORDER BY enabled DESC, due_at"
        return self.conn.execute(sql, params).fetchall()

    def get_upcoming(self, limit=6):
        return self.conn.execute(
            "SELECT * FROM reminders WHERE enabled=1 ORDER BY due_at LIMIT ?",
            (int(limit),)
        ).fetchall()

    def get_stats(self):
        today_str = date.today().isoformat()
        total = self.conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0]
        active = self.conn.execute("SELECT COUNT(*) FROM reminders WHERE enabled=1").fetchone()[0]
        completed = total - active
        due_today = self.conn.execute(
            "SELECT COUNT(*) FROM reminders WHERE enabled=1 AND substr(due_at, 1, 10) <= ?",
            (today_str,)
        ).fetchone()[0]
        repeating = self.conn.execute(
            "SELECT COUNT(*) FROM reminders WHERE enabled=1 AND interval_minutes > 0"
        ).fetchone()[0]
        alarms_active = self.conn.execute("SELECT COUNT(*) FROM alarms WHERE enabled=1").fetchone()[0]
        countdowns_running = self.conn.execute("SELECT COUNT(*) FROM countdowns WHERE status='running'").fetchone()[0]
        birthdays_total = self.conn.execute("SELECT COUNT(*) FROM birthdays").fetchone()[0]
        return {
            "total": total,
            "active": active,
            "completed": completed,
            "due_today": due_today,
            "repeating": repeating,
            "alarms_active": alarms_active,
            "countdowns_running": countdowns_running,
            "birthdays_total": birthdays_total,
        }

    def get_history(self, limit=30):
        return self.conn.execute(
            "SELECT * FROM history ORDER BY occurred_at DESC, id DESC LIMIT ?",
            (int(limit),)
        ).fetchall()

    def get(self, reminder_id):
        return self.conn.execute("SELECT * FROM reminders WHERE id=?", (reminder_id,)).fetchone()

    def update_due(self, reminder_id, due_at):
        self.conn.execute(
            "UPDATE reminders SET due_at=? WHERE id=?",
            (due_at.isoformat(timespec="seconds"), reminder_id)
        )
        self.conn.commit()

    def set_enabled(self, reminder_id, enabled):
        self.conn.execute(
            "UPDATE reminders SET enabled=? WHERE id=?",
            (1 if enabled else 0, reminder_id)
        )
        self.conn.commit()

    def increment_completed(self, reminder_id):
        self.conn.execute(
            "UPDATE reminders SET completed_occurrences=completed_occurrences+1 WHERE id=?",
            (reminder_id,)
        )
        self.conn.commit()
        row = self.get(reminder_id)
        return row["completed_occurrences"] if row else 0

    def record(self, reminder_id, title, action):
        self.conn.execute(
            "INSERT INTO history(reminder_id,title,action,occurred_at) VALUES(?,?,?,?)",
            (reminder_id, title, action, datetime.now().isoformat(timespec="seconds"))
        )
        self.conn.commit()

    def delete(self, reminder_id):
        self.conn.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))
        self.conn.commit()

    # ---------------- Alarms ----------------
    def add_alarm(self, label, time_hhmm, days=None, enabled=True, sound_enabled=True):
        now = datetime.now().isoformat(timespec="seconds")
        days_list = sorted({int(d) for d in (days or []) if 0 <= int(d) <= 6})
        cur = self.conn.execute(
            "INSERT INTO alarms(label, time_hhmm, days_json, enabled, sound_enabled, last_triggered, snooze_until, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (label.strip() or "Alarm", time_hhmm, json.dumps(days_list), 1 if enabled else 0, 1 if sound_enabled else 0, "", "", now),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_alarm(self, alarm_id, label, time_hhmm, days=None, enabled=None, sound_enabled=None):
        existing = self.get_alarm(alarm_id)
        if not existing:
            return
        days_list = sorted({int(d) for d in (days or []) if 0 <= int(d) <= 6})
        en = existing["enabled"] if enabled is None else (1 if enabled else 0)
        se = existing["sound_enabled"] if sound_enabled is None else (1 if sound_enabled else 0)
        self.conn.execute(
            "UPDATE alarms SET label=?, time_hhmm=?, days_json=?, enabled=?, sound_enabled=?, last_triggered='', snooze_until='' WHERE id=?",
            (label.strip() or "Alarm", time_hhmm, json.dumps(days_list), en, se, int(alarm_id)),
        )
        self.conn.commit()

    def get_alarms(self, enabled_only=False):
        if enabled_only:
            return self.conn.execute("SELECT * FROM alarms WHERE enabled=1 ORDER BY time_hhmm").fetchall()
        return self.conn.execute("SELECT * FROM alarms ORDER BY enabled DESC, time_hhmm").fetchall()

    def get_alarm(self, alarm_id):
        return self.conn.execute("SELECT * FROM alarms WHERE id=?", (int(alarm_id),)).fetchone()

    def set_alarm_enabled(self, alarm_id, enabled):
        self.conn.execute(
            "UPDATE alarms SET enabled=?, snooze_until='' WHERE id=?",
            (1 if enabled else 0, int(alarm_id)),
        )
        self.conn.commit()

    def mark_alarm_triggered(self, alarm_id, stamp):
        self.conn.execute(
            "UPDATE alarms SET last_triggered=?, snooze_until='' WHERE id=?",
            (stamp, int(alarm_id)),
        )
        self.conn.commit()

    def set_alarm_snooze(self, alarm_id, snooze_until_iso):
        self.conn.execute(
            "UPDATE alarms SET snooze_until=? WHERE id=?",
            (snooze_until_iso, int(alarm_id)),
        )
        self.conn.commit()

    def delete_alarm(self, alarm_id):
        self.conn.execute("DELETE FROM alarms WHERE id=?", (int(alarm_id),))
        self.conn.commit()

    # ---------------- Countdowns ----------------
    def add_countdown(self, title, mode="duration", duration_seconds=0, target_at="", status="idle"):
        now = datetime.now().isoformat(timespec="seconds")
        dur = max(0, int(duration_seconds))
        target_str = target_at.isoformat(timespec="seconds") if isinstance(target_at, datetime) else str(target_at or "")
        cur = self.conn.execute(
            "INSERT INTO countdowns(title, mode, duration_seconds, remaining_seconds, target_at, status, notified, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (title.strip() or "Countdown", mode, dur, dur, target_str, status, 0, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_countdowns(self):
        return self.conn.execute(
            "SELECT * FROM countdowns ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'paused' THEN 1 WHEN 'idle' THEN 2 ELSE 3 END, id DESC"
        ).fetchall()

    def get_countdown(self, countdown_id):
        return self.conn.execute("SELECT * FROM countdowns WHERE id=?", (int(countdown_id),)).fetchone()

    def update_countdown_state(self, countdown_id, *, remaining_seconds=None, target_at=None, status=None, notified=None):
        row = self.get_countdown(countdown_id)
        if not row:
            return
        rem = row["remaining_seconds"] if remaining_seconds is None else max(0, int(remaining_seconds))
        tgt = row["target_at"] if target_at is None else (
            target_at.isoformat(timespec="seconds") if isinstance(target_at, datetime) else str(target_at)
        )
        st = row["status"] if status is None else str(status)
        nt = row["notified"] if notified is None else (1 if notified else 0)
        self.conn.execute(
            "UPDATE countdowns SET remaining_seconds=?, target_at=?, status=?, notified=? WHERE id=?",
            (rem, tgt, st, nt, int(countdown_id)),
        )
        self.conn.commit()

    def delete_countdown(self, countdown_id):
        self.conn.execute("DELETE FROM countdowns WHERE id=?", (int(countdown_id),))
        self.conn.commit()

    # ---------------- Birthdays ----------------
    def add_birthday(self, name, birth_date, show_year=True, note="", remind_days_before=1):
        now = datetime.now().isoformat(timespec="seconds")
        bdate = birth_date.isoformat() if isinstance(birth_date, (date, datetime)) else str(birth_date)
        cur = self.conn.execute(
            "INSERT INTO birthdays(name, birth_date, show_year, note, remind_days_before, last_notified_date, created_at) VALUES(?,?,?,?,?,?,?)",
            (name.strip(), bdate[:10], 1 if show_year else 0, (note or "").strip(), max(0, int(remind_days_before)), "", now),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_birthday(self, birthday_id, name, birth_date, show_year=True, note="", remind_days_before=1):
        bdate = birth_date.isoformat() if isinstance(birth_date, (date, datetime)) else str(birth_date)
        self.conn.execute(
            "UPDATE birthdays SET name=?, birth_date=?, show_year=?, note=?, remind_days_before=? WHERE id=?",
            (name.strip(), bdate[:10], 1 if show_year else 0, (note or "").strip(), max(0, int(remind_days_before)), int(birthday_id)),
        )
        self.conn.commit()

    def get_birthdays(self):
        return self.conn.execute("SELECT * FROM birthdays ORDER BY name COLLATE NOCASE").fetchall()

    def get_birthday(self, birthday_id):
        return self.conn.execute("SELECT * FROM birthdays WHERE id=?", (int(birthday_id),)).fetchone()

    def mark_birthday_notified(self, birthday_id, day_iso):
        self.conn.execute(
            "UPDATE birthdays SET last_notified_date=? WHERE id=?",
            (day_iso, int(birthday_id)),
        )
        self.conn.commit()

    def delete_birthday(self, birthday_id):
        self.conn.execute("DELETE FROM birthdays WHERE id=?", (int(birthday_id),))
        self.conn.commit()

    def backup_to(self, target_path: Path) -> bool:
        target_path = Path(target_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(target_path))
        try:
            self.conn.backup(target)
            return True
        finally:
            target.close()

    def close(self):
        self.conn.close()

    # Period Care data is stored locally in this existing SQLite database.
    def get_period_profile(self):
        return self.conn.execute("SELECT * FROM period_profile WHERE id=1").fetchone()

    def save_period_profile(self, cycle_length, period_duration, advance_days, pad_times, enabled=True):
        self.conn.execute(
            "UPDATE period_profile SET cycle_length=?, period_duration=?, advance_days=?, pad_times=?, enabled=? WHERE id=1",
            (int(cycle_length), int(period_duration), int(advance_days), json.dumps(list(pad_times)), 1 if enabled else 0)
        )
        self.conn.commit()

    def get_period_cycles(self):
        return self.conn.execute("SELECT * FROM period_cycles ORDER BY start_date").fetchall()

    def start_period(self, start_date):
        existing = self.conn.execute(
            "SELECT id FROM period_cycles WHERE end_date='' ORDER BY start_date DESC LIMIT 1"
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE period_cycles SET start_date=? WHERE id=?",
                (start_date.isoformat(), existing["id"])
            )
        else:
            self.conn.execute(
                "INSERT INTO period_cycles(start_date,end_date) VALUES(?, '')",
                (start_date.isoformat(),)
            )
        self.conn.execute("UPDATE period_profile SET active=1, end_prompted='', last_pad_slot='' WHERE id=1")
        self.conn.commit()

    def end_period(self, end_date):
        row = self.conn.execute(
            "SELECT id FROM period_cycles WHERE end_date='' ORDER BY start_date DESC LIMIT 1"
        ).fetchone()
        if row:
            self.conn.execute(
                "UPDATE period_cycles SET end_date=? WHERE id=?",
                (end_date.isoformat(), row["id"])
            )
        self.conn.execute("UPDATE period_profile SET active=0, end_prompted='', last_pad_slot='' WHERE id=1")
        self.conn.commit()

    def delete_period_cycle(self, cycle_id):
        self.conn.execute("DELETE FROM period_cycles WHERE id=?", (cycle_id,))
        remaining_open = self.conn.execute(
            "SELECT id FROM period_cycles WHERE end_date='' LIMIT 1"
        ).fetchone()
        if not remaining_open:
            self.conn.execute("UPDATE period_profile SET active=0 WHERE id=1")
        self.conn.commit()

    def mark_period_advance_alert(self, day):
        self.conn.execute("UPDATE period_profile SET last_advance_alert=? WHERE id=1", (day,))
        self.conn.commit()

    def mark_period_end_prompt(self, day):
        self.conn.execute("UPDATE period_profile SET end_prompted=? WHERE id=1", (day,))
        self.conn.commit()

    def reset_period_end_prompt(self):
        self.conn.execute("UPDATE period_profile SET end_prompted='' WHERE id=1")
        self.conn.commit()

    def log_pad_reminder(self, day, slot):
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO period_pad_log(reminder_date,slot) VALUES(?,?)",
            (day, slot)
        )
        self.conn.commit()
        return cur.rowcount == 1

    def delete_period_data(self):
        self.conn.execute("DELETE FROM period_cycles")
        self.conn.execute("DELETE FROM period_pad_log")
        self.conn.execute(
            "UPDATE period_profile SET cycle_length=28, period_duration=5, advance_days=2, pad_times=?, enabled=0, active=0, last_advance_alert='', end_prompted='', last_pad_slot='' WHERE id=1",
            ('["08:00","12:00","16:00","20:00"]',)
        )
        self.conn.commit()
