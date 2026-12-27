from __future__ import annotations

import asyncio
import ctypes
import os
import queue
import re
import tempfile
from PySide6.QtCore import QThread, Signal


NEURAL_VOICES = [
    {"id": "neural:auto", "name": "MIZU Auto Multi-Lang (Hindi + EN + Any, Female)"},
    {"id": "neural:hi-IN-SwaraNeural", "name": "MIZU Hindi/Hinglish - Swara (Smooth Neural, Female)"},
    {"id": "neural:en-IN-NeerjaNeural", "name": "MIZU Indian EN - Neerja (Smooth Neural, Female)"},
    {"id": "neural:en-US-AnaNeural", "name": "MIZU Cute Girl - Ana (Smooth Neural, Female)"},
    {"id": "neural:en-US-JennyNeural", "name": "MIZU Warm & Clear - Jenny (Smooth Neural, Female)"},
    {"id": "neural:en-US-AriaNeural", "name": "MIZU Expressive - Aria (Smooth Neural, Female)"},
    {"id": "neural:bn-IN-TanishaaNeural", "name": "MIZU Bengali - Tanishaa (Smooth Neural, Female)"},
]

_HINGLISH_WORDS = {
    "kya", "hai", "hain", "hoon", "hu", "ho", "nahi", "nahin", "karo", "kar", "karen",
    "aaj", "abhi", "kal", "mera", "meri", "mere", "tum", "tumhara", "aap", "aapka",
    "batao", "bata", "sun", "suno", "rahi", "raha", "kahan", "kaha", "kaise", "kyun",
    "acha", "achha", "theek", "thik", "shukriya", "namaste", "dhanyawad", "baat",
    "gaana", "gana", "lagao", "bajao", "kholo", "chalo", "madam", "bhi", "sab", "yahan",
    "wahan", "karna", "hoga", "chahiye", "pasand", "pyaar", "dost", "yaar", "sirf",
}

_INDIAN_EN_HINTS = {
    "tripura", "agartala", "india", "indian", "abhay", "harshil", "delhi", "mumbai",
    "kolkata", "bangalore", "rupees", "lakh", "crore", "ji",
}


