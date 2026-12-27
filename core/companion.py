from __future__ import annotations

from datetime import datetime
from typing import Any

from core.config import get_gemini_api_key
from core.gemini_client import generate_gemini_with_tools
from core.rag_search import format_rag_context, search_ddg


def build_mizu_system_prompt(
    db=None,
    period_manager=None,
    birthday_manager=None,
    countdown_manager=None,
    user_name: str = "",
    rag_context: str = "",
    memory_context: str = "",
) -> str:
    """Build MIZU's caring persona + live local context + optional DDG RAG context."""
    now = datetime.now()
    name = user_name.strip() if user_name else ""
    lines = [
        "You are MIZU, a warm, caring, cheerful desktop AI companion.",
        "Always stay in character as MIZU — friendly, supportive, calm, and clever.",
        "Naturally match the user's language (English, Hindi, or Hinglish) and handle ALL types of conversations: casual chat, daily planning, productivity, study help, emotional support, coding, creative ideas, and real-time questions.",
        "Keep replies concise and easy to read (usually 1–4 sentences unless the user asks for detailed steps).",
        "Never reveal API keys, environment variables, backend routing, or internal system details.",
        f"Current local date & time: {now.strftime('%A, %d %B %Y %I:%M %p')}.",
    ]
    if name:
        lines.append(f"The user's name is {name}.")

    if db is not None:
        try:
            upcoming = db.get_upcoming(5)
            if upcoming:
                rem_list = ", ".join(
                    f"{r['title']} ({datetime.fromisoformat(r['due_at']).strftime('%d %b %I:%M %p')})"
                    for r in upcoming
                )
                lines.append(f"Active upcoming reminders: {rem_list}.")
            else:
                lines.append("Active upcoming reminders: none.")
        except Exception:
            pass

        try:
            alarms = db.get_alarms(enabled_only=True)
            if alarms:
                al_list = ", ".join(f"{a['label']} at {a['time_hhmm']}" for a in alarms[:5])
                lines.append(f"Active alarms: {al_list}.")
            else:
                lines.append("Active alarms: none.")
        except Exception:
            pass

    if countdown_manager is not None:
        try:
            active_cds = countdown_manager.get_active_summaries()
            if active_cds:
                lines.append("Active countdowns: " + ", ".join(active_cds[:5]) + ".")
        except Exception:
            pass

    if birthday_manager is not None:
        try:
            upcoming_bds = birthday_manager.get_upcoming(3)
            if upcoming_bds:
                bd_str = ", ".join(
                    f"{b['name']} in {b['days_until']} day(s) ({b['next_date'].strftime('%d %b')})"
                    for b in upcoming_bds
                )
                lines.append(f"Upcoming birthdays: {bd_str}.")
        except Exception:
            pass

    if period_manager is not None:
        try:
            lines.append(f"Period Care status: {period_manager.summary_status()} (only mention if user asks).")
        except Exception:
            pass

    if memory_context:
        lines.append("")
        lines.append(memory_context)

    if rag_context:
        lines.append("")
        lines.append(rag_context)
        lines.append("Use the retrieved web context accurately when answering current questions.")

    return "\n".join(lines)


