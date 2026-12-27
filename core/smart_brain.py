from __future__ import annotations

import re
from datetime import datetime, date, timedelta


MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


class MemoryStore:
    """Tiny SQLite-backed long-term personal memory (~0 MB extra RAM)."""

    def __init__(self, database):
        self.db = database
        self.conn = database.conn
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS user_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fact TEXT NOT NULL UNIQUE,
                updated_at TEXT NOT NULL
            )
        """)
        self.conn.commit()

    def remember(self, fact: str) -> bool:
        clean = re.sub(r"\s+", " ", (fact or "").strip()).strip(" .,")
        if len(clean) < 3:
            return False
        now = datetime.now().isoformat(timespec="seconds")
        self.conn.execute(
            "INSERT OR REPLACE INTO user_memory(fact, updated_at) VALUES(?, ?)",
            (clean[:240], now),
        )
        self.conn.commit()
        return True

    def recall_all(self, limit: int = 20) -> list[str]:
        rows = self.conn.execute(
            "SELECT fact FROM user_memory ORDER BY updated_at DESC, id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [r["fact"] for r in rows]

    def forget(self, keyword: str) -> int:
        kw = (keyword or "").strip()
        if not kw:
            return 0
        if kw.lower() in ("all", "everything", "sab", "sab kuch"):
            cur = self.conn.execute("DELETE FROM user_memory")
        else:
            cur = self.conn.execute(
                "DELETE FROM user_memory WHERE lower(fact) LIKE ?",
                (f"%{kw.lower()}%",),
            )
        self.conn.commit()
        return cur.rowcount

    def format_for_prompt(self, limit: int = 12) -> str:
        facts = self.recall_all(limit)
        if not facts:
            return ""
        lines = ["Long-term facts the user asked you to remember:"]
        for f in facts:
            lines.append(f"- {f}")
        return "\n".join(lines)


def is_quiet_hours(now: datetime | None = None, start_hour: int = 23, end_hour: int = 7) -> bool:
    """True between 11 PM and 7 AM (mutes non-alarm reminder popups)."""
    now = now or datetime.now()
    h = now.hour
    if start_hour > end_hour:
        return h >= start_hour or h < end_hour
    return start_hour <= h < end_hour


def is_focus_mode_active(countdown_manager) -> bool:
    """True when a duration countdown timer is actively running."""
    if countdown_manager is None:
        return False
    try:
        for row in countdown_manager.db.get_countdowns():
            if row["status"] == "running" and row["mode"] == "duration":
                return True
    except Exception:
        pass
    return False


def build_morning_brief(db, birthday_manager=None, user_name: str = "") -> str:
    """Build a short warm daily brief (reminders, active alarms, upcoming birthdays)."""
    name_part = f", {user_name.strip()}" if user_name and user_name.strip() else ""
    parts = [f"Good morning{name_part}! Here's your quick daily brief:"]
    today_iso = date.today().isoformat()

    try:
        rems = db.get_enabled()
        due_today = [r["title"] for r in rems if r["due_at"][:10] <= today_iso]
        if due_today:
            parts.append(f"• {len(due_today)} reminder(s) today: {', '.join(due_today[:3])}.")
        else:
            parts.append("• No reminders due today.")
    except Exception:
        pass

    try:
        alarms = db.get_alarms(enabled_only=True)
        if alarms:
            al_str = ", ".join(f"{a['label']} ({a['time_hhmm']})" for a in alarms[:3])
            parts.append(f"• Active alarms: {al_str}.")
    except Exception:
        pass

    if birthday_manager is not None:
        try:
            soon_bds = [b for b in birthday_manager.get_upcoming(3) if b["days_until"] <= 7]
            if soon_bds:
                bd_str = ", ".join(
                    f"{b['name']} ({'Today!' if b['days_until'] == 0 else str(b['days_until']) + 'd'})"
                    for b in soon_bds
                )
                parts.append(f"• Upcoming birthdays: {bd_str}.")
        except Exception:
            pass

    return "\n".join(parts)


def _parse_clock_time(hour_str: str, min_str: str | None, ampm: str | None, tomorrow: bool) -> datetime | None:
    try:
        hour = int(hour_str)
        minute = int(min_str) if min_str else 0
    except ValueError:
        return None
    if ampm:
        ap = ampm.lower().replace(".", "")
        if ap == "pm" and hour < 12:
            hour += 12
        elif ap == "am" and hour == 12:
            hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    now = datetime.now()
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if tomorrow or due <= now:
        due += timedelta(days=1)
    return due


def extract_and_execute_action(
    text: str,
    *,
    reminder_manager=None,
    alarm_manager=None,
    countdown_manager=None,
    birthday_manager=None,
    memory_store: MemoryStore | None = None,
) -> str | None:
    """Smart Natural-Language Action Engine for chat commands."""
    raw = (text or "").strip()
    if not raw:
        return None
    low = raw.lower()

    # 1) Memory recall / forget / remember
    if memory_store is not None:
        if any(p in low for p in ("what do you remember", "kya yaad hai", "show memory", "my memories")):
            facts = memory_store.recall_all(12)
            if not facts:
                return "Abhi mere paas koi saved memory nahi hai. Kaho 'yaad rakhna ...' aur main save kar lungi! 💧"
            return "Mujhe ye sab yaad hai:\n" + "\n".join(f"• {f}" for f in facts)

        m_forget = re.match(r"^(?:forget|bhool\s+jao|delete\s+memory)\s+(.+)$", raw, flags=re.I)
        if m_forget:
            kw = m_forget.group(1).strip()
            count = memory_store.forget(kw)
            if count:
                return f"Okay, maine '{kw}' se judi {count} memory hata di."
            return f"Mujhe '{kw}' se judi koi memory nahi mili."

        m_rem_fact = re.match(
            r"^(?:remember\s+that|remember|yaad\s+rakhna(?:\s+ki)?|please\s+remember)\s+(.+)$",
            raw,
            flags=re.I,
        )
        if m_rem_fact and not re.search(r"\b(in\s+\d+\s*(min|hour|hr|sec)|at\s+\d{1,2})\b", low):
            fact = m_rem_fact.group(1).strip()
            if memory_store.remember(fact):
                return f"Got it! 🧠 Maine yaad rakh liya: \"{fact}\""

    # 2) Countdown / Timer ("25 min study timer lagao", "start 10 minute countdown")
    if countdown_manager is not None and re.search(r"\b(timer|countdown)\b", low):
        m_dur = re.search(r"(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b", low)
        if m_dur:
            val = int(m_dur.group(1))
            unit = m_dur.group(2)
            if unit.startswith("h"):
                secs = val * 3600
                label_time = f"{val} hr"
            elif unit.startswith("s"):
                secs = val
                label_time = f"{val} sec"
            else:
                secs = val * 60
                label_time = f"{val} min"

            title = raw
            for pat in (
                r"\b\d+\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b",
                r"\b(start|set|create|lagao|laga\s+do|ka|ki|for|a|timer|countdown|please|pls)\b",
            ):
                title = re.sub(pat, "", title, flags=re.I)
            title = re.sub(r"\s+", " ", title).strip(" .,-:") or f"{label_time} Timer"
            title = title[0].upper() + title[1:]
            countdown_manager.add_duration(title, secs, start_now=True)
            return f"Done! ⏱ Focus timer start ho gaya: '{title}' ({label_time}). Timer khatam hone tak non-urgent popups mute rahenge."

    # 3) Birthday ("Riya ka birthday 15 March save karo", "save birthday Riya 15 March")
    if birthday_manager is not None and re.search(r"\b(birthday|bday|janamdin)\b", low):
        if any(w in low for w in ("save", "add", "set", "record", "karo", "hai")):
            m_date = re.search(
                r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)(?:\s+(\d{4}))?\b",
                low,
            )
            if m_date:
                day = int(m_date.group(1))
                month = MONTH_MAP[m_date.group(2)]
                year = int(m_date.group(3)) if m_date.group(3) else 2000
                show_year = bool(m_date.group(3))
                try:
                    bdate = date(year, month, day)
                except ValueError:
                    bdate = None
                if bdate:
                    name = raw
                    for pat in (
                        m_date.group(0),
                        r"\b(save|add|set|record|birthday|bday|janamdin|ka|ki|ke|ko|on|for|hai|karo|please|pls)\b",
                    ):
                        name = re.sub(pat, "", name, flags=re.I)
                    name = re.sub(r"\s+", " ", name).strip(" .,-:'")
                    if name:
                        name = name.title()
                        birthday_manager.add(name, bdate, show_year=show_year, remind_days_before=1)
                        return f"Done! 🎂 {name} ka birthday ({bdate.strftime('%d %b')}) save ho gaya — main 1 din pehle yaad dila dungi!"

    # 4) Alarm / Reminder
    is_alarm = bool(re.search(r"\b(set\s+(an\s+)?alarm|wake\s+me\s+up|alarm\s+(for|at|lagao))\b", low))
    is_reminder = bool(re.search(r"\b(remind\s+me|reminder|set\s+(a\s+)?reminder|yaad\s+dila(na|o)?|remember\s+to)\b", low))
    if not is_alarm and not is_reminder:
        return None

    now = datetime.now()
    due: datetime | None = None
    time_span = ""

    m_rel = re.search(
        r"\bin\s+(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b",
        low,
    )
    if m_rel:
        val = int(m_rel.group(1))
        unit = m_rel.group(2)
        if unit.startswith("s"):
            due = now + timedelta(seconds=val)
            time_span = f"in {val} sec"
        elif unit.startswith("h"):
            due = now + timedelta(hours=val)
            time_span = f"in {val} hour(s)"
        else:
            due = now + timedelta(minutes=val)
            time_span = f"in {val} min"
    else:
        tomorrow = "tomorrow" in low or "kal" in low
        m_abs = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b", low)
        if m_abs:
            due = _parse_clock_time(m_abs.group(1), m_abs.group(2), m_abs.group(3), tomorrow)
            if due:
                time_span = due.strftime("at %I:%M %p (%d %b)")

    if due is None:
        return None

    title = raw
    for pat in (
        r"\b(set\s+(an\s+)?alarm\s*(for)?|wake\s+me\s+up|alarm\s*(for|lagao)?)\b",
        r"\b(remind\s+me\s*(to)?|set\s+(a\s+)?reminder\s*(for|to)?|reminder\s*(for|to)?|yaad\s+dila(na|o)?|remember\s+to)\b",
        r"\bin\s+\d+\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b",
        r"\bat\s+\d{1,2}(?::\d{2})?\s*(a\.?m\.?|p\.?m\.?)?\b",
        r"\b(tomorrow|today|kal|aaj|please|pls|plz)\b",
    ):
        title = re.sub(pat, "", title, flags=re.I)
    title = re.sub(r"\s+", " ", title).strip(" .,-:") or ("Alarm" if is_alarm else "Reminder")
    title = title[0].upper() + title[1:]

    if is_alarm and alarm_manager is not None:
        alarm_manager.add(title, due.strftime("%H:%M"), days=[], enabled=True, sound_enabled=True)
        return f"Done! ⏰ Maine alarm active kar diya: '{title}' at {due.strftime('%I:%M %p')}."

    if reminder_manager is not None:
        reminder_manager.add(title, due, interval_minutes=0, repeat_occurrences=0, description="Added via MIZU chat")
        return f"Done! ✅ Maine reminder active kar diya: '{title}' ({time_span})."

    return None


def try_local_instant_reply(
    user_text: str,
    *,
    db=None,
    period_manager=None,
    birthday_manager=None,
    countdown_manager=None,
    user_name: str = "",
) -> str | None:
    """Answer all 6 quick buttons & common local queries with polished English + REAL DB data (0 API calls)."""
    from datetime import datetime, timedelta
    import re

    BULLET = "\u2022"

    def _fmt_due(raw_iso: str, now_dt: datetime) -> str:
        if not raw_iso:
            return ""
        try:
            dt = datetime.fromisoformat(raw_iso.replace("Z", ""))
        except Exception:
            return raw_iso
        t_str = dt.strftime("%I:%M %p").lstrip("0")
        if dt.date() == now_dt.date():
            day_str = "Today"
        elif dt.date() == (now_dt + timedelta(days=1)).date():
            day_str = "Tomorrow"
        else:
            day_str = dt.strftime("%d %b")
        suffix = " (overdue)" if dt < now_dt else ""
        return f"{day_str}, {t_str}{suffix}"

    def _fmt_hhmm(hhmm: str) -> str:
        try:
            return datetime.strptime(hhmm[:5], "%H:%M").strftime("%I:%M %p").lstrip("0")
        except Exception:
            return hhmm

    def _clean_title(s: str) -> str:
        s = (s or "").strip()
        if not s:
            return "Reminder"
        return s[0].upper() + s[1:]

    raw = (user_text or "").strip()
    if not raw:
        return None
    low = re.sub(r"[!?.,]+$", "", raw.lower()).strip()
    name = (user_name or "").strip()
    who = f" {name}" if name else ""
    now = datetime.now()

    # 1. Hi! / Greetings
    if low in (
        "hi", "hii", "hiii", "hi mizu", "hey mizu", "hello mizu",
        "hello", "hey", "heyy", "namaste", "yo",
        "good morning", "good afternoon", "good evening", "good night",
    ):
        if "morning" in low:
            return f"Good morning{who}! Have a great day ahead."
        if "afternoon" in low:
            return f"Good afternoon{who}! How's your day going?"
        if "evening" in low:
            return f"Good evening{who}! How was your day?"
        if "night" in low:
            return f"Good night{who}! Sweet dreams."
        return f"Hey{who}! How can I help you today?"

    # Thanks / bye
    if low in ("thanks", "thank you", "thx", "ty", "shukriya", "dhanyawad"):
        return f"You're welcome{who}!"
    if low in ("bye", "byee", "see you", "tata", "good bye", "goodbye"):
        return f"Bye{who}! Right-click me anytime you need a hand."

    # Identity
    if any(p in low for p in ("who are you", "tum kaun ho", "your name", "tumhara naam", "apna naam")):
        return "I'm MIZU ? your local-first desktop AI companion and reminder assistant."

    # Capabilities / Help
    if any(p in low for p in (
        "what can you do", "what can it do", "what do you do",
        "your features", "features", "help", "commands",
        "kya kar sakte ho", "kya kar sakti ho", "kya kya kar", "tum kya karte ho",
    )):
        return (
            "Here's what I can do:\n"
            f"{BULLET} Reminders, Alarms & Birthdays \u2014 type in chat or add from the sidebar\n"
            f"{BULLET} Round Reverse Clock \u2014 visual event and timer countdowns\n"
            f"{BULLET} Period Care \u2014 cycle tracking, calendar highlights, and advance alerts\n"
            f"{BULLET} Instant Local Answers \u2014 time, date, greetings, and saved lists (0 API calls)\n"
            f"{BULLET} Smart AI Chat + Live Web Search \u2014 powered by Gemini for everything else\n"
            f"{BULLET} Personal Memory \u2014 remembers your saved facts locally in SQLite\n"
            f"{BULLET} Right-Click Menu \u2014 quick access right from the floating MIZU character\n"
            f"{BULLET} Smooth Girl Voices \u2014 neural TTS with automatic offline fallback"
        )

    # 2. Time
    if low == "time" or any(p in low for p in (
        "what time", "time now", "current time", "kitne baje", "kya time", "time kya",
    )):
        return f"It's {now.strftime('%I:%M %p').lstrip('0')} right now ({now.strftime('%A, %d %b')})."

    # Current date / day
    if low in ("date", "today") or any(p in low for p in (
        "what date", "today's date", "todays date", "aaj ki date", "aaj kya date",
        "date today", "what day is it", "aaj kaun sa din", "aaj konsa din",
    )):
        return f"Today is {now.strftime('%A, %d %B %Y')}."

    # 3. Reminders
    if low in ("reminder", "reminders") or any(p in low for p in (
        "my reminder", "my reminders", "next reminder", "upcoming reminder",
        "list reminder", "show reminder", "mere reminder", "kya reminder",
    )):
        if db is None:
            return None
        rows = db.get_upcoming(5)
        if not rows:
            return "You're all clear \u2014 no upcoming reminders. Try: \"remind me to drink water in 30 min\"."
        lines = []
        for r in rows:
            d = dict(r)
            title = _clean_title(d.get("title") or "Reminder")
            due_fmt = _fmt_due(d.get("due_at") or "", now)
            lines.append(f"{BULLET} {title} \u2014 {due_fmt}" if due_fmt else f"{BULLET} {title}")
        label = "Upcoming reminder" if len(lines) == 1 else f"Upcoming reminders ({len(lines)})"
        return f"{label}:\n" + "\n".join(lines)

    # 4. Alarms
    if low in ("alarm", "alarms") or any(p in low for p in (
        "my alarm", "my alarms", "active alarm", "active alarms",
        "list alarm", "show alarm", "mere alarm", "kitne alarm",
    )):
        if db is None:
            return None
        rows = db.get_alarms(enabled_only=True)
        if not rows:
            return "No active alarms set. Try: \"set alarm for 7:00 am\"."
        lines = []
        for a in rows[:5]:
            d = dict(a)
            title = _clean_title(d.get("label") or "Alarm")
            t_fmt = _fmt_hhmm(d.get("time_hhmm") or "")
            lines.append(f"{BULLET} {title} \u2014 {t_fmt}")
        label = "Active alarm" if len(lines) == 1 else f"Active alarms ({len(lines)})"
        return f"{label}:\n" + "\n".join(lines)

    # 5. Timers / Countdowns
    if low in ("timer", "timers", "countdown", "countdowns") or any(p in low for p in (
        "my timer", "my timers", "my countdown", "my countdowns",
        "active timer", "active countdown", "running timer", "running countdown",
        "show timer", "show countdown", "any timer", "any countdown",
    )):
        if countdown_manager is None:
            return None
        summaries = countdown_manager.get_active_summaries()
        if not summaries:
            return "No timers or countdowns running right now. Try: \"start a 10 min timer\"."
        label = "Active countdown" if len(summaries) == 1 else f"Active countdowns ({len(summaries)})"
        return f"{label}:\n" + "\n".join(f"{BULLET} {s}" for s in summaries[:5])

    # 6. Birthdays
    if low in ("birthday", "birthdays") or any(p in low for p in (
        "upcoming birthday", "my birthday", "list birthday",
        "show birthday", "next birthday", "any birthday", "kiska birthday",
    )):
        if birthday_manager is None:
            return None
        bds = birthday_manager.get_upcoming(5)
        if not bds:
            return "No birthdays saved yet. Add one from the Birthdays tab so I never let you miss it!"
        lines = []
        for b in bds:
            when = "Today!" if b["days_until"] == 0 else f"in {b['days_until']}d"
            age_txt = f", turning {b['turning_age']}" if b.get("turning_age") is not None else ""
            lines.append(f"{BULLET} {b['name']} \u2014 {b['next_date'].strftime('%d %b')} ({when}{age_txt})")
        label = "Upcoming birthday" if len(lines) == 1 else f"Upcoming birthdays ({len(lines)})"
        return f"{label}:\n" + "\n".join(lines)

    # Period Care status
    if any(p in low for p in ("period care status", "period status", "cycle status", "my period")):
        if period_manager is None:
            return None
        status = period_manager.summary_status()
        expected = period_manager.next_expected_start()
        if expected:
            return f"Period Care status: {status}. Next estimate: {expected.strftime('%d %b %Y')} (estimate only)."
        return f"Period Care status: {status}."

    return None
