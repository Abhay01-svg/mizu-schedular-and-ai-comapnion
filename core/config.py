from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


DEFAULT_SETTINGS: dict[str, Any] = {
    # Legacy Build04 top-level voice keys preserved for backward compatibility
    "enabled": True,
    "voice_id": "",
    "rate": 160,
    "volume": 85,
    # Build05 character settings
    "character_visible": True,
    "character_position": "bottom_right",  # bottom_right | middle_right | top_right | custom
    "character_x": None,
    "character_y": None,
    "character_animate": True,
    "character_always_on_top": True,
    # Build05 appearance & app behavior
    "theme_accent": "sky",  # sky | ice | periwinkle
    "compact_mode": False,
    "tray_notifications": True,
    "start_minimized": False,
    "speak_companion_replies": True,
    "user_name": "",
}


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    """Minimal dependency-free .env loader that never overwrites existing env vars."""
    loaded: dict[str, str] = {}
    if env_path is None:
        return loaded
    path = Path(env_path)
    if not path.exists() or not path.is_file():
        return loaded
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
                val = val[1:-1]
            if not key:
                continue
            loaded[key] = val
            if key not in os.environ or not os.environ[key].strip():
                os.environ[key] = val
    except OSError:
        pass
    return loaded


def get_gemini_api_key(settings: dict[str, Any] | None = None) -> str:
    """Backend-only lookup: reads GEMINI_API_KEY strictly from OS env / .env."""
    env_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if env_key and env_key != "your_gemini_api_key_here":
        return env_key
    return ""


def get_gemini_model(settings: dict[str, Any] | None = None) -> str:
    """Backend-only lookup: reads GEMINI_MODEL strictly from OS env / .env."""
    env_model = (os.environ.get("GEMINI_MODEL") or "").strip()
    return env_model or "gemini-2.5-flash"


def get_data_dir() -> Path:
    local_root = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    data_dir = local_root / "MIZU"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def load_settings(settings_path: Path) -> dict[str, Any]:
    merged = dict(DEFAULT_SETTINGS)
    try:
        if settings_path.exists():
            raw = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                # Do not persist/load any legacy API key from frontend settings.json
                raw.pop("gemini_api_key", None)
                raw.pop("gemini_model", None)
                merged.update(raw)
    except Exception:
        pass
    return merged


def save_settings(settings_path: Path, settings: dict[str, Any]) -> bool:
    clean = {k: v for k, v in settings.items() if k not in ("gemini_api_key", "gemini_model")}
    merged = {**DEFAULT_SETTINGS, **clean}
    try:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        settings_path.write_text(json.dumps(merged, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def extract_voice_settings(settings: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(settings.get("enabled", True)),
        "voice_id": str(settings.get("voice_id", "") or ""),
        "rate": int(settings.get("rate", 160)),
        "volume": int(settings.get("volume", 85)),
    }
