from __future__ import annotations

import array
import io
import math
import os
import re
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Callable

from voice.mic_recorder import transcribe_wav_with_gemini


SAMPLE_RATE = 16000
BLOCK_SIZE = 1024  # ~64ms per chunk
SILENCE_END_SEC = 0.85
MAX_UTTERANCE_SEC = 18.0
MIN_SPEECH_SEC = 0.22
AWAKE_WINDOW_SEC = 30.0

_WAKE_PATTERNS = (
    r"\b(?:hey|ok|okay|hi|hello|yo|are\s+you)\s+(?:mizu|mezu|miju|meju|mizzu|misu|miso|mizo)\b",
    r"\b(?:mizu|mezu|miju|meju|mizzu|misu)\b",
    r"\bkahan?\s+(?:ho|hoon|hai)\s+(?:mizu|mezu|miju)\b",
    r"\bsun\s+rahi\s+(?:ho|hoon|hai)\s+(?:mizu|mezu|miju)\b",
    r"(?:\u092e\u093f\u091c\u093c\u0942|\u092e\u093f\u091c\u0942|\u092e\u0940\u091c\u0942|\u092e\u093f\u091c\u0941|\u092e\u093f\u0938\u0942|\u092e\u0940\u091c\u0941)",
)


def _rms_int16(raw_bytes: bytes) -> float:
    if not raw_bytes:
        return 0.0
    samples = array.array("h")
    samples.frombytes(raw_bytes)
    n = len(samples)
    if n == 0:
        return 0.0
    total = 0.0
    for s in samples:
        total += s * s
    return math.sqrt(total / n)


def match_wake_phrase(text: str) -> tuple[bool, str]:
    """Return (matched, remaining_command_after_wake_phrase)."""
    raw = (text or "").strip()
    low = raw.lower()
    for pat in _WAKE_PATTERNS:
        m = re.search(pat, low)
        if m:
            before = raw[:m.start()].strip(" ,.!?")
            after = raw[m.end():].strip(" ,.!?")
            remainder = after if after else before
            return True, remainder.strip()
    return False, ""



def _pick_real_input_device(sd):
    """Prefer real laptop Microphone Array over virtual mics like Camo / Stereo Mix."""
    bad = ("camo", "stereo mix", "pc speaker", "virtual", "cable")
    best = None
    for idx, d in enumerate(sd.query_devices()):
        if d.get("max_input_channels", 0) <= 0:
            continue
        name = (d.get("name") or "").lower()
        if any(b in name for b in bad):
            continue
        if "microphone array" in name or "amd" in name:
            return idx, int(d.get("default_samplerate") or 16000), d["name"]
        if best is None:
            best = (idx, int(d.get("default_samplerate") or 16000), d["name"])
    if best:
        return best
    di = sd.default.device[0]
    info = sd.query_devices(di)
    return di, int(info.get("default_samplerate") or 16000), info["name"]


def _write_temp_wav(pcm_chunks: list[bytes], sample_rate: int = SAMPLE_RATE) -> Path:
    fd, path = tempfile.mkstemp(prefix="mizu_hf_", suffix=".wav")
    os.close(fd)
    p = Path(path)
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"".join(pcm_chunks))
    return p


