import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from database.db_manager import Database


class DatabaseTests(unittest.TestCase):
    def test_add_and_read_reminder(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "test.db")
            due = datetime.now() + timedelta(minutes=5)
            reminder_id = db.add_reminder("Test reminder", due, 15)
            row = db.get(reminder_id)
            self.assertEqual(row["title"], "Test reminder")
            self.assertEqual(row["interval_minutes"], 15)
            db.close()


if __name__ == "__main__":
    unittest.main()