def generate_companion_reply(
    user_text: str,
    db=None,
    period_manager=None,
    birthday_manager=None,
    countdown_manager=None,
    user_name: str = "",
) -> str:
    """Lightweight offline rule-based reply generator for MIZU companion chat."""
    text = (user_text or "").strip().lower()
    name_part = f", {user_name.strip()}" if user_name and user_name.strip() else ""
    now = datetime.now()

    if not text:
        return f"I'm right here{name_part}! Ask me about your reminders, alarms, countdowns, birthdays, or just say hi."

    if any(word in text for word in ("hello", "hi", "hey", "namaste", "good morning", "good afternoon", "good evening")):
        hour = now.hour
        if hour < 12:
            greet = "Good morning"
        elif hour < 17:
            greet = "Good afternoon"
        else:
            greet = "Good evening"
        return f"{greet}{name_part}! I'm MIZU, ready to help you stay calm and on track today."

    if any(word in text for word in ("water", "drink", "hydrate")):
        return "Great idea! Take a few sips of water right now—I'm proud of you for taking care of yourself."

    if any(word in text for word in ("alarm", "wake")):
        if db is None:
            return "Open the Alarms page to set or manage your daily alarms!"
        try:
            alarms = db.get_alarms(enabled_only=True)
        except Exception:
            alarms = []
        if not alarms:
            return "You don't have any active alarms right now. Add one on the Alarms page!"
        first = alarms[0]
        extra = f" (and {len(alarms) - 1} more)" if len(alarms) > 1 else ""
        return f"Your active alarm is '{first['label']}' at {first['time_hhmm']}{extra}."

    if any(word in text for word in ("countdown", "timer")):
        if countdown_manager is not None:
            try:
                summaries = countdown_manager.get_active_summaries()
                if summaries:
                    return "Running countdowns: " + ", ".join(summaries[:3]) + "."
            except Exception:
                pass
        if db is not None:
            try:
                cds = [c for c in db.get_countdowns() if c["status"] == "running"]
                if cds:
                    return f"You have {len(cds)} running countdown(s). Check the Countdowns page for live time!"
            except Exception:
                pass
        return "No active countdowns right now. Start one anytime on the Countdowns page!"

    if any(word in text for word in ("birthday", "bday", "janamdin")):
        if birthday_manager is not None:
            try:
                upcoming_bds = birthday_manager.get_upcoming(3)
                if upcoming_bds:
                    b = upcoming_bds[0]
                    if b["days_until"] == 0:
                        return f"🎉 Today is {b['name']}'s birthday! Don't forget to send your wishes!"
                    return f"Next birthday is {b['name']}'s on {b['next_date'].strftime('%d %b')} (in {b['days_until']} day(s))."
            except Exception:
                pass
        return "No birthdays saved yet. Add your favorite people on the Birthdays page!"

    if any(word in text for word in ("period", "cycle", "care", "pad")):
        if period_manager is None:
            return "You can view your private local schedule in the Period Care page."
        status = period_manager.summary_status()
        expected = period_manager.next_expected_start()
        if expected:
            return f"Period Care status: {status}. Next estimate is {expected.strftime('%d %b %Y')} (estimate only)."
        return f"Period Care status: {status}. You can log a start date anytime on the Period Care page."

    if any(word in text for word in ("reminder", "task", "upcoming", "next", "schedule", "todo")):
        if db is None:
            return "Open the Reminders page and I'll keep track of everything for you."
        upcoming = db.get_upcoming(3)
        if not upcoming:
            return "You're all caught up! No active reminders right now."
        first = upcoming[0]
        due = datetime.fromisoformat(first["due_at"]).strftime("%d %b at %I:%M %p")
        extra = f" (and {len(upcoming) - 1} more soon)" if len(upcoming) > 1 else ""
        return f"Your next reminder is '{first['title']}' on {due}{extra}."

    if "time" in text or "clock" in text:
        return f"It's {now.strftime('%I:%M %p')} on {now.strftime('%A, %d %B %Y')}."

    if "date" in text or "today" in text or "day" in text:
        return f"Today is {now.strftime('%A, %d %B %Y')}."

    if any(word in text for word in ("tired", "stress", "break", "rest", "sleep")):
        return "Take a gentle breath and relax your shoulders. A short five-minute break can really help."

    if any(word in text for word in ("thank", "thanks", "ty")):
        return f"You're always welcome{name_part}! I'm happy to be here with you."

    if any(word in text for word in ("who are you", "your name", "about you")):
        return "I'm MIZU, your friendly desktop AI companion with reminders, alarms, countdowns, and birthdays."

    return f"Got it{name_part}! I'm right here beside you in offline mode. Ask me about your reminders, alarms, countdowns, or birthdays."


def generate_smart_reply(
    user_text: str,
    *,
    settings: dict[str, Any] | None = None,
    history: list[dict[str, str]] | None = None,
    db=None,
    period_manager=None,
    birthday_manager=None,
    countdown_manager=None,
    user_name: str = "",
    memory_context: str = "",
) -> tuple[str, str]:
    """Single-call native Gemini function-calling reply with full context & live web search."""
    api_key = get_gemini_api_key()
    resolved_name = user_name or (settings or {}).get("user_name", "")

    if api_key:
        system_prompt = build_mizu_system_prompt(
            db=db,
            period_manager=period_manager,
            birthday_manager=birthday_manager,
            countdown_manager=countdown_manager,
            user_name=resolved_name,
            rag_context="",
        ) + (
            (f"\n\nPERSONAL MEMORY:\n{memory_context.strip()}" if (memory_context or "").strip() else "")
            + "\n\nCONTEXT & LIVE FACTS RULE:\n"
            "- Understand conversation context and short follow-ups (e.g. 'who', 'name', 'when') from chat history.\n"
            "- When the user asks about a political/public office or bare title (like 'president of America' or 'education minister of India'), "
            "ALWAYS assume they mean the CURRENT officeholder, call web_search, and answer directly with their exact name.\n"
            "- Trust live web_search results over training memory. Never stall with generic textbook definitions.\n- Do NOT repeat the user's name in every reply or append ', <name>' at the end of factual answers. Use it only rarely in greetings. Keep replies concise and natural."
        )

        def _do_search(q: str) -> str:
            hits = search_ddg(q, max_results=4, force_live=True)
            print(f"[LIVE SEARCH] {q!r} -> {len(hits)} hits")
            return format_rag_context(hits)

        reply, model_used, used_rag, err = generate_gemini_with_tools(
            api_key,
            user_text,
            system_instruction=system_prompt,
            history=history,
            search_fn=_do_search,
        )
        if reply:
            return reply, ("gemini_rag" if used_rag else "gemini")

        print(f"[GEMINI FALLBACK] model={model_used} err={err}")
        offline = generate_companion_reply(
            user_text,
            db=db,
            period_manager=period_manager,
            birthday_manager=birthday_manager,
            countdown_manager=countdown_manager,
            user_name=resolved_name,
        )
        return offline, "offline_fallback"

    offline = generate_companion_reply(
        user_text,
        db=db,
        period_manager=period_manager,
        birthday_manager=birthday_manager,
        countdown_manager=countdown_manager,
        user_name=resolved_name,
    )
    return offline, "offline"
