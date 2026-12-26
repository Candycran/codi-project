"""Configuration store for Codi.

Settings live in ``<data_dir>/config.json`` where ``data_dir`` is
``$CODI_DATA_DIR``, ``~/.codi`` or ``./data`` (in that order).
"""

from __future__ import annotations

import json
import os
import re
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

PERSONAS: dict[str, dict[str, float]] = {
    "Acoustic Cyan": {"pitch": 1.04, "rate": 1.05},
    "Midnight Calm": {"pitch": 0.94, "rate": 0.95},
    "Bright Mint": {"pitch": 1.15, "rate": 1.08},
    "Warm Amber": {"pitch": 1.00, "rate": 1.00},
}

DEFAULT_CONFIG: dict[str, Any] = {
    "persona": "Acoustic Cyan",
    "pitch": 1.04,
    "rate": 1.05,
    # Silent, text-only replies until chat history is clicked (see unlock_history).
    "silent_mode": True,
    "history_unlocked": False,
    "auto_read": True,
    "wake_enabled": True,
    "wake_phrase": "hey codi",
    "wake_model_path": "",
    "theme": "dark",
    "automation_enabled": True,
    "open_search_results": False,
    "llm": {
        # auto = Gemini if its key is set, then Groq, then local Ollama.
        # Other values: "gemini", "groq", "ollama" (local only).
        "provider": "auto",
        "enabled": True,
        # Free-tier API keys. GEMINI_API_KEY / GROQ_API_KEY env vars also work.
        "gemini_api_key": "",
        "groq_api_key": "",
        "gemini_model": "gemini-2.5-flash",
        "groq_model": "llama-3.1-8b-instant",
        # Offline fallback through local Ollama when no cloud key is set or a cloud call fails.
        "fallback_model": "llama3.2:3b",
        "host": os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"),
        "timeout": 60,
    },
    "stt": {"engine": "auto", "model": "base", "language": "en"},
    "tts": {"engine": "auto", "piper_model": ""},
}

_NESTED = ("llm", "stt", "tts")
_BOOLS = (
    "silent_mode",
    "history_unlocked",
    "auto_read",
    "wake_enabled",
    "automation_enabled",
    "open_search_results",
)

_lock = threading.RLock()
_data_dir: Path | None = None


