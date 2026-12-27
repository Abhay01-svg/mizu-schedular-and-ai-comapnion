from __future__ import annotations

import re
from datetime import datetime, timedelta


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
    if tomorrow:
        due += timedelta(days=1)
    elif due <= now:
        due += timedelta(days=1)
    return due


def try_auto_schedule(text: str, reminder_manager=None, alarm_manager=None) -> str | None:
    """Detect reminder/alarm intent in natural chat text, save & activate automatically."""
    raw = (text or "").strip()
    if not raw:
        return None
    low = raw.lower()

    is_alarm = bool(re.search(r"\b(set\s+(an\s+)?alarm|wake\s+me\s+up|alarm\s+(for|at|lagao))\b", low))
    is_reminder = bool(re.search(r"\b(remind\s+me|reminder|set\s+(a\s+)?reminder|yaad\s+dila(na|o)?|remember\s+to)\b", low))

    if not is_alarm and not is_reminder:
        return None

    now = datetime.now()
    due: datetime | None = None
    time_span = ""

    # Pattern A: "in X sec/min/hour"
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

    # Pattern B: "at HH:MM am/pm" or "at HH am/pm"
    m_abs = None
    if due is None:
        tomorrow = "tomorrow" in low or "kal" in low
        m_abs = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b", low)
        if m_abs:
            due = _parse_clock_time(m_abs.group(1), m_abs.group(2), m_abs.group(3), tomorrow)
            if due:
                time_span = due.strftime("at %I:%M %p (%d %b)")

    if due is None:
        return None

    # Extract clean title
    title = raw
    for pat in (
        r"\b(set\s+(an\s+)?alarm\s*(for)?|wake\s+me\s+up|alarm\s*(for)?)\b",
        r"\b(remind\s+me\s*(to)?|set\s+(a\s+)?reminder\s*(for|to)?|reminder\s*(for|to)?|yaad\s+dila(na|o)?|remember\s+to)\b",
        r"\bin\s+\d+\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b",
        r"\bat\s+\d{1,2}(?::\d{2})?\s*(a\.?m\.?|p\.?m\.?)?\b",
        r"\b(tomorrow|today|kal|aaj|please|pls|plz)\b",
    ):
        title = re.sub(pat, "", title, flags=re.I)
    title = re.sub(r"\s+", " ", title).strip(" .,-:")
    if not title:
        title = "Alarm" if is_alarm else "Reminder"
    title = title[0].upper() + title[1:]

    if is_alarm and alarm_manager is not None:
        hhmm = due.strftime("%H:%M")
        alarm_manager.add(title, hhmm, days=[], enabled=True, sound_enabled=True)
        return f"Done! ⏰ Maine alarm set karke active kar diya: '{title}' at {due.strftime('%I:%M %p')}."

    if reminder_manager is not None:
        reminder_manager.add(title, due, interval_minutes=0, repeat_occurrences=0, description="Added from MIZU chat")
        return f"Done! ✅ Maine reminder set karke active kar diya: '{title}' ({time_span})."

    return None
