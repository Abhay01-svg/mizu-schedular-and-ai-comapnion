from __future__ import annotations

import ctypes
import os
import re
import subprocess
import urllib.parse
import webbrowser
from dataclasses import dataclass


@dataclass
class PendingAutomation:
    kind: str           # "open_app" | "open_url" | "play_music" | "media"
    target: str         # allowlisted key or safe https URL / music query
    description: str    # human-readable label shown on permission card


# Allowlisted safe Windows apps (zero arbitrary shell execution)
_APPS: dict[str, tuple[str, str]] = {
    "chrome": ("Google Chrome", "chrome"),
    "notepad": ("Notepad", "notepad.exe"),
    "calculator": ("Calculator", "calc.exe"),
    "calc": ("Calculator", "calc.exe"),
    "explorer": ("File Explorer", "explorer.exe"),
    "files": ("File Explorer", "explorer.exe"),
    "settings": ("Windows Settings", "ms-settings:"),
    "vscode": ("VS Code", "code"),
    "vs code": ("VS Code", "code"),
    "paint": ("Paint", "mspaint.exe"),
    "taskmgr": ("Task Manager", "taskmgr.exe"),
    "task manager": ("Task Manager", "taskmgr.exe"),
}

_URLS: dict[str, tuple[str, str]] = {
    "youtube": ("YouTube", "https://www.youtube.com"),
    "google": ("Google", "https://www.google.com"),
    "gmail": ("Gmail", "https://mail.google.com"),
    "spotify": ("Spotify Web", "https://open.spotify.com"),
}

# Win32 virtual-key codes for media controls
_VK_MEDIA = {
    "volume_up": ("Volume Up", 0xAF),
    "volume_down": ("Volume Down", 0xAE),
    "mute": ("Mute / Unmute", 0xAD),
    "play_pause": ("Play / Pause Media", 0xB3),
    "next_track": ("Next Track", 0xB0),
    "prev_track": ("Previous Track", 0xB1),
}


def _send_vk(vk_code: int, repeat: int = 1) -> None:
    KEYEVENTF_KEYUP = 0x0002
    for _ in range(max(1, repeat)):
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def execute_action(action: PendingAutomation) -> tuple[bool, str]:
    """Execute ONLY after explicit user permission confirmation."""
    try:
        if action.kind == "open_url":
            url = action.target
            if not url.startswith("https://"):
                return False, "Blocked unsafe URL."
            webbrowser.open(url)
            return True, f"Opened {action.description}."

        if action.kind == "play_music":
            q = urllib.parse.quote_plus(action.target)
            webbrowser.open(f"https://www.youtube.com/results?search_query={q}")
            return True, f"Opened YouTube music search for '{action.target}'."

        if action.kind == "open_app":
            entry = _APPS.get(action.target)
            if not entry:
                return False, f"App '{action.target}' is not in the safe allowlist."
            label, cmd = entry
            if cmd.startswith("ms-"):
                os.startfile(cmd)
            elif cmd == "chrome":
                try:
                    os.startfile("chrome")
                except OSError:
                    subprocess.Popen(["cmd", "/c", "start", "", "chrome"], shell=False)
            elif cmd == "code":
                subprocess.Popen(["cmd", "/c", "code"], shell=False)
            else:
                subprocess.Popen([cmd], shell=False)
            return True, f"Opened {label}."

        if action.kind == "media":
            entry = _VK_MEDIA.get(action.target)
            if not entry:
                return False, "Unknown media control."
            label, vk = entry
            repeat = 4 if action.target in ("volume_up", "volume_down") else 1
            _send_vk(vk, repeat=repeat)
            return True, f"Done: {label}."

        return False, "Unsupported action."
    except Exception as exc:
        return False, f"Could not run action: {exc}"


def _clean_youtube_query(query: str) -> str:
    """Remove natural-language wrappers while preserving the actual song/title."""
    cleaned = re.sub(
        r"^(?:a\s+)?(?:music|song|track)\s+",
        "",
        (query or "").strip(),
        flags=re.I,
    )
    cleaned = re.sub(r"^(?:some\s+)?music\s+", "", cleaned, flags=re.I)
    return cleaned.strip(" ,.!?")