def get_data_dir() -> Path:
    """Return the writable folder Codi uses for settings, history and reminders."""
    global _data_dir
    if _data_dir is not None:
        return _data_dir
    candidates: list[Path] = []
    env_dir = os.environ.get("CODI_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir).expanduser())
    candidates.append(Path.home() / ".codi")
    candidates.append(Path(__file__).resolve().parent.parent / "data")
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            _data_dir = candidate
            return candidate
        except OSError:
            continue
    raise RuntimeError("Codi cannot find a writable data folder.")


def _merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in patch.items():
        if key in _NESTED and isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def _validate(cfg: dict[str, Any], patch: dict[str, Any]) -> None:
    if "persona" in patch and cfg.get("persona") in PERSONAS:
        persona = PERSONAS[cfg["persona"]]
        if "pitch" not in patch:
            cfg["pitch"] = persona["pitch"]
        if "rate" not in patch:
            cfg["rate"] = persona["rate"]
    try:
        cfg["rate"] = round(min(2.0, max(0.5, float(cfg.get("rate", 1.05)))), 2)
    except (TypeError, ValueError):
        cfg["rate"] = 1.05
    try:
        cfg["pitch"] = round(min(2.0, max(0.5, float(cfg.get("pitch", 1.04)))), 2)
    except (TypeError, ValueError):
        cfg["pitch"] = 1.04
    for key in _BOOLS:
        cfg[key] = bool(cfg.get(key))
    llm = cfg.get("llm")
    if isinstance(llm, dict):
        provider = str(llm.get("provider") or "auto").strip().lower()
        if provider not in ("auto", "gemini", "groq", "ollama"):
            provider = "auto"
        llm["provider"] = provider
        for key in ("gemini_api_key", "groq_api_key"):
            llm[key] = str(llm.get(key) or "").strip()
        llm["gemini_model"] = str(llm.get("gemini_model") or "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        llm["groq_model"] = str(llm.get("groq_model") or "llama-3.1-8b-instant").strip() or "llama-3.1-8b-instant"
        llm["fallback_model"] = str(llm.get("fallback_model") or "llama3.2:3b").strip() or "llama3.2:3b"
        host = str(llm.get("host") or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")).strip().rstrip("/")
        try:
            parts = urlsplit(host)
            host_ok = (
                parts.scheme in ("http", "https")
                and bool(parts.netloc)
                and not (parts.username or parts.password)
                and not parts.query
                and not parts.fragment
                and not any(ch.isspace() for ch in host)
            )
        except ValueError:
            host_ok = False
        llm["host"] = host if host_ok else "http://127.0.0.1:11434"
        # Remove fields from older Ollama-cloud configs and read-only flags.
        llm.pop("model", None)
        llm.pop("gemini_key_set", None)
        llm.pop("groq_key_set", None)
        try:
            llm["timeout"] = round(min(300.0, max(5.0, float(llm.get("timeout", 60)))), 1)
        except (TypeError, ValueError):
            llm["timeout"] = 60
    phrase = str(cfg.get("wake_phrase") or "hey codi")
    phrase = re.sub(r"[\x00-\x1f\x7f]", " ", phrase)
    phrase = re.sub(r"\s+", " ", phrase).strip().lower()
    cfg["wake_phrase"] = phrase[:60].strip() or "hey codi"
    if cfg.get("theme") not in ("dark", "light"):
        cfg["theme"] = "dark"


class ConfigStore:
    """Thread-safe JSON configuration with deep-merged updates."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (get_data_dir() / "config.json")
        self._config = deepcopy(DEFAULT_CONFIG)
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        raw_llm = raw.get("llm") if isinstance(raw.get("llm"), dict) else {}
        with _lock:
            self._config = _merge(deepcopy(DEFAULT_CONFIG), raw)
            if raw_llm:
                llm_cfg = self._config["llm"]
                # Earlier builds used the Ollama-cloud provider. Switch to auto (free cloud APIs).
                if str(raw_llm.get("provider") or "").lower() == "ollama":
                    llm_cfg["provider"] = "auto"
                old_model = str(raw_llm.get("model") or "").strip()
                # Keep a local model from older configs as the offline fallback.
                if old_model and not old_model.lower().endswith((":cloud", "-cloud")):
                    if "fallback_model" not in raw_llm:
                        llm_cfg["fallback_model"] = old_model
                if float(raw_llm.get("timeout", 0) or 0) == 15:
                    llm_cfg["timeout"] = DEFAULT_CONFIG["llm"]["timeout"]
            _validate(self._config, {})
            self._save()

    def _save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._config, indent=2), encoding="utf-8")
            # The config may hold API keys: keep it readable only by the current user.
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            tmp.replace(self.path)
        except OSError:
            pass

    def snapshot(self) -> dict[str, Any]:
        with _lock:
            return deepcopy(self._config)

    def public_snapshot(self) -> dict[str, Any]:
        """Config safe to send to the UI: API keys are removed and only set flags remain."""
        with _lock:
            cfg = deepcopy(self._config)
        llm = cfg.get("llm")
        if isinstance(llm, dict):
            gemini = str(llm.pop("gemini_api_key", "") or "").strip()
            groq = str(llm.pop("groq_api_key", "") or "").strip()
            llm["gemini_key_set"] = bool(gemini or os.environ.get("GEMINI_API_KEY", "").strip())
            llm["groq_key_set"] = bool(groq or os.environ.get("GROQ_API_KEY", "").strip())
        return cfg

    def get(self, key: str, default: Any = None) -> Any:
        with _lock:
            return deepcopy(self._config.get(key, default))

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        clean = {k: v for k, v in patch.items() if k in DEFAULT_CONFIG}
        with _lock:
            self._config = _merge(self._config, clean)
            _validate(self._config, clean)
            self._save()
            return deepcopy(self._config)

    def unlock_history(self) -> dict[str, Any]:
        """Chat history was clicked: leave silent mode and allow spoken replies."""
        with _lock:
            self._config["history_unlocked"] = True
            self._config["silent_mode"] = False
            self._save()
            return deepcopy(self._config)

    def should_speak(self) -> bool:
        with _lock:
            return (not self._config["silent_mode"]) and bool(self._config["auto_read"])
