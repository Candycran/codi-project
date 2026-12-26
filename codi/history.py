"""Persistent voice and text transcript history."""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .config import get_data_dir

MAX_TURNS = 300


def _now_label(ts: float) -> str:
    when = datetime.fromtimestamp(ts)
    clock = when.strftime("%I:%M %p").lstrip("0")
    diff = (datetime.now().date() - when.date()).days
    if diff == 0:
        return f"Today, {clock}"
    if diff == 1:
        return f"Yesterday, {clock}"
    return f"{when.strftime('%b %d, %Y')}, {clock}"


def estimate_duration(text: str) -> int:
    words = max(1, len(text.split()))
    return max(2, min(90, round(words / 2.6)))


class HistoryStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (get_data_dir() / "history.json")
        self._lock = threading.RLock()
        self._turns: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = []
        if isinstance(data, list):
            turns = [t for t in data if isinstance(t, dict)][-MAX_TURNS:]
            for turn in turns:
                ts = turn.get("ts")
                if isinstance(ts, (int, float)):
                    turn["time_label"] = _now_label(ts)
            self._turns = turns

    def _save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._turns, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def add(
        self,
        user: str,
        reply: str,
        *,
        mode: str = "text",
        intent: str = "chat",
        action: dict[str, Any] | None = None,
        source: str = "local",
    ) -> dict[str, Any]:
        ts = time.time()
        turn = {
            "id": uuid.uuid4().hex[:12],
            "ts": ts,
            "time_label": _now_label(ts),
            "mode": "voice" if mode == "voice" else "text",
            "user": user,
            "reply": reply,
            "intent": intent,
            "action": action,
            "source": source,
            "duration": estimate_duration(reply),
        }
        with self._lock:
            self._turns.append(turn)
            self._turns = self._turns[-MAX_TURNS:]
            self._save()
        return turn

    def all(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(t) for t in self._turns]

    def recent_pairs(self, limit: int = 6) -> list[dict[str, str]]:
        with self._lock:
            turns = self._turns[-limit:]
        pairs: list[dict[str, str]] = []
        for t in turns:
            pairs.append({"role": "user", "content": str(t.get("user", ""))})
            pairs.append({"role": "assistant", "content": str(t.get("reply", ""))})
        return pairs

    def clear(self) -> None:
        with self._lock:
            self._turns = []
            self._save()
