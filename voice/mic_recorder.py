from __future__ import annotations

import base64
import ctypes
import json
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
_TRANSCRIBE_MODELS = (
    "gemini-transcribe-1",
    "gemini-3.5-transcribe",
    "gemini-3.1-flash-lite",
)


def _mci(cmd: str) -> int:
    try:
        return int(ctypes.windll.winmm.mciSendStringW(cmd, None, 0, 0))
    except Exception:
        return -1


def _mci_err(code: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.winmm.mciGetErrorStringW(code, buf, 255)
        return buf.value.strip() or f"code {code}"
    except Exception:
        return f"code {code}"


class MicRecorder:
    """Lightweight Windows MCI microphone recorder with native format fallback."""

    def __init__(self, alias: str = "mizu_mic_rec"):
        self.alias = alias
        self.recording = False
        self._wav_path: str | None = None

    def start(self) -> tuple[bool, str]:
        if self.recording:
            return True, "Already recording."
        fd, path = tempfile.mkstemp(prefix="mizu_mic_", suffix=".wav")
        os.close(fd)
        self._wav_path = path

        _mci(f"close {self.alias}")
        rc = _mci(f"open new type waveaudio alias {self.alias}")
        if rc != 0:
            return False, f"Mic open failed: {_mci_err(rc)}. Check Windows Mic Privacy."

        # Try clean native-compatible wave formats before falling back to driver default
        _mci(f"set {self.alias} time format ms")
        format_cmds = (
            f"set {self.alias} bitspersample 16 channels 1 samplespersec 16000 alignment 2 bytespersec 32000",
            f"set {self.alias} bitspersample 16 channels 1 samplespersec 44100 alignment 2 bytespersec 88200",
            "",  # Let Windows driver choose default format
        )
        last_rc = -1
        for fmt in format_cmds:
            if fmt:
                _mci(fmt)
            last_rc = _mci(f"record {self.alias}")
            if last_rc == 0:
                self.recording = True
                return True, "Listening..."

        _mci(f"close {self.alias}")
        return False, f"Mic failed: {_mci_err(last_rc)} (enable Settings -> Privacy -> Microphone -> Desktop apps)."

    def stop(self) -> Path | None:
        if not self.recording:
            return None
        self.recording = False
        path = self._wav_path
        _mci(f"stop {self.alias}")
        if path:
            _mci(f'save {self.alias} "{path}"')
        _mci(f"close {self.alias}")
        if path and Path(path).exists() and Path(path).stat().st_size > 1000:
            return Path(path)
        if path:
            try:
                os.remove(path)
            except OSError:
                pass
        return None


def transcribe_wav_with_gemini(wav_path: Path, api_key: str, timeout: int = 8) -> tuple[str | None, str | None]:
    """Transcribe a WAV recording using gemini-transcribe-1 (pure stdlib REST)."""
    api_key = (api_key or "").strip()
    if not api_key:
        return None, "GEMINI_API_KEY is not set (voice input needs API key)."
    if not wav_path or not wav_path.exists():
        return None, "No audio captured."

    try:
        audio_b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
    except Exception as exc:
        return None, f"Audio read error: {exc}"
    finally:
        try:
            wav_path.unlink(missing_ok=True)
        except OSError:
            pass

    payload = {
        "contents": [{
            "role": "user",
            "parts": [
                {"text": "Transcribe the exact spoken words in plain text only. Prefer English spelling for English/Hinglish phrases and names like MIZU, YouTube, Chrome, Gmail, Agartala, Tripura, India. Do not invent text if audio is silent."},
                {"inline_data": {"mime_type": "audio/wav", "data": audio_b64}},
            ],
        }],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 200},
    }
    data = json.dumps(payload).encode("utf-8")
    last_err = "Transcription failed."

    for model in _TRANSCRIBE_MODELS:
        url = f"{GEMINI_API_BASE}/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            cands = body.get("candidates") or []
            if cands:
                parts = (cands[0].get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts).strip()
                if text:
                    return text, None
            last_err = f"{model} returned empty transcript."
        except urllib.error.HTTPError as exc:
            last_err = f"{model} HTTP {exc.code}"
            continue
        except Exception as exc:
            last_err = f"{model} error: {exc}"
            continue

    return None, last_err
