import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon, QMenu

from core.config import get_data_dir, load_dotenv, load_settings, save_settings, extract_voice_settings
from core.auto_reminder import try_auto_schedule
from datetime import date
from core.smart_brain import (
    MemoryStore, extract_and_execute_action, build_morning_brief,
    is_quiet_hours, is_focus_mode_active, try_local_instant_reply,
)
from core.companion import generate_smart_reply
from core.gemini_client import trim_history_to_context_window, MAX_HISTORY_CHARS
from core.system_status import try_local_system_status
from database.db_manager import Database, backup_sqlite_file
from reminder.reminder_manager import ReminderManager
from alarm.alarm_manager import AlarmManager
from countdown.countdown_manager import CountdownManager
from birthday.birthday_manager import BirthdayManager
from period_care.period_manager import PeriodCareManager
from character.character_window import CharacterWindow
from voice.voice_service import VoiceService
from ui.main_window import MainWindow
from ui.quick_chat_popup import QuickChatPopup
from voice.mic_recorder import MicRecorder, transcribe_wav_with_gemini
from voice.hands_free import HandsFreeListener
from automation.windows_actions import AutomationRouter, execute_action, parse_voice_permission
from core.config import get_gemini_api_key


class _ChatSignals(QObject):
    reply_ready = Signal(str, str)
    transcript_ready = Signal(str, str)
    hf_wake = Signal()
    hf_command = Signal(str)
    hf_status = Signal(str)
    hf_level = Signal(float)


