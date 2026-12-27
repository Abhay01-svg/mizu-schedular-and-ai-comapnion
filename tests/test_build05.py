import json
import sqlite3
import unittest
from datetime import datetime, timedelta, date
from pathlib import Path
from tempfile import TemporaryDirectory

from core.config import load_settings, save_settings, extract_voice_settings
from core.companion import generate_companion_reply
from database.db_manager import Database, backup_sqlite_file


class Build05Tests(unittest.TestCase):
    def test_update_filter_search_and_stats(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            soon = datetime.now() + timedelta(minutes=30)
            later = datetime.now() + timedelta(days=2)
            r1 = db.add_reminder("Drink water", soon, 60, 0, "Stay hydrated")
            r2 = db.add_reminder("Read book", later, 0, 1, "Chapter 4")

            # Edit reminder
            db.update_reminder(r1, "Drink warm water", soon, 45, 5, "Morning cup")
            row = db.get(r1)
            self.assertEqual(row["title"], "Drink warm water")
            self.assertEqual(row["interval_minutes"], 45)
            self.assertEqual(row["repeat_occurrences"], 5)
            self.assertEqual(row["description"], "Morning cup")

            # Mark r2 completed
            db.set_enabled(r2, False)

            # Filters & search
            self.assertEqual(len(db.get_filtered("all")), 2)
            self.assertEqual(len(db.get_filtered("active")), 1)
            self.assertEqual(len(db.get_filtered("completed")), 1)
            self.assertEqual(len(db.get_filtered("all", "Chapter")), 1)
            self.assertEqual(len(db.get_filtered("active", "warm")), 1)

            # Stats
            stats = db.get_stats()
            self.assertEqual(stats["total"], 2)
            self.assertEqual(stats["active"], 1)
            self.assertEqual(stats["completed"], 1)
            self.assertEqual(stats["repeating"], 1)
            db.close()

    def test_sqlite_backup_preserves_records(self):
        with TemporaryDirectory() as folder:
            src = Path(folder) / "mizu.db"
            bak = Path(folder) / "mizu_pre_build05_backup.db"
            db = Database(src)
            db.add_reminder("Keep safely", datetime.now() + timedelta(hours=1))
            db.close()

            self.assertTrue(backup_sqlite_file(src, bak))
            self.assertTrue(bak.exists())
            conn = sqlite3.connect(str(bak))
            count = conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0]
            conn.close()
            self.assertEqual(count, 1)

    def test_config_migrates_build04_settings_json(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text(json.dumps({"enabled": False, "voice_id": "v1", "rate": 150, "volume": 70}), encoding="utf-8")
            loaded = load_settings(path)
            self.assertFalse(loaded["enabled"])
            self.assertEqual(loaded["voice_id"], "v1")
            self.assertEqual(loaded["rate"], 150)
            self.assertEqual(loaded["volume"], 70)
            # Build05 defaults present
            self.assertEqual(loaded["character_position"], "bottom_right")
            self.assertEqual(loaded["theme_accent"], "sky")

            vs = extract_voice_settings(loaded)
            self.assertEqual(vs["rate"], 150)
            loaded["user_name"] = "Maya"
            self.assertTrue(save_settings(path, loaded))
            self.assertEqual(load_settings(path)["user_name"], "Maya")

    def test_delete_single_period_cycle(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            db.start_period(date.today())
            cycles = db.get_period_cycles()
            self.assertEqual(len(cycles), 1)
            db.delete_period_cycle(cycles[0]["id"])
            self.assertEqual(len(db.get_period_cycles()), 0)
            self.assertEqual(db.get_period_profile()["active"], 0)
            db.close()

    def test_companion_replies_offline(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            db.add_reminder("Evening walk", datetime.now() + timedelta(hours=2))
            self.assertIn("Evening walk", generate_companion_reply("what is my next reminder?", db=db))
            self.assertIn("MIZU", generate_companion_reply("hello", user_name="Asha"))
            self.assertIn("Asha", generate_companion_reply("hello", user_name="Asha"))
            self.assertIn("water", generate_companion_reply("water reminder").lower())
            db.close()


if __name__ == "__main__":
    unittest.main()