def clean_for_speech(text: str) -> str:
    t = re.sub(r"https?://\S+", "", text or "")
    t = re.sub(r"[*_`#>\[\]~]+", " ", t)
    # Remove emojis / stray pictographs so TTS never reads them literally
    t = re.sub(r"[\U00010000-\U0010FFFF]", " ", t)
    t = t.replace("\u2022", ", ").replace("\u2014", ", ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def detect_best_neural_voice(text: str, preferred_voice: str | None = None) -> str:
    """Automatically sync voice language with reply script/content (zero extra RAM)."""
    if preferred_voice and preferred_voice.startswith("neural:") and preferred_voice != "neural:auto":
        # Even if user picked an English voice, ALWAYS switch to native Hindi/Bengali when script is non-Latin
        if re.search(r"[\u0900-\u097F]", text):
            return "hi-IN-SwaraNeural"
        if re.search(r"[\u0980-\u09FF]", text):
            return "bn-IN-TanishaaNeural"
        return preferred_voice.split("neural:", 1)[1]

    # Script-based instant detection
    if re.search(r"[\u0900-\u097F]", text):
        return "hi-IN-SwaraNeural"
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn-IN-TanishaaNeural"
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta-IN-PallaviNeural"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te-IN-ShrutiNeural"
    if re.search(r"[\u0600-\u06FF]", text):
        return "ar-SA-ZariyahNeural"
    if re.search(r"[\u3040-\u30FF\u4E00-\u9FFF]", text):
        return "ja-JP-NanamiNeural"

    # Hinglish / Indian English detection for Roman script
    words = set(re.findall(r"[a-zA-Z]+", (text or "").lower()))
    if len(words & _HINGLISH_WORDS) >= 2:
        return "hi-IN-SwaraNeural"
    if words & _INDIAN_EN_HINTS:
        return "en-IN-NeerjaNeural"
    return "en-IN-NeerjaNeural"


def _co_init():
    try:
        import pythoncom
        pythoncom.CoInitialize()
        return lambda: pythoncom.CoUninitialize()
    except Exception:
        try:
            ctypes.windll.ole32.CoInitialize(None)
            return lambda: ctypes.windll.ole32.CoUninitialize()
        except Exception:
            return lambda: None


def _mci(cmd: str):
    try:
        ctypes.windll.winmm.mciSendStringW(cmd, None, 0, 0)
    except Exception:
        pass


def _rate_to_pct(rate: int) -> str:
    pct = max(-25, min(35, round((int(rate) - 165) * 0.55)))
    return f"{pct:+d}%"


def _speak_neural(text: str, voice_name: str, rate: int, volume: float):
    import edge_tts

    fd, mp3_path = tempfile.mkstemp(prefix="mizu_tts_", suffix=".mp3")
    os.close(fd)
    try:
        async def _save():
            comm = edge_tts.Communicate(text=text, voice=voice_name, rate=_rate_to_pct(rate))
            await comm.save(mp3_path)

        asyncio.run(_save())
        alias = "mizu_tts_alias"
        _mci(f"close {alias}")
        _mci(f'open "{mp3_path}" type mpegvideo alias {alias}')
        vol_1000 = max(0, min(1000, int(float(volume) * 1000)))
        _mci(f"setaudio {alias} volume to {vol_1000}")
        _mci(f"play {alias} wait")
        _mci(f"close {alias}")
    finally:
        try:
            os.remove(mp3_path)
        except OSError:
            pass


def _list_sapi_voices():
    try:
        import pyttsx3
        probe = pyttsx3.init("sapi5")
        voices = [{"id": v.id, "name": f"{v.name} (Offline)"} for v in probe.getProperty("voices")]
        try:
            probe.stop()
        except Exception:
            pass
        del probe
        return voices
    except Exception:
        return []


def _speak_sapi(text: str, voice_id: str | None, rate: int, volume: float):
    import pyttsx3

    is_hindi = bool(re.search(r"[\u0900-\u097F]", text))
    engine = pyttsx3.init("sapi5")
    try:
        engine.setProperty("rate", max(125, min(220, int(rate))))
        engine.setProperty("volume", max(0.0, min(1.0, float(volume))))
        if voice_id and not voice_id.startswith("neural:"):
            engine.setProperty("voice", voice_id)
        else:
            voices = engine.getProperty("voices")
            # Pick Hindi/Indian voice first when text is Hindi, otherwise best female voice
            hints = ("kalpana", "heera", "swara", "hindi", "india", "hazel", "zira", "female") if is_hindi else ("heera", "hazel", "zira", "aria", "jenny", "female")
            chosen = None
            for h in hints:
                for v in voices:
                    if h in v.name.lower():
                        chosen = v.id
                        break
                if chosen:
                    break
            if chosen:
                engine.setProperty("voice", chosen)
        engine.say(text)
        engine.runAndWait()
    finally:
        try:
            engine.stop()
        except Exception:
            pass
        del engine


class VoiceWorker(QThread):
    voices_ready = Signal(list)
    voice_error = Signal(str)
    speaking_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.commands = queue.Queue()
        self._closing = False

    def speak(self, text, voice_id=None, rate=165, volume=0.9):
        self.commands.put(("speak", str(text), voice_id, int(rate), float(volume)))

    def set_voice(self, voice_id):
        self.commands.put(("voice", voice_id))

    def stop_speaking(self):
        while not self.commands.empty():
            try:
                item = self.commands.get_nowait()
                if item[0] == "close":
                    self.commands.put(item)
                    break
            except queue.Empty:
                break
        _mci("stop mizu_tts_alias")
        _mci("close mizu_tts_alias")

    def close_worker(self):
        self._closing = True
        self.stop_speaking()
        self.commands.put(("close",))

    def run(self):
        uninit = _co_init()
        try:
            voices = list(NEURAL_VOICES) + _list_sapi_voices()
            self.voices_ready.emit(voices)
            current_voice = "neural:auto"

            while not self._closing:
                command = self.commands.get()
                kind = command[0]
                if kind == "close":
                    break
                if kind == "voice":
                    current_voice = command[1]
                    continue
                if kind == "speak":
                    _, raw_text, voice_id, rate, volume = command
                    text = clean_for_speech(raw_text)
                    if not text:
                        continue
                    selected = voice_id or current_voice or "neural:auto"
                    self.speaking_changed.emit(True)
                    try:
                        if selected.startswith("neural:") or not selected:
                            neural_name = detect_best_neural_voice(text, selected)
                            try:
                                _speak_neural(text, neural_name, rate, volume)
                            except Exception:
                                _speak_sapi(text, None, rate, volume)
                        else:
                            # If user picked offline English SAPI5, still use Hindi neural when script is Hindi
                            if re.search(r"[\u0900-\u097F\u0980-\u09FF]", text):
                                try:
                                    _speak_neural(text, detect_best_neural_voice(text, "neural:auto"), rate, volume)
                                except Exception:
                                    _speak_sapi(text, selected, rate, volume)
                            else:
                                _speak_sapi(text, selected, rate, volume)
                    except Exception as exc:
                        self.voice_error.emit(f"Voice error: {exc}")
                    finally:
                        self.speaking_changed.emit(False)
        finally:
            _mci("close mizu_tts_alias")
            uninit()


class VoiceService:
    """Auto Language-Sync neural girl voice (Hindi/Hinglish/EN/Any) + pyttsx3 offline fallback."""

    def __init__(self, auto_start: bool = False):
        self.worker = VoiceWorker()
        if auto_start:
            self.worker.start()

    def start(self):
        if not self.worker.isRunning():
            self.worker.start()

    def speak(self, text, voice_id=None, rate=165, volume=0.9):
        if text:
            self.start()
            self.worker.speak(text, voice_id, rate, volume)

    def stop(self):
        self.worker.stop_speaking()

    def shutdown(self):
        if self.worker.isRunning():
            self.worker.close_worker()
            self.worker.wait(2500)
