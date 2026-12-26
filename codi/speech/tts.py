"""Local text-to-speech with Piper (free, open source, runs offline).

The browser falls back to the built-in Web Speech API when Piper is missing.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


class PiperTTS:
    def __init__(self, model_path: str = "") -> None:
        self.model_path = (model_path or "").strip()

    def _binary(self) -> str | None:
        return shutil.which("piper")

    def status(self) -> dict[str, Any]:
        binary = self._binary()
        model_ok = bool(self.model_path) and Path(self.model_path).expanduser().exists()
        available = bool(binary and model_ok)
        if available:
            reason = ""
        elif not binary:
            reason = "The piper program is not on PATH."
        else:
            reason = "No Piper voice model is configured (set tts.piper_model to a .onnx voice file)."
        return {"engine": "piper", "available": available, "model": self.model_path, "reason": reason}

    def synthesize(self, text: str, rate: float = 1.0) -> bytes | None:
        binary = self._binary()
        if not binary or not self.model_path:
            return None
        model = str(Path(self.model_path).expanduser())
        if not Path(model).exists():
            return None
        length_scale = max(0.5, min(2.0, 1.0 / max(0.5, rate)))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "reply.wav"
            try:
                proc = subprocess.run(
                    [binary, "--model", model, "--output_file", str(out), "--length_scale", f"{length_scale:.2f}"],
                    input=text.encode("utf-8"),
                    capture_output=True,
                    timeout=60,
                )
            except (OSError, subprocess.SubprocessError):
                return None
            if proc.returncode != 0 or not out.exists():
                return None
            return out.read_bytes()
