# MIZU — Phase 1, Build 05+ (Alarms, Countdowns, Birthdays & Gemini AI Chat)

MIZU is a lightweight, local-first Windows desktop AI companion and universal reminder assistant built with **Python 3.12 + PySide6**.

## Features Included

1. **Dashboard** — Dynamic greeting, live date/time, quick stats cards (Active Reminders, Active Alarms, Running Timers, Next Birthday), upcoming tasks, and quick actions.
2. **Reminders** — Full create/edit/delete workflow, repeat presets (`One-time`, `30 min`, `Hourly`, `Daily`, `Weekly`, `Custom`), repeat count, descriptions, search, and `All / Active / Completed` filters.
3. **Alarms** — One-time or repeating alarms (Every day, Weekdays, custom days), toggle on/off, edit/delete, **Snooze 5 min**, voice/sound alerts, and desktop tray notifications.
4. **Countdowns** — Both **Quick Duration Timers** (custom H:M:S + presets: `1m`, `5m`, `10m`, `15m`, `25m Focus`, `1h`) with Start/Pause/Reset and **Event Date Countdowns** showing live remaining time.
5. **Birthdays** — Save birthdays with optional turning age, notes/gift ideas, advance reminder days, leap-year handling (Feb 29), and daily automatic notifications.
6. **Period Care** — Preserved local cycle tracking with interactive calendar view, cycle history table, dual prediction, and user-confirmed start/end controls.
7. **Character & AI Chat (Gemini API + Offline Fallback)** — Floating anime companion plus multi-turn chat powered by the **Gemini API** when `GEMINI_API_KEY` is configured (supports English, Hindi, Hinglish, Q&A, planning, and live awareness of your reminders, alarms, countdowns, and birthdays). If no key is set or you're offline, MIZU automatically falls back to local offline replies.
8. **Settings** — Gemini API key status & model selector, offline Windows SAPI5 voice controls, pastel accent themes (`Sky`, `Ice`, `Periwinkle`), compact mode, system tray behavior, and manual SQLite backup.

## Requirements

- Windows 10 / 11
- Python 3.12 (64-bit recommended)
- PySide6 `>=6.7,<7`
- pyttsx3 `>=2.90,<3` (offline Windows SAPI5)
- *(No extra packages required for Gemini API — uses Python's standard library.)*

## Quick Start (Windows)

Double-click `setup_mizu.bat` once, then launch with `run_mizu.bat`.

Or from PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

## Setting Up `GEMINI_API_KEY` (Optional AI Chat)

Get your API key from Google AI Studio (`https://aistudio.google.com/apikey`), then configure it using **any one** of these methods (priority order):

### Option 1: Windows Environment Variable (Recommended)
```powershell
setx GEMINI_API_KEY "your_actual_api_key_here"
```
*(Restart your terminal / MIZU after running `setx`.)*

### Option 2: Local `.env` File
1. Copy `.env.example` to `.env` in the project folder.
2. Replace `your_gemini_api_key_here` with your real key.
3. Optional: set `GEMINI_MODEL=gemini-2.5-flash` (or `gemini-2.5-pro`).

*(Note: `.env` is already added to `.gitignore` so your secret key is never committed.)*

### Option 3: Settings Page Fallback
Paste your key inside **Settings → Gemini AI Chat → Fallback API key**.

## Local Data Locations

- Database: `%LOCALAPPDATA%\MIZU\mizu.db`
- Automatic pre-Build05 backup: `%LOCALAPPDATA%\MIZU\mizu_pre_build05_backup.db`
- Manual backups: `%LOCALAPPDATA%\MIZU\mizu_backup_YYYYMMDD_HHMMSS.db`
- Settings: `%LOCALAPPDATA%\MIZU\settings.json`

## Screenshots

- [Dashboard](docs/screenshots/Screenshot_2026-12-27_203048.png)
- [Character with desktop background](docs/screenshots/Screenshot_2026-12-27_203131.png)
- [Quick chat open](docs/screenshots/Screenshot_2026-12-27_203238.png)
- [Quick chat and desktop view](docs/screenshots/Screenshot_2026-12-27_203146.png)
- [Voice/listening state](docs/screenshots/Screenshot_2026-12-27_203206.png)
- [Active chat response](docs/screenshots/Screenshot_2026-12-27_203216.png)

## Privacy & Medical Notes

- Reminders, alarms, countdowns, birthdays, and Period Care stay 100% local in SQLite.
- Gemini API is only contacted when you send a chat message **and** `GEMINI_API_KEY` is configured.
- Period Care cycle predictions are estimates only, not medical advice.