class HandsFreeListener:
    """Continuous low-RAM microphone listener with RMS VAD and wake-word detection."""

    def __init__(
        self,
        get_api_key: Callable[[], str],
        on_wake: Callable[[], None],
        on_command: Callable[[str], None],
        on_status: Callable[[str], None],
        on_level: Callable[[float], None] | None = None,
    ):
        self.get_api_key = get_api_key
        self.on_wake = on_wake
        self.on_command = on_command
        self.on_status = on_status
        self.on_level = on_level or (lambda _v: None)

        self.enabled = False
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._pause_until = 0.0
        self._tts_active = False
        self._awake_until = 0.0
        self._permission_pending = False
        self._is_quick_chat_open: Callable[[], bool] = lambda: False

    def set_chat_open_check(self, fn: Callable[[], bool]) -> None:
        self._is_quick_chat_open = fn

    def set_tts_active(self, active: bool) -> None:
        self._tts_active = bool(active)
        if not active:
            self._pause_until = max(self._pause_until, time.time() + 1.2)

    def pause_for(self, seconds: float) -> None:
        """Anti-echo pause while MIZU is speaking TTS."""
        self._pause_until = max(self._pause_until, time.time() + max(0.0, seconds))

    def keep_awake(self, seconds: float = AWAKE_WINDOW_SEC) -> None:
        self._awake_until = max(self._awake_until, time.time() + seconds)

    def set_permission_pending(self, pending: bool) -> None:
        self._permission_pending = bool(pending)
        if pending:
            self.on_status("Permission active - say Allow or Cancel.")
        elif self.enabled:
            self.on_status(
                "Active - listening for command..."
                if self.is_awake()
                else "Wake-only - say 'Hey MIZU'..."
            )

    def is_awake(self) -> bool:
        return time.time() < self._awake_until or self._is_quick_chat_open()

    def get_state(self) -> str:
        if not self.enabled:
            return "inactive"
        if self._permission_pending:
            return "permission"
        if self.is_awake():
            return "active"
        return "wake_only"

    def start(self) -> tuple[bool, str]:
        if self.enabled and self._thread and self._thread.is_alive():
            return True, "Active - listening for command..." if self.is_awake() else "Wake-only - say 'Hey MIZU'..."
        try:
            import sounddevice  # noqa: F401
        except Exception as exc:
            return False, f"sounddevice missing: {exc}"

        self._stop_evt.clear()
        self.enabled = True
        self._permission_pending = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True, "Wake-only - say 'Hey MIZU'..."

    def stop(self) -> None:
        self.enabled = False
        self._permission_pending = False
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _loop(self) -> None:
        import queue
        import sounddevice as sd

        audio_q: queue.Queue[bytes] = queue.Queue(maxsize=400)

        def _callback(indata, frames, time_info, status):
            if self._stop_evt.is_set():
                return
            try:
                audio_q.put_nowait(bytes(indata))
            except queue.Full:
                pass

        try:
            dev_idx, dev_sr, dev_name = _pick_real_input_device(sd)
            self._capture_sr = dev_sr
            print(f"[MIC] Using: id={dev_idx} sr={dev_sr} {dev_name}")
            stream = sd.RawInputStream(
                device=dev_idx,
                samplerate=dev_sr,
                channels=1,
                dtype="int16",
                blocksize=BLOCK_SIZE,
                callback=_callback,
            )
            stream.start()
        except Exception as exc:
            self.on_status(f"Hands-free mic error: {exc}")
            self.enabled = False
            return

        noise_floor = 250.0
        in_speech = False
        chunks: list[bytes] = []
        speech_started = 0.0
        last_loud = 0.0
        loud_streak = 0

        try:
            self.on_status("Wake-only - say 'Hey MIZU'...")
            while not self._stop_evt.is_set():
                try:
                    raw = audio_q.get(timeout=0.2)
                except queue.Empty:
                    continue

                now = time.time()
                if self._tts_active or now < self._pause_until:
                    in_speech = False
                    chunks.clear()
                    loud_streak = 0
                    continue

                rms = _rms_int16(raw)
                norm_lvl = min(1.0, max(0.0, (rms - noise_floor * 0.8) / 2600.0))
                self.on_level(norm_lvl)
                threshold = max(200.0, noise_floor * 2.0)

                if not in_speech:
                    # Smoothly adapt ambient room noise floor when quiet
                    if rms < threshold:
                        noise_floor = 0.96 * noise_floor + 0.04 * rms
                        loud_streak = 0
                    else:
                        loud_streak += 1
                        if loud_streak >= 2:  # ~190ms sustained speech
                            in_speech = True
                            speech_started = now
                            last_loud = now
                            chunks = [raw]
                            if self.is_awake():
                                self.on_status("Active - listening for command...")
                else:
                    chunks.append(raw)
                    if rms >= threshold * 0.78:
                        last_loud = now

                    dur = now - speech_started
                    sil = now - last_loud
                    if sil >= SILENCE_END_SEC or dur >= MAX_UTTERANCE_SEC:
                        in_speech = False
                        loud_streak = 0
                        captured = chunks
                        chunks = []
                        if dur >= MIN_SPEECH_SEC:
                            self._handle_utterance(captured)
        finally:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def _handle_utterance(self, pcm_chunks: list[bytes]) -> None:
        api_key = self.get_api_key()
        if self._tts_active or time.time() < self._pause_until:
            return
        if not api_key:
            return
        wav_path = _write_temp_wav(pcm_chunks, getattr(self, '_capture_sr', SAMPLE_RATE))
        now = time.time()
        is_awake = self.is_awake()

        if is_awake:
            self.on_status("Understanding...")
        print(f'[HF SEND] chunks={len(pcm_chunks)} awake={is_awake} tts_active={self._tts_active}')
        text, err = transcribe_wav_with_gemini(wav_path, api_key, timeout=8)
        print(f'[HF HEARD] text={text!r} err={err!r}')
        if err or not text:
            if is_awake:
                self.on_status(
                    "Permission active - say Allow or Cancel."
                    if self._permission_pending
                    else "Active - listening for command..."
                )
            return

        cleaned = text.strip()
        if len(cleaned) < 2:
            return

        # Ignore tiny non-speech echoes
        if not is_awake:
            woke, remainder = match_wake_phrase(cleaned)
            if not woke:
                return
            self._awake_until = time.time() + AWAKE_WINDOW_SEC
            self.on_status("Active - listening for command...")
            self.on_wake()
            if remainder:
                self.on_command(remainder)
            else:
                self.on_command("__MIZU_WAKE_ONLY__")
        else:
            woke, remainder = match_wake_phrase(cleaned)
            self._awake_until = time.time() + AWAKE_WINDOW_SEC
            self.on_status("Active - listening for command...")
            if woke and not remainder:
                self.on_command("__MIZU_WAKE_ONLY__")
            else:
                self.on_command(remainder if woke else cleaned)