class AutomationRouter:
    """Detects safe Windows automation intents and handles music cross-questioning."""

    def __init__(self):
        self.awaiting_music_choice = False

    def inspect_many(self, text: str, honorific: str = "Sir") -> tuple[str | None, list[PendingAutomation]]:
        """Handle single OR multiple chained automation commands in one utterance."""
        if self.awaiting_music_choice:
            msg, single = self.inspect(text, honorific=honorific)
            return msg, ([single] if single else [])

        clauses = split_compound_commands(text)
        if len(clauses) <= 1:
            msg, single = self.inspect(text, honorific=honorific)
            return msg, ([single] if single else [])

        actions: list[PendingAutomation] = []
        seen: set[tuple[str, str]] = set()
        for clause in clauses:
            c_low = clause.lower()
            probe = clause
            if not any(w in c_low for w in ("open", "launch", "start", "kholo", "khol", "chalao", "volume", "mute", "pause", "next", "play", "music", "song")):
                if any(k in c_low for k in _URLS) or any(k in c_low for k in _APPS):
                    probe = "open " + clause
            _m, act = self.inspect(probe, honorific=honorific)
            if act is not None:
                key = (act.kind, act.target)
                if key not in seen:
                    seen.add(key)
                    actions.append(act)

        if not actions:
            return self.inspect(text, honorific=honorific)[0], []
        if len(actions) == 1:
            return f"Permission check: {actions[0].description}? Say 'Allow' or click Allow.", actions

        summary = ", ".join(f"({i}) {a.description}" for i, a in enumerate(actions, 1))
        return f"Permission check for {len(actions)} actions: {summary}. Say 'Allow' or click Allow.", actions


    def inspect(self, text: str, honorific: str = "Sir") -> tuple[str | None, PendingAutomation | None]:
        """Return (immediate_reply, pending_permission_action)."""
        raw = (text or "").strip()
        if not raw:
            return None, None
        low = re.sub(r"[!?.,]+$", "", raw.lower()).strip()

        # If we just asked "what kind of song do you prefer?"
        if self.awaiting_music_choice:
            if low in ("cancel", "no", "nope", "never mind", "nevermind", "rehne do", "nahi"):
                self.awaiting_music_choice = False
                return f"No problem, {honorific}! Cancelled music request.", None
            self.awaiting_music_choice = False
            act = PendingAutomation(
                kind="play_music",
                target=raw,
                description=f"Play '{raw}' on YouTube",
            )
            return f"Got it, {honorific}! Should I open YouTube for '{raw}'?", act

        # Generic music request -> cross-question first!
        generic_music = (
            "play music", "play a song", "play song", "ek music lagao", "ek music lagaw",
            "music lagao", "music lagaw", "gaana bajao", "gaana lagao", "song play karo",
            "play some music", "gana lagao",
        )
        if low in generic_music or (
            any(w in low for w in ("music", "song", "gaana", "gana"))
            and any(v in low for v in ("play", "lagao", "lagaw", "bajao", "sunao", "chala"))
            and len(low.split()) <= 4
        ):
            self.awaiting_music_choice = True
            return (
                f"{honorific}, what kind of song would you prefer right now? "
                "(e.g. Lo-fi, Hindi romantic, Workout, English pop, or tell me a specific song/artist)",
                None,
            )

        # Specific YouTube play / search (e.g. "play Believer on YouTube", "can you play Kesariya", "youtube pe X chalao")
        stripped = re.sub(r"^(?:please\s+|can you\s+|could you\s+|kindly\s+)+", "", low).strip()
        yt_query = None
        m_yt1 = re.match(r"^(?:play|search|watch|find)\s+(.+?)\s+(?:on|in)\s+youtube$", stripped)
        m_yt2 = re.match(r"^youtube\s+(?:pe|par|mein|me)\s+(.+?)(?:\s+(?:chalao|chala do|lagao|laga do|bajao|play karo|search karo|kholo))?$", stripped)
        m_yt3 = re.match(r"^(?:play)\s+(.+)$", stripped)
        m_yt4 = re.match(r"^(.+?)\s+(?:song|gaana|gana)\s+(?:chalao|lagao|lagaw|bajao|play karo)$", stripped)
        if m_yt1:
            yt_query = m_yt1.group(1).strip()
        elif m_yt2:
            yt_query = m_yt2.group(1).strip()
        elif m_yt4:
            yt_query = m_yt4.group(1).strip()
        elif m_yt3 and not any(stripped.startswith(p) for p in ("play pause", "play/pause")):
            yt_query = re.sub(r"\s+(?:on youtube|song|music)$", "", m_yt3.group(1)).strip()

        if yt_query and yt_query not in ("music", "a song", "song", "some music", "anything", "something"):
            yt_query = _clean_youtube_query(yt_query)
        if yt_query and yt_query not in ("music", "a song", "song", "some music", "anything", "something"):
            act = PendingAutomation(kind="play_music", target=yt_query, description=f"Play '{yt_query}' on YouTube")
            return f"Permission check: open YouTube for '{yt_query}'? Say 'Allow' or click Allow.", act

        # Generic Google search
        m_goog = re.match(r"^(?:search|google)\s+(.+?)(?:\s+on google)?$", stripped)
        if m_goog and "youtube" not in stripped:
            gq = m_goog.group(1).strip()
            gurl = f"https://www.google.com/search?q={urllib.parse.quote_plus(gq)}"
            act = PendingAutomation(kind="open_url", target=gurl, description=f"Google Search '{gq}'")
            return f"Permission check: search Google for '{gq}'? Say 'Allow' or click Allow.", act

        # Media controls
        if any(p in low for p in ("volume up", "increase volume", "awaz badhao", "sound up")):
            return f"Permission check: increase system volume, {honorific}?", PendingAutomation("media", "volume_up", "Increase Volume")
        if any(p in low for p in ("volume down", "decrease volume", "awaz kam", "sound down")):
            return f"Permission check: decrease system volume, {honorific}?", PendingAutomation("media", "volume_down", "Decrease Volume")
        if any(p in low for p in ("mute", "unmute", "silent mode", "awaz band")):
            return f"Permission check: toggle Mute/Unmute, {honorific}?", PendingAutomation("media", "mute", "Toggle Mute / Unmute")
        if any(p in low for p in ("play pause", "pause music", "resume music", "pause song")):
            return f"Permission check: toggle Play/Pause media, {honorific}?", PendingAutomation("media", "play_pause", "Play / Pause Media")
        if any(p in low for p in ("next song", "next track", "skip song", "agla gaana")):
            return f"Permission check: skip to Next Track, {honorific}?", PendingAutomation("media", "next_track", "Next Track")

        # Open websites / apps (English + Hinglish: "open X", "X kholo", "X open karo")
        wants_open = any(w in low for w in ("open", "launch", "start", "kholo", "khol", "chalao"))
        if wants_open:
            for key, (label, url) in _URLS.items():
                if key in low:
                    act = PendingAutomation("open_url", url, f"Open {label}")
                    return f"Permission check: should I open {label} in your browser, {honorific}?", act
            for key, (label, _cmd) in _APPS.items():
                if key in low:
                    act = PendingAutomation("open_app", key, f"Open {label}")
                    return f"Permission check: should I open {label}, {honorific}?", act

        return None, None


