import os
import unittest
from datetime import datetime, timedelta, date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from alarm.alarm_manager import AlarmManager, format_alarm_days
from automation.windows_actions import AutomationRouter, execute_action, parse_voice_permission
from birthday.birthday_manager import BirthdayManager, days_until_birthday, turning_age, next_birthday_date
from countdown.countdown_manager import CountdownManager, format_seconds
from core.config import load_dotenv, get_gemini_api_key, get_gemini_model, load_settings, save_settings
from core.companion import generate_companion_reply, generate_smart_reply
from core.gemini_client import _score_model
from core.rag_search import needs_live_search, _DDGParser, format_rag_context
from core.system_status import try_local_system_status
from database.db_manager import Database
from voice.hands_free import HandsFreeListener


class NewFeaturesTests(unittest.TestCase):
    def test_local_system_status_router(self):
        with patch("core.system_status.get_memory_status", return_value={
            "available": True, "total_mib": 16000.0, "available_mib": 8000.0, "used_percent": 50
        }):
            reply = try_local_system_status("what is my ram usage?")
            self.assertIn("50% used", reply)
            self.assertIn("8000.0 MB", reply)

        with patch("core.system_status.get_battery_status", return_value={
            "available": True, "ac_online": False, "percent": 18, "remaining_seconds": 3600
        }):
            reply = try_local_system_status("battery kitni hai?")
            self.assertIn("18%", reply)
            self.assertIn("discharging", reply)

        with patch("core.system_status.get_top_memory_processes", return_value=[
            {"name": "chrome.exe", "memory_mib": 1200.0},
            {"name": "Code.exe", "memory_mib": 800.0},
        ]):
            reply = try_local_system_status("top ram")
            self.assertIn("chrome.exe", reply)
            self.assertIn("1200.0 MB", reply)

        self.assertIsNone(try_local_system_status("tell me a current world fact"))

    def test_hands_free_explicit_active_states(self):
        statuses = []
        listener = HandsFreeListener(
            get_api_key=lambda: "test-key",
            on_wake=lambda: None,
            on_command=lambda _text: None,
            on_status=statuses.append,
        )
        self.assertEqual(listener.get_state(), "inactive")

        listener.enabled = True
        self.assertEqual(listener.get_state(), "wake_only")
        listener.keep_awake(30)
        self.assertEqual(listener.get_state(), "active")
        listener.set_permission_pending(True)
        self.assertEqual(listener.get_state(), "permission")
        listener.set_permission_pending(False)
        self.assertEqual(listener.get_state(), "active")
        listener.stop()
        self.assertEqual(listener.get_state(), "inactive")

    def test_voice_youtube_command_and_permission_aliases(self):
        router = AutomationRouter()
        reply, actions = router.inspect_many("play a music despacito on youtube")
        self.assertIn("Permission check", reply)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0].kind, "play_music")
        self.assertEqual(actions[0].target, "despacito")

        with patch("automation.windows_actions.webbrowser.open") as browser_open:
            ok, message = execute_action(actions[0])
            self.assertTrue(ok)
            self.assertIn("despacito", message)
            browser_open.assert_called_once_with(
                "https://www.youtube.com/results?search_query=despacito"
            )

        for phrase in ("allow", "a lot", "alow", "alright", "all right"):
            self.assertTrue(parse_voice_permission(phrase), phrase)

    def test_alarm_lifecycle_and_trigger(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            mgr = AlarmManager(db)
            aid = mgr.add("Wake up", "07:30", days=[0, 1, 2, 3, 4], enabled=True)
            row = db.get_alarm(aid)
            self.assertEqual(format_alarm_days(row["days_json"]), "Weekdays")

            monday = datetime(2026, 12, 21, 7, 30, 5)
            self.assertEqual(len(mgr.check_due(monday)), 1)
            self.assertEqual(len(mgr.check_due(monday + timedelta(seconds=20))), 0)
            saturday = datetime(2026, 12, 26, 7, 30, 0)
            self.assertEqual(len(mgr.check_due(saturday)), 0)

            once_id = mgr.add("One-time test", "08:00", days=[], enabled=True)
            self.assertEqual(len(mgr.check_due(datetime(2026, 12, 21, 8, 0, 0))), 1)
            self.assertEqual(db.get_alarm(once_id)["enabled"], 0)
            db.close()

    def test_countdown_duration_and_event(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            mgr = CountdownManager(db)
            cid = mgr.add_duration("Tea", 120, start_now=False)
            row = db.get_countdown(cid)
            self.assertEqual(row["status"], "idle")
            self.assertEqual(format_seconds(mgr.get_remaining_seconds(row)), "00:02:00")

            mgr.start(cid)
            self.assertEqual(db.get_countdown(cid)["status"], "running")

            mgr.pause(cid)
            self.assertEqual(db.get_countdown(cid)["status"], "paused")

            mgr.reset(cid)
            row = db.get_countdown(cid)
            self.assertEqual(row["status"], "idle")
            self.assertEqual(row["remaining_seconds"], 120)

            ev_id = mgr.add_event("Done event", datetime.now() + timedelta(seconds=1))
            finished = mgr.check_finished(datetime.now() + timedelta(seconds=5))
            self.assertTrue(any(item["id"] == ev_id for item in finished))
            self.assertEqual(db.get_countdown(ev_id)["status"], "completed")
            db.close()

    def test_birthday_leap_year_and_notifications(self):
        bday = date(2000, 2, 29)
        self.assertEqual(next_birthday_date(bday, date(2026, 2, 1)), date(2026, 2, 28))
        self.assertEqual(days_until_birthday(bday, date(2026, 2, 27)), 1)
        self.assertEqual(turning_age(date(2000, 5, 10), date(2026, 5, 1)), 26)

        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            mgr = BirthdayManager(db)
            mgr.add("Riya", date(2000, 12, 24), show_year=True, note="Book", remind_days_before=1)
            due = mgr.check_due(today=date(2026, 12, 23))
            self.assertEqual(len(due), 1)
            self.assertEqual(due[0]["name"], "Riya")
            self.assertEqual(len(mgr.check_due(today=date(2026, 12, 23))), 0)
            db.close()

    def test_backend_only_gemini_key_not_in_settings(self):
        with TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text("# comment\nGEMINI_API_KEY=backend-env-key\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                load_dotenv(env_file)
                self.assertEqual(get_gemini_api_key(), "backend-env-key")

            # settings.json must never store or supply gemini_api_key
            settings_path = Path(folder) / "settings.json"
            save_settings(settings_path, {"user_name": "Abhay", "gemini_api_key": "should-not-persist"})
            loaded = load_settings(settings_path)
            self.assertNotIn("gemini_api_key", loaded)
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(get_gemini_api_key(loaded), "")

    def test_model_auto_routing_ranking(self):
        models = [
            "text-embedding-004",
            "gemini-1.5-flash",
            "gemini-2.5-flash-preview",
            "gemini-2.5-flash",
            "gemini-2.0-flash",
            "gemini-2.5-pro",
        ]
        ranked = sorted((m for m in models if _score_model(m)[0] > 0), key=_score_model, reverse=True)
        self.assertNotIn("text-embedding-004", ranked)
        self.assertEqual(ranked[0], "gemini-2.5-flash")

    def test_ddg_rag_detection_and_parser(self):
        self.assertTrue(needs_live_search("What is the latest news today?"))
        self.assertTrue(needs_live_search("aaj ka mausam kaisa hai"))
        self.assertFalse(needs_live_search("what is my next reminder?"))
        self.assertFalse(needs_live_search("any upcoming birthday?"))

        sample_html = '''
        <div class="result">
          <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fnews">Sample Headline</a>
          <a class="result__snippet">Fresh update for today.</a>
        </div>
        '''
        parser = _DDGParser()
        parser.feed(sample_html)
        self.assertEqual(len(parser.results), 1)
        self.assertEqual(parser.results[0]["title"], "Sample Headline")
        self.assertEqual(parser.results[0]["url"], "https://example.com/news")
        self.assertIn("DuckDuckGo", format_rag_context(parser.results))

    def test_smart_reply_gemini_rag_and_offline_fallback(self):
        with TemporaryDirectory() as folder:
            db = Database(Path(folder) / "mizu.db")
            alarms = AlarmManager(db)
            cds = CountdownManager(db)
            bds = BirthdayManager(db)
            alarms.add("Morning Yoga", "06:30", days=[0, 1, 2, 3, 4, 5, 6])
            bds.add("Kabir", date.today())

            self.assertIn("Morning Yoga", generate_companion_reply("my alarm?", db=db))
            self.assertIn("Kabir", generate_companion_reply("any birthday today?", birthday_manager=bds))

            with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-valid-key"}, clear=True):
                with patch("core.companion.search_ddg", return_value=[{"title": "Weather", "snippet": "Sunny 28C", "url": "https://example.com"}]):
                    with patch("core.companion.generate_gemini_with_tools", return_value=("Aaj mausam sunny hai, 28C! 💧", "gemini-2.5-flash", True, None)):
                        reply, source = generate_smart_reply(
                            "aaj ka weather kya hai?",
                            db=db,
                            birthday_manager=bds,
                            countdown_manager=cds,
                        )
                        self.assertEqual(source, "gemini_rag")
                        self.assertIn("28C", reply)

                with patch("core.companion.generate_gemini_with_tools", return_value=(None, None, False, "timeout")):
                    reply, source = generate_smart_reply("my alarm?", db=db)
                    self.assertEqual(source, "offline_fallback")
                    self.assertIn("Morning Yoga", reply)
            db.close()


if __name__ == "__main__":
    unittest.main()