class AppController:
    def __init__(self, project_dir: Path):
        self.project_dir = project_dir
        # Load local .env if present (never overwrites real OS environment variables).
        load_dotenv(project_dir / ".env")

        self.data_dir = get_data_dir()
        self.settings_path = self.data_dir / "settings.json"
        self.settings = load_settings(self.settings_path)
        self.chat_history: list[dict[str, str]] = []
        self._chat_signals = _ChatSignals()
        self._chat_signals.reply_ready.connect(self._on_chat_reply_ready)
        self._chat_signals.transcript_ready.connect(self._on_transcript_ready)
        self._chat_signals.hf_wake.connect(self._open_quick_chat)
        self._chat_signals.hf_command.connect(self._on_hf_command)
        self._chat_signals.hf_status.connect(lambda m: (
            self.quick_chat.set_status(m),
            self._set_mizu_mood("thinking") if ("understanding" in m.lower() or "transcrib" in m.lower()) else
            (self._set_mizu_mood("listening") if "listening" in m.lower() else None)
        ))
        self._chat_signals.hf_level.connect(lambda v: self.quick_chat.set_voice_level(v))
        self.hands_free = HandsFreeListener(
            get_api_key=get_gemini_api_key,
            on_wake=lambda: self._chat_signals.hf_wake.emit(),
            on_command=lambda txt: self._chat_signals.hf_command.emit(txt),
            on_status=lambda msg: self._chat_signals.hf_status.emit(msg),
            on_level=lambda lvl: self._chat_signals.hf_level.emit(lvl),
        )
        self.mic = MicRecorder()
        self.automation = AutomationRouter()
        self._pending_action = None
        self._pending_actions = []
        self.quick_chat = QuickChatPopup()
        self.quick_chat.set_voice_state(bool(self.settings.get("speak_companion_replies", True)))
        self.quick_chat.message_sent.connect(self._handle_companion_message)
        self.quick_chat.mic_toggled.connect(self._toggle_mic_input)
        self.quick_chat.dashboard_requested.connect(lambda: self.window.show_and_raise())
        self.quick_chat.voice_output_toggled.connect(lambda on: self._update_settings({"speak_companion_replies": on}))
        self.quick_chat.permission_decided.connect(self._on_permission_decided)
        self.quick_chat.hands_free_toggled.connect(self._toggle_hands_free)
        self.hands_free.set_chat_open_check(lambda: self.quick_chat.isVisible())

        db_path = self.data_dir / "mizu.db"
        pre_build05_backup = self.data_dir / "mizu_pre_build05_backup.db"
        if db_path.exists() and not pre_build05_backup.exists():
            # Safe SQLite backup API captures committed WAL data before Build05 opens the DB.
            backup_sqlite_file(db_path, pre_build05_backup)

        self.db = Database(db_path)
        self.voice = VoiceService()
        self.character = CharacterWindow(project_dir / "assets" / "character" / "mizu_girl.png")
        self.reminders = ReminderManager(self.db, self.character)
        self.alarms = AlarmManager(self.db)
        self.countdowns = CountdownManager(self.db)
        self.birthdays = BirthdayManager(self.db)
        self.period_care = PeriodCareManager(self.db)
        self.memory = MemoryStore(self.db)

        self.character.on_complete = self.reminders.complete
        self.character.on_snooze = self.reminders.snooze
        self.character.on_dismiss = self.reminders.dismiss
        self.character.position_changed.connect(self._on_character_dragged)

        self.window = MainWindow(
            project_dir=project_dir,
            reminder_manager=self.reminders,
            period_manager=self.period_care,
            settings=self.settings,
            data_dir=self.data_dir,
            alarm_manager=self.alarms,
            countdown_manager=self.countdowns,
            birthday_manager=self.birthdays,
        )
        self.character.dashboard_requested.connect(self._open_quick_chat)
        self.character.navigate_requested.connect(self._open_page_from_character)

        # Apply saved character preferences
        self.character.apply_preferences(
            position_mode=self.settings.get("character_position", "bottom_right"),
            custom_x=self.settings.get("character_x"),
            custom_y=self.settings.get("character_y"),
            animate=self.settings.get("character_animate", True),
            always_on_top=self.settings.get("character_always_on_top", True),
        )

        # Connect core manager signals
        self.reminders.reminder_due.connect(self._on_reminder_due)
        self.alarms.alarm_due.connect(self._on_alarm_due)
        self.countdowns.countdown_finished.connect(self._on_countdown_finished)
        self.birthdays.birthday_due.connect(self._on_birthday_due)
        self.period_care.pad_due.connect(self._on_pad_due)
        self.period_care.advance_due.connect(self._on_period_advance)
        self.period_care.end_confirmation_due.connect(self._ask_period_end)

        # Connect UI signals
        self.window.settings_changed.connect(self._update_settings)
        self.window.test_voice_requested.connect(self._test_voice)
        self.window.stop_voice_requested.connect(self.voice.stop)
        self.window.backup_requested.connect(self._manual_backup)
        self.window.show_character_requested.connect(self._show_character)
        self.window.hide_character_requested.connect(self._hide_character)
        self.window.toggle_character_requested.connect(self._toggle_character)
        self.window.preview_reminder_requested.connect(self._preview_reminder)
        self.window.companion_message_sent.connect(self._handle_companion_message)
        self.window.clear_chat_requested.connect(self._clear_chat_history)
        self.window.toggle_pause_requested.connect(self._toggle_pause)

        # Connect voice worker signals
        self.voice.worker.voices_ready.connect(self.window.set_voices)
        self.voice.worker.voice_error.connect(self._voice_error)
        self.voice.worker.speaking_changed.connect(self.hands_free.set_tts_active)

        self.tray = None
        self.check_timer = QTimer()
        self.check_timer.setInterval(1000)
        self.check_timer.timeout.connect(self._check_all)

    def _check_all(self):
        self.reminders.check_due()
        self.alarms.check_due()
        self.countdowns.check_finished()
        self.birthdays.check_due()
        self.period_care.check()

    def _speak(self, text: str, force: bool = False):
        vs = extract_voice_settings(self.settings)
        if not force and not vs["enabled"]:
            return
        self.voice.speak(text, vs["voice_id"] or None, vs["rate"], vs["volume"] / 100.0)

    def _on_alarm_due(self, alarm: dict):
        label = alarm.get("label", "Alarm")
        if self.tray and self.settings.get("tray_notifications", True):
            self.tray.showMessage(
                "MIZU Alarm",
                f"⏰ {label} ({alarm.get('time_hhmm', '')})",
                QSystemTrayIcon.MessageIcon.Information,
                8000,
            )
        if alarm.get("sound_enabled", 1):
            QApplication.beep()
            self._speak(f"Alarm! {label}.")
        if self.character.isVisible() or self.settings.get("character_visible", True):
            self.character.show_message(f"⏰ Alarm: {label}")
        msg = QMessageBox(self.window)
        msg.setWindowTitle("MIZU Alarm")
        msg.setText(f"⏰ {label}")
        msg.setInformativeText("Snooze for 5 minutes or dismiss?")
        snooze_btn = msg.addButton("Snooze 5 min", QMessageBox.ButtonRole.ActionRole)
        msg.addButton("Dismiss", QMessageBox.ButtonRole.AcceptRole)
        msg.exec()
        if msg.clickedButton() == snooze_btn and alarm.get("id") is not None:
            self.alarms.snooze(alarm["id"], 5)

    def _on_countdown_finished(self, countdown: dict):
        title = countdown.get("title", "Countdown")
        if self.tray and self.settings.get("tray_notifications", True):
            self.tray.showMessage(
                "MIZU Countdown Done",
                f"⏱ {title} has finished!",
                QSystemTrayIcon.MessageIcon.Information,
                8000,
            )
        QApplication.beep()
        self._speak(f"Your countdown {title} is finished! Great job?take a gentle breath and sip some water.")
        if self.character.isVisible() or self.settings.get("character_visible", True):
            self.character.show_message(f"⏱ Done: {title}!")
        self.window.set_status(f"Countdown finished: {title}")

    def _on_birthday_due(self, birthday: dict):
        name = birthday.get("name", "Someone")
        days_left = birthday.get("days_until", 0)
        if days_left == 0:
            text = f"🎉 Today is {name}'s birthday!"
        else:
            text = f"🎂 {name}'s birthday is in {days_left} day(s)!"
        if self.tray and self.settings.get("tray_notifications", True):
            self.tray.showMessage(
                "MIZU Birthday Reminder",
                text,
                QSystemTrayIcon.MessageIcon.Information,
                9000,
            )
        self._speak(text.replace("🎉", "").replace("🎂", "").strip())
        if self.character.isVisible() or self.settings.get("character_visible", True):
            self.character.show_message(text)
        self.window.set_status(text)

    def _on_pad_due(self, slot: str):
        # Neutral notification text preserves Period Care privacy.
        if self.tray and self.settings.get("tray_notifications", True):
            self.tray.showMessage(
                "MIZU",
                "A gentle personal reminder is due.",
                QSystemTrayIcon.MessageIcon.Information,
                8000,
            )
        self._speak("A gentle reminder from MIZU.")

    def _on_period_advance(self, days_left: int):
        message = (
            "Your predicted start date is today."
            if days_left == 0
            else f"Your predicted start date is in about {days_left} day(s)."
        )
        QMessageBox.information(
            self.window,
            "MIZU personal reminder",
            message + " This is only an estimate. Open Period Care to confirm or update your dates.",
        )
        self._speak("A personal reminder from MIZU. Please check your Period Care schedule.")

    def _ask_period_end(self):
        answer = QMessageBox.question(
            self.window,
            "MIZU personal check-in",
            "Has your period ended?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.period_care.end_today()
        else:
            self.period_care.still_ongoing()

    def _on_reminder_due(self, reminder: dict):
        if is_quiet_hours() or is_focus_mode_active(self.countdowns):
            self.window.set_status(f"Deferred reminder (Quiet/Focus): {reminder.get('title', '')}")
            self.reminders.active_reminder_id = None
            return
        self.character.show_reminder(reminder)
        if self.tray and self.settings.get("tray_notifications", True):
            self.tray.showMessage(
                "MIZU Reminder",
                reminder.get("title", "You have a reminder."),
                QSystemTrayIcon.MessageIcon.Information,
                6000,
            )
        self._speak(f"Hey! It's time for {reminder['title']}.")

    def _update_settings(self, partial: dict):
        self.settings.update(partial or {})
        if not save_settings(self.settings_path, self.settings):
            self.window.set_status("Could not save settings to disk.")
        self.window.apply_theme(self.settings)
        self.character.apply_preferences(
            position_mode=self.settings.get("character_position", "bottom_right"),
            custom_x=self.settings.get("character_x"),
            custom_y=self.settings.get("character_y"),
            animate=self.settings.get("character_animate", True),
            always_on_top=self.settings.get("character_always_on_top", True),
        )

    def _on_character_dragged(self, x: int, y: int):
        self.settings["character_position"] = "custom"
        self.settings["character_x"] = int(x)
        self.settings["character_y"] = int(y)
        save_settings(self.settings_path, self.settings)
        self.window.character_page.update_custom_coords(x, y)
        self.window.set_status(f"MIZU position saved ({x}, {y}).")

    def _show_character(self):
        self.settings["character_visible"] = True
        save_settings(self.settings_path, self.settings)
        self.character.show_companion()
        if self.settings.get("hands_free_enabled", True) and self.settings.get("character_visible", True):
            ok_hf, msg_hf = self.hands_free.start()
            print(f"[HF START] ok={ok_hf} | {msg_hf}")
        self.window.set_status("MIZU is visible and listening on your desktop.")

    def _hide_character(self):
        self.settings["character_visible"] = False
        save_settings(self.settings_path, self.settings)
        self.hands_free.stop()
        self.character.hide_companion()
        self.window.set_status("MIZU is hidden (voice paused).")

    def _toggle_character(self):
        if self.character.isVisible():
            self._hide_character()
        else:
            self._show_character()

    def _preview_reminder(self):
        self.character.show_reminder({"id": None, "title": "Take a gentle sip of water! 💧"})
        self.window.set_status("Previewing MIZU reminder pop-up.")

    def _clear_chat_history(self):
        self.chat_history.clear()
        self.window.set_status("Chat history cleared.")

    def _open_page_from_character(self, page_key: str):
        self.window.show_and_raise()
        self.window.navigate_to(page_key)

    def _handle_companion_message(self, text: str):
        # Voice permission check if an action queue is currently waiting for approval
        if self._pending_actions:
            decision = parse_voice_permission(text)
            if decision is not None:
                self.quick_chat.perm_frame.setVisible(False)
                self._on_permission_decided(decision)
                return

        honorific = "Madam" if self.settings.get("honorific") == "Madam" else "Sir"
        auto_msg, pending_list = self.automation.inspect_many(text, honorific=honorific)
        if auto_msg:
            if pending_list:
                self._pending_actions = list(pending_list)
                self._pending_action = pending_list[0]
                self.hands_free.set_permission_pending(True)
                label = pending_list[0].description if len(pending_list) == 1 else f"{len(pending_list)} actions: " + " + ".join(a.description for a in pending_list)
                if not self.quick_chat.isVisible():
                    self.quick_chat.show_near(self.character)
                self.quick_chat.show_permission(label)
            self._on_chat_reply_ready(auto_msg, "automation")
            return
        system_reply = try_local_system_status(text)
        if system_reply:
            self.chat_history.append({"role": "user", "text": text})
            self.chat_history = trim_history_to_context_window(self.chat_history, MAX_HISTORY_CHARS)
            self._on_chat_reply_ready(system_reply, "local_system")
            return
        # ZERO-API FAST PATH ? returns instantaneously on UI thread (<1ms)
        local_reply = try_local_instant_reply(
            text,
            db=self.db,
            period_manager=self.period_care,
            birthday_manager=self.birthdays,
            countdown_manager=self.countdowns,
            user_name=self.settings.get("user_name", ""),
        )
        if local_reply:
            self.chat_history.append({"role": "user", "text": text})
            self.chat_history = trim_history_to_context_window(self.chat_history, MAX_HISTORY_CHARS)
            self._on_chat_reply_ready(local_reply, "local_instant")
            return
        auto_reply = extract_and_execute_action(text, reminder_manager=self.reminders, alarm_manager=self.alarms, countdown_manager=self.countdowns, birthday_manager=self.birthdays, memory_store=self.memory)
        if auto_reply:
            self._on_chat_reply_ready(auto_reply, "auto_schedule")
            return
        # Snapshot state for thread safety
        history_snapshot = list(self.chat_history)
        settings_snapshot = dict(self.settings)
        memory_snapshot = self.memory.format_for_prompt()

        def _worker():
            try:
                reply, source = generate_smart_reply(
                text,
                settings=settings_snapshot,
                history=history_snapshot,
                db=self.db,
                period_manager=self.period_care,
                birthday_manager=self.birthdays,
                countdown_manager=self.countdowns,
                user_name=settings_snapshot.get("user_name", ""),
                memory_context=memory_snapshot,
            )
            except Exception as exc:
                reply, source = f"Error: {exc}", "offline_fallback"
            self._chat_signals.reply_ready.emit(reply, source)

        self.chat_history.append({"role": "user", "text": text})
        if len(self.chat_history) > 24:
            self.chat_history = self.chat_history[-24:]
        threading.Thread(target=_worker, daemon=True).start()

    def _on_chat_reply_ready(self, reply: str, source: str):
        self.chat_history.append({"role": "model", "text": reply})
        if len(self.chat_history) > 24:
            self.chat_history = self.chat_history[-24:]
        self.window.character_page.append_reply(reply)
        self.quick_chat.append_reply(reply)
        self._set_mizu_mood(self._detect_mood(reply), 8000)
        if source == "local_instant":
            self.window.set_status("Instant local reply (0 API call).")
        elif source == "gemini_rag":
            self.window.set_status("MIZU replied with up-to-date web info.")
        elif source == "gemini":
            self.window.set_status("MIZU replied.")
        elif source == "offline_fallback":
            self.window.set_status("Offline reply used.")
        if self.character.isVisible() or self.settings.get("character_visible", True):
            short_msg = reply if len(reply) <= 140 else reply[:137] + "…"
            self.character.show_message(short_msg)
        if self.settings.get("speak_companion_replies", True) and self.settings.get("enabled", True):
            self._speak(reply)



    def _detect_mood(self, text: str) -> str:
        low = (text or "").lower()
        if any(w in low for w in ("sleep", "sleepy", "good night", "goodnight", "neend", "so jao", "so raha", "drowsy", "yawn", "tired")):
            return "sleepy"
        if any(w in low for w in ("angry", "mad", "annoyed", "pout", "gussa", "overdue", "chidh", "irritat")):
            return "angry"
        if any(w in low for w in ("confused", "didn't catch", "prefer", "which one", "samajh nahi", "kya matlab", "sorry?")):
            return "confused"
        if any(w in low for w in ("yay", "woohoo", "excited", "congrats", "party", "celebrate", "birthday", "amazing", "fantastic", "maza aa", "zabardast")):
            return "excited"
        if any(w in low for w in ("sad", "cry", "depressed", "lonely", "stress", "upset", "hurt", "sorry", "fail", "bad day", "dukhi", "udaas", "pareshan", "rona", "error", "cancel")):
            return "sad"
        if any(w in low for w in ("happy", "awesome", "great", "love", "thanks", "thank you", "good morning", "good afternoon", "good evening", "opened", "done", "khush", "mast", "badiya", "shukriya")):
            return "happy"
        return "neutral"

    def _set_mizu_mood(self, mood: str, reset_after_ms: int = 0):
        if hasattr(self.character, "set_expression"):
            self.character.set_expression(mood)
        if reset_after_ms > 0:
            QTimer.singleShot(
                reset_after_ms,
                lambda: self.character.set_expression("neutral") if hasattr(self.character, "set_expression") else None,
            )

    def _greet_on_appear(self):
        hour = datetime.now().hour
        if hour >= 23 or hour < 5:
            greet = "Still awake? Take care of yourself ? I'm here if you need anything."
            mood = "sleepy"
        elif hour < 12:
            greet = "Good morning! I'm MIZU ? just say 'Hey MIZU' anytime."
            mood = "happy"
        elif hour < 17:
            greet = "Good afternoon! I'm MIZU and ready to help."
            mood = "happy"
        else:
            greet = "Good evening! I'm MIZU ? how was your day?"
            mood = "happy"
        self._set_mizu_mood(mood, 6500)
        if self.character.isVisible():
            self.character.show_message(greet)
        if hasattr(self, "quick_chat"):
            self.quick_chat.append_reply(greet)
        if hasattr(self, 'hands_free'):
            ok_hf, msg_hf = self.hands_free.start()
            print(f"[HF GREET] ok={ok_hf} | {msg_hf}")
            self.hands_free.keep_awake(20)
        if self.settings.get("speak_companion_replies", True) and self.settings.get("enabled", True):
            self._speak(greet)

    def _open_quick_chat(self):
        if self.quick_chat.isVisible():
            self.quick_chat.raise_()
            self.quick_chat.activateWindow()
        else:
            self.quick_chat.show_near(self.character)


    def _toggle_hands_free(self, enabled: bool):
        self.settings["hands_free_enabled"] = bool(enabled)
        save_settings(self.settings_path, self.settings)
        if enabled:
            ok, msg = self.hands_free.start()
            self.quick_chat.set_hands_free_state(ok)
            self.quick_chat.set_status(msg)
        else:
            self.hands_free.stop()
            self.quick_chat.set_status("Hands-free off.")

    def _on_hf_command(self, text: str):
        if text == "__MIZU_WAKE_ONLY__":
            honorific = "Madam" if self.settings.get("honorific") == "Madam" else "Sir"
            self._open_quick_chat()
            self._on_chat_reply_ready(f"Yes {honorific}, I'm right here! How can I help?", "local_instant")
            return
        self._open_quick_chat()
        self.quick_chat.append_user(text)
        self._handle_companion_message(text)

    def _toggle_mic_input(self):
        if not self.mic.recording:
            ok, msg = self.mic.start()
            self.quick_chat.set_mic_recording(ok)
            self.quick_chat.set_status(msg)
            return
        self.quick_chat.set_mic_recording(False)
        self.quick_chat.set_status("Transcribing with gemini-transcribe-1...")
        wav = self.mic.stop()
        api_key = get_gemini_api_key()

        def _transcribe():
            text, err = transcribe_wav_with_gemini(wav, api_key)
            self._chat_signals.transcript_ready.emit(text or "", err or "")

        threading.Thread(target=_transcribe, daemon=True).start()

    def _on_transcript_ready(self, text: str, err: str):
        if err or not text:
            self.quick_chat.set_status(err or "Didn't catch that. Try again.")
            return
        self.quick_chat.set_status("")
        self.quick_chat.append_user(text)
        self._handle_companion_message(text)

    def _on_permission_decided(self, allowed: bool):
        self.hands_free.set_permission_pending(False)
        actions = list(self._pending_actions) if self._pending_actions else ([self._pending_action] if self._pending_action else [])
        self._pending_actions = []
        self._pending_action = None
        if not actions:
            return
        if not allowed:
            self._on_chat_reply_ready(f"Cancelled {len(actions)} action(s).", "automation")
            return
        import time
        results = []
        for idx, act in enumerate(actions):
            if idx > 0:
                time.sleep(0.25)
            _ok, msg = execute_action(act)
            results.append(msg)
        self._on_chat_reply_ready(" ".join(results), "automation")

    def _toggle_pause(self):
        if self.reminders.paused:
            self.reminders.resume_all()
            self.window.set_status("Reminders resumed.")
        else:
            self.reminders.pause_all()
            self.window.set_status("Reminders paused.")

    def _test_voice(self, settings: dict):
        merged = {**self.settings, **(settings or {})}
        vs = extract_voice_settings(merged)
        if vs["enabled"]:
            self.voice.speak(
                "Hello! I'm MIZU. I'll help you remember the important things.",
                vs["voice_id"] or None,
                vs["rate"],
                vs["volume"] / 100.0,
            )
            self.window.set_status("Testing offline voice output…")

    def _voice_error(self, message: str):
        self.window.set_status(message + " • Install pyttsx3 from setup_mizu.bat.")

    def _manual_backup(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = self.data_dir / f"mizu_backup_{stamp}.db"
        try:
            self.db.backup_to(target)
            self.window.settings_page.backup_status.setText(f"Backup saved: {target.name}")
            self.window.set_status(f"SQLite backup created: {target.name}")
        except Exception as exc:
            self.window.settings_page.backup_status.setText(f"Backup failed: {exc}")
            self.window.set_status("Could not create backup.")

    def start(self):
        self.reminders.reconcile_startup()
        self.check_timer.start()
        if self.settings.get('hands_free_enabled', True):
            self.hands_free.start()
        today_iso = date.today().isoformat()
        if self.settings.get('last_morning_brief') != today_iso and 5 <= datetime.now().hour < 12:
            self.settings['last_morning_brief'] = today_iso
            save_settings(self.settings_path, self.settings)
            brief = build_morning_brief(self.db, self.birthdays, self.settings.get('user_name', ''))
            self.window.character_page.append_reply(brief)
            if self.character.isVisible() or self.settings.get('character_visible', True):
                self.character.show_message(brief[:140])
        self._create_tray()
        if self.settings.get("character_visible", True) and not self.character.isVisible():
            self.character.show_companion()
        if not self.settings.get("start_minimized", False):
            self.window.show()
            self.window.raise_()
        QTimer.singleShot(1200, self._greet_on_appear)

    def _create_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon_path = self.project_dir / "assets" / "icons" / "mizu.png"
        self.tray = QSystemTrayIcon(QIcon(str(icon_path)))
        menu = QMenu()

        open_action = QAction("Open Dashboard", menu)
        open_action.triggered.connect(self.window.show_and_raise)

        toggle_char_action = QAction("Show / Hide MIZU", menu)
        toggle_char_action.triggered.connect(self._toggle_character)

        pause_action = QAction("Pause reminders", menu)
        pause_action.triggered.connect(self.reminders.pause_all)

        resume_action = QAction("Resume reminders", menu)
        resume_action.triggered.connect(self.reminders.resume_all)

        quit_action = QAction("Exit MIZU", menu)
        quit_action.triggered.connect(self.quit)

        menu.addAction(open_action)
        menu.addAction(toggle_char_action)
        menu.addSeparator()
        menu.addAction(pause_action)
        menu.addAction(resume_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.setToolTip("MIZU Desktop AI Companion")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.window.show_and_raise()

    def quit(self):
        self.check_timer.stop()
        if self.tray:
            self.tray.hide()
        self.hands_free.stop()
        self.voice.shutdown()
        self.character.close()
        self.window.close()
        self.db.close()
        QApplication.quit()
