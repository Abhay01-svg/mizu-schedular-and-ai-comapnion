import sqlite3
import unittest
from datetime import datetime, timedelta, date
from pathlib import Path
from tempfile import TemporaryDirectory
from database.db_manager import Database


class Build04MigrationTests(unittest.TestCase):
    def test_migrates_existing_build03_database_without_losing_reminders(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "mizu.db"
            old = sqlite3.connect(path)
            old.executescript("""
                CREATE TABLE reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    interval_minutes INTEGER NOT NULL DEFAULT 0,
                    repeat_occurrences INTEGER NOT NULL DEFAULT 0,
                    completed_occurrences INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reminder_id INTEGER,
                    title TEXT NOT NULL,
                    action TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                );
            """)
            old.execute(
                "INSERT INTO reminders(title,due_at,interval_minutes,repeat_occurrences,completed_occurrences,enabled,created_at) VALUES(?,?,?,?,?,?,?)",
                ("Old Build03 reminder", (datetime.now()+timedelta(hours=1)).isoformat(), 0, 0, 0, 1, datetime.now().isoformat())
            )
            old.commit(); old.close()
            db = Database(path)
            rows = db.get_all()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Old Build03 reminder")
            self.assertEqual(rows[0]["description"], "")
            self.assertIsNotNone(db.get_period_profile())
            db.close()

    def test_period_data_deletion_does_not_delete_regular_reminders(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            rid = db.add_reminder("Keep me", datetime.now()+timedelta(minutes=5))
            db.start_period(date.today())
            db.delete_period_data()
            self.assertEqual(db.get(rid)["title"], "Keep me")
            self.assertEqual(len(db.get_period_cycles()), 0)
            self.assertEqual(db.get_period_profile()["enabled"], 0)
            db.close()


if __name__ == "__main__":
    unittest.main()