_ALLOW_WORDS = {
    "allow", "yes", "yeah", "yep", "sure", "ok", "okay", "go ahead",
    "proceed", "confirm", "approved", "do it", "haan", "ha", "han",
    "kar do", "kardo", "khol do", "kholdo", "chala do", "theek hai", "thik hai",
    "a lot", "alow", "alright", "all right", "allright",
}
_DENY_WORDS = {
    "no", "nope", "cancel", "stop", "deny", "don't", "dont",
    "nahi", "nahin", "rehne do", "mat karo", "band karo", "abort",
}


def parse_voice_permission(text: str) -> bool | None:
    """Return True for allow, False for cancel, None if not a permission reply."""
    low = re.sub(r"[!?.,]+$", "", (text or "").lower()).strip()
    if not low or len(low.split()) > 4:
        return None
    if low in _ALLOW_WORDS or any(low.startswith(w + " ") for w in ("allow", "yes", "haan", "ok", "okay")):
        return True
    if low in _DENY_WORDS or any(low.startswith(w + " ") for w in ("no", "cancel", "nahi", "nahin")):
        return False
    return None


def split_compound_commands(text: str) -> list[str]:
    """Split 'open chrome and youtube, then volume up' into individual clauses."""
    parts = re.split(r"\s*(?:,|;|\band\b|\baur\b|\bthen\b|\bphir\b|\buske\s+baad\b|\bafter\s+that\b)\s*", text or "", flags=re.I)
    return [p.strip() for p in parts if p and p.strip()]