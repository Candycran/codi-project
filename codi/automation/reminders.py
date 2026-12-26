"""Reminders and timers with persistence, desktop notifications and event push."""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from ..config import get_data_dir
from . import result

SYSTEM = platform.system()

_UNIT_SECONDS = {
    "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1,
    "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60,
    "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
    "d": 86400, "day": 86400, "days": 86400,
}


def _applescript_string(value: str) -> str:
    """Quote text as a safe AppleScript string literal."""
    clean = re.sub(r"[\x00-\x1f]", " ", str(value or ""))
    clean = clean.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + clean + '"'


def _powershell_string(value: str) -> str:
    """Quote text as a safe single-quoted PowerShell string (no interpolation)."""
    clean = re.sub(r"[\x00-\x1f]", " ", str(value or ""))
    return "'" + clean.replace("'", "''") + "'"


def notify(title: str, message: str) -> None:
    """Best-effort native desktop notification."""
    try:
        if SYSTEM == "Linux" and shutil.which("notify-send"):
            subprocess.Popen(["notify-send", title, message], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif SYSTEM == "Darwin":
            script = (
                f"display notification {_applescript_string(message)} "
                f"with title {_applescript_string(title)}"
            )
            subprocess.Popen(["osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif SYSTEM == "Windows":
            ps = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
                "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
                f"$t.GetElementsByTagName('text')[0].AppendChild($t.CreateTextNode({_powershell_string(title)})) > $null;"
                f"$t.GetElementsByTagName('text')[1].AppendChild($t.CreateTextNode({_powershell_string(message)})) > $null;"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Codi').Show([Windows.UI.Notifications.ToastNotification]::new($t));"
            )
            subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def parse_when(text: str, now: datetime | None = None) -> tuple[str, datetime] | None:
    """Extract a due time from phrases like 'in 10 minutes' or 'at 5 pm'."""
    now = now or datetime.now()
    clean = text.strip()
    lower = clean.lower()

    m = re.search(r"\bin\s+half\s+(?:an?\s+)?hour\b", lower)
    if m:
        due = now + timedelta(minutes=30)
        return (clean[: m.start()] + " " + clean[m.end():]).strip(), due

    m = re.search(r"\bin\s+(?:an?|one)\s+(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d)\b", lower)
    if m:
        due = now + timedelta(seconds=_UNIT_SECONDS[m.group(1)])
        return (clean[: m.start()] + " " + clean[m.end():]).strip(), due

    m = re.search(r"\bin\s+(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d)\b", lower)
    if m:
        amount = float(m.group(1))
        unit = _UNIT_SECONDS[m.group(2)]
        due = now + timedelta(seconds=amount * unit)
        return (clean[: m.start()] + " " + clean[m.end():]).strip(), due

    # Bare durations such as "set a timer for 5 minutes" or "timer 90 seconds".
    m = re.search(r"\bfor\s+half\s+(?:an?\s+)?hour\b", lower)
    if m:
        due = now + timedelta(minutes=30)
        return (clean[: m.start()] + " " + clean[m.end():]).strip(), due

    m = re.search(r"(?:\bfor\s+)?(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d)\b", lower)
    if m:
        amount = float(m.group(1))
        unit = _UNIT_SECONDS[m.group(2)]
        due = now + timedelta(seconds=amount * unit)
        return (clean[: m.start()] + " " + clean[m.end():]).strip(), due

    m = re.search(r"\b(?:at|by)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\b", lower)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        suffix = (m.group(3) or "").replace(".", "")
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        if suffix == "pm" and hour < 12:
            hour += 12
        elif suffix == "am" and hour == 12:
            hour = 0
        elif not suffix and 1 <= hour <= 7:
            hour += 12  # "at 3" usually means 3 PM
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        date_text = lower
        if "tomorrow" in date_text:
            due += timedelta(days=1)
        elif due <= now:
            due += timedelta(days=1)
        task = (clean[: m.start()] + " " + clean[m.end():]).strip()
        task = re.sub(r"\b(today|tomorrow|tonight)\b", "", task, flags=re.I).strip()
        return task, due

    m = re.search(r"\b(?:at\s+)?(noon|midnight)\b", lower)
    if m:
        hour = 12 if m.group(1) == "noon" else 0
        due = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if due <= now:
            due += timedelta(days=1)
        task = (clean[: m.start()] + " " + clean[m.end():]).strip()
        return task, due
    return None


def _clean_task(task: str) -> str:
    task = re.sub(r"^(?:to|that|about|for)\s+", "", task.strip(), flags=re.I)
    task = re.sub(r"\b(?:please|ok(?:ay)?)\b", "", task, flags=re.I)
    task = re.sub(r"\s+", " ", task).strip(" ,.!?")
    return task


def _format_due(due: datetime) -> str:
    today = datetime.now().date()
    diff = (due.date() - today).days
    label = "today" if diff == 0 else "tomorrow" if diff == 1 else due.strftime("%A, %b %d")
    return f"{label} at {due.strftime('%I:%M %p').lstrip('0')}"


class ReminderStore:
    def __init__(self, bus: Any, path: Path | None = None) -> None:
        self.path = path or (get_data_dir() / "reminders.json")
        self.bus = bus
        self._lock = threading.RLock()
        self._items: list[dict[str, Any]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = []
        if isinstance(data, list):
            self._items = [r for r in data if isinstance(r, dict) and "due" in r]

    def _save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._items, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def add(self, text: str, due: datetime) -> dict[str, Any]:
        item = {
            "id": uuid.uuid4().hex[:10],
            "text": text,
            "due": due.timestamp(),
            "due_label": _format_due(due),
            "created": time.time(),
            "fired": False,
        }
        with self._lock:
            self._items.append(item)
            self._save()
        return item

    def list(self, include_fired: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(r) for r in self._items if include_fired or not r.get("fired")]
        return sorted(items, key=lambda r: r["due"])

    def cancel(self, ref: str) -> dict[str, Any] | None:
        ref = (ref or "").strip().lower()
        with self._lock:
            for item in self._items:
                if item.get("fired"):
                    continue
                if item["id"].lower() == ref or ref in item["text"].lower():
                    item["fired"] = True
                    item["cancelled"] = True
                    self._save()
                    return dict(item)
        return None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="codi-reminders", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(0.5):
            now = time.time()
            fired: list[dict[str, Any]] = []
            with self._lock:
                changed = False
                for item in self._items:
                    if not item.get("fired") and item["due"] <= now:
                        item["fired"] = True
                        item["fired_at"] = now
                        changed = True
                        fired.append(dict(item))
                if changed:
                    self._save()
            for item in fired:
                message = f"Reminder: {item['text']}" if item.get("text") else "Your timer is done."
                notify("Codi", message)
                if self.bus is not None:
                    self.bus.publish({"type": "reminder_fired", "reminder": item, "message": message})


def extract_task(task: str, is_timer: bool) -> str:
    """Turn the remaining words into a clean reminder or timer label."""
    if is_timer:
        task = _clean_task(re.sub(r"^(?:set\s+)?(?:a\s+)?(?:timer|countdown)\s*", "", task, flags=re.I))
        if not task or task.lower() in ("for", "of"):
            task = "Timer"
    else:
        task = re.sub(
            r"^(?:remind\s+me|set\s+(?:a\s+)?reminder(?:\s+(?:to|that|about|for))?|reminder|"
            r"add\s+(?:a\s+)?reminder(?:\s+(?:to|that|about|for))?|wake\s+me\s+up(?:\s+to)?)\s*",
            "",
            task,
            flags=re.I,
        )
        task = _clean_task(task)
        if not task:
            task = "Reminder"
    return task


def _store(ctx: dict[str, Any]) -> ReminderStore:
    return ctx["reminders"]


def handle(text: str, ctx: dict[str, Any]) -> dict[str, Any] | None:
    clean = text.strip().rstrip(".!?")
    lower = clean.lower()
    store: ReminderStore = _store(ctx)

    if re.match(r"^(?:list|show|what(?:'s| are)?|check)\s+(?:my\s+|the\s+)?(?:reminders?|timers?|alarms?)\b", lower):
        items = store.list()
        if not items:
            return result("reminders.list", True, "You have no upcoming reminders.", reminders=[])
        parts = [f"{r['text'] or 'Timer'} — {r['due_label']}" for r in items[:6]]
        return result("reminders.list", True, f"You have {len(items)} upcoming: " + "; ".join(parts) + ".", reminders=items)

    m = re.match(r"^(?:cancel|delete|remove|stop)\s+(?:the\s+)?(?:reminder|timer|alarm)\s*(?:for\s+|about\s+|called\s+)?(.*)$", lower)
    if m:
        items = store.list()
        if not items:
            return result("reminders.cancel", False, "You have no reminders to cancel.", reminders=[])
        ref = m.group(1).strip()
        target = None
        if ref:
            target = store.cancel(ref)
        else:
            for item in items:
                if item["text"].strip().lower() in ("timer", "reminder"):
                    target = store.cancel(item["id"])
                    break
        if target is None:
            hint = f"I could not find a reminder matching {ref}." if ref else "Tell me which reminder to cancel, or say 'list reminders'."
            return result("reminders.cancel", False, hint, reminders=store.list())
        label = target["text"] or "Timer"
        return result("reminders.cancel", True, f"Cancelled the reminder {label}.", reminders=store.list())

    is_timer = bool(re.match(r"^(?:set\s+)?(?:a\s+)?(?:timer|countdown)\b", lower))
    is_reminder = bool(re.match(r"^(?:remind\s+me|set\s+(?:a\s+)?reminder|reminder\b|add\s+(?:a\s+)?reminder|wake\s+me)\b", lower))
    if not (is_timer or is_reminder):
        return None

    parsed = parse_when(clean)
    if parsed is None:
        return result("reminders.add", False, "Tell me when, for example: remind me in 10 minutes, or at 5 PM.", reminders=store.list())
    task, due = parsed
    task = extract_task(task, is_timer)
    item = store.add(task, due)
    message = f"Okay, I will remind you to {task} {item['due_label']}." if not is_timer else f"Timer set for {item['due_label']}."
    if is_timer and task != "Timer":
        message = f"Timer set for {task} at {item['due_label']}."
    return result("reminders.add", True, message, reminder=item, reminders=store.list())
