"""Local speech-to-text with faster-whisper (free, open source, runs offline)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any


class WhisperSTT:
    """Lazy wrapper around faster_whisper. Returns None when not installed."""

    def __init__(self, model_name: str = "base", language: str = "en") -> None:
        self.model_name = model_name
        self.language = language
        self._model: Any = None
        self._lock = threading.Lock()
        self._error: str | None = None

    def status(self) -> dict[str, Any]:
        try:
            import faster_whisper  # noqa: F401

            available = True
            reason = ""
        except Exception as exc:
            available = False
            reason = f"faster-whisper is not installed ({exc.__class__.__name__})."
        return {"engine": "faster-whisper", "available": available, "model": self.model_name, "reason": reason}

    def _load(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel  # type: ignore

            self._model = WhisperModel(self.model_name, device="auto", compute_type="int8")
        return self._model

    def transcribe(self, audio_path: str | Path) -> str | None:
        with self._lock:
            try:
                model = self._load()
                segments, _info = model.transcribe(str(audio_path), language=self.language or None, vad_filter=True)
                text = " ".join(segment.text.strip() for segment in segments).strip()
                self._error = None
                return text
            except Exception as exc:
                self._error = str(exc)
                return None
