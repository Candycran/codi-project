"""Always-on "Hey Codi" wake word listener.

Two paths are supported:

1. A custom openWakeWord model (``wake.model_path``) when openWakeWord is installed.
2. A local rolling speech-to-text loop (sounddevice + faster-whisper) that listens
   to short microphone chunks and looks for the wake phrase.

When neither set of packages is installed the listener reports itself as
unavailable. The browser UI then keeps the always-on wake loop (Web Speech API)
instead. Detection publishes ``{"type": "wake"}`` on the event bus.
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any

WAKE_VARIANTS = ("hey codi", "hey cody", "hey kodi", "hi codi", "ok codi", "okay codi")


def matches_wake(text: str, phrase: str = "hey codi") -> bool:
    clean = " ".join((text or "").lower().replace("-", " ").split())
    candidates = {phrase.strip().lower(), *WAKE_VARIANTS}
    return any(c and re.search(r"(?:^|[^a-z])" + re.escape(c) + r"(?:$|[^a-z])", clean) for c in candidates)


class WakeWordListener:
    def __init__(self, bus: Any, stt: Any, phrase: str = "hey codi", model_path: str = "", cooldown: float = 2.5) -> None:
        self.bus = bus
        self.stt = stt
        self.phrase = phrase
        self.model_path = model_path
        self.cooldown = cooldown
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last_wake = 0.0
        self._mode = "idle"
        self._reason = ""

    def _deps(self) -> dict[str, Any]:
        info: dict[str, Any] = {"sounddevice": False, "numpy": False, "openwakeword": False}
        for name in info:
            try:
                __import__(name)
                info[name] = True
            except Exception:
                info[name] = False
        return info

    def status(self) -> dict[str, Any]:
        deps = self._deps()
        whisper_ok = bool(self.stt.status().get("available")) if self.stt else False
        if deps["openwakeword"] and self.model_path:
            mode, available, reason = "openwakeword", deps["sounddevice"] and deps["numpy"], ""
        elif deps["sounddevice"] and deps["numpy"] and whisper_ok:
            mode, available, reason = "whisper-loop", True, ""
        else:
            mode = "unavailable"
            available = False
            missing = []
            if not deps["sounddevice"]:
                missing.append("sounddevice")
            if not deps["numpy"]:
                missing.append("numpy")
            if not whisper_ok:
                missing.append("faster-whisper")
            reason = "Install " + ", ".join(missing) + " for server-side wake word detection."
            if deps["openwakeword"] and not self.model_path:
                reason = "openWakeWord is installed; set wake.model_path to a custom 'hey codi' model file."
        return {"mode": mode, "available": bool(available), "running": bool(self._thread and self._thread.is_alive()), "reason": reason}

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        info = self.status()
        if not info["available"]:
            self._mode = info["mode"]
            self._reason = info["reason"]
            return False
        self._mode = info["mode"]
        self._stop.clear()
        target = self._loop_openwakeword if self._mode == "openwakeword" else self._loop_whisper
        self._thread = threading.Thread(target=target, name="codi-wake", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _emit(self) -> None:
        now = time.time()
        if now - self._last_wake < self.cooldown:
            return
        self._last_wake = now
        if self.bus is not None:
            self.bus.publish({"type": "wake", "phrase": self.phrase})

    def _loop_whisper(self) -> None:
        import numpy as np  # type: ignore
        import sounddevice as sd  # type: ignore
        import tempfile
        import wave

        sample_rate = 16000
        chunk_seconds = 3.0
        try:
            while not self._stop.is_set():
                recording = sd.rec(int(sample_rate * chunk_seconds), samplerate=sample_rate, channels=1, dtype="int16")
                sd.wait()
                audio = recording.flatten()
                # Skip silence: rough energy gate.
                if float(np.sqrt(np.mean(audio.astype("float32") ** 2))) < 250:
                    continue
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
                    with wave.open(tmp.name, "wb") as wav:
                        wav.setnchannels(1)
                        wav.setsampwidth(2)
                        wav.setframerate(sample_rate)
                        wav.writeframes(audio.tobytes())
                    text = self.stt.transcribe(tmp.name) or ""
                if matches_wake(text, self.phrase):
                    self._emit()
        except Exception as exc:  # microphone missing or blocked
            self._reason = f"Wake listener stopped: {exc}"
            self._mode = "error"

    def _loop_openwakeword(self) -> None:
        import numpy as np  # type: ignore
        import sounddevice as sd  # type: ignore
        from openwakeword.model import Model  # type: ignore

        model = Model(wakeword_models=[self.model_path])
        sample_rate = 16000
        try:
            while not self._stop.is_set():
                frame = sd.rec(int(sample_rate * 0.25), samplerate=sample_rate, channels=1, dtype="int16")
                sd.wait()
                scores = model.predict(np.squeeze(frame))
                if any(float(v) > 0.6 for v in scores.values()):
                    self._emit()
        except Exception as exc:
            self._reason = f"Wake listener stopped: {exc}"
            self._mode = "error"
