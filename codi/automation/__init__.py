"""System automation for Codi.

Each module exposes ``handle(text, ctx) -> dict | None``.
A result looks like::

    {"intent": "apps.open", "ok": True, "message": "...", "detail": {...}}

``dispatch`` tries the modules in order and returns the first match.
"""

from __future__ import annotations

from typing import Any


def result(intent: str, ok: bool, message: str, **detail: Any) -> dict[str, Any]:
    return {"intent": intent, "ok": ok, "message": message, "detail": detail}


# Imported after ``result`` so the modules can do ``from . import result``.
from . import apps, files, reminders, system_settings, web  # noqa: E402


def dispatch(text: str, ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Match automation intents. Returns None when the text is plain chat."""
    config = ctx.get("config")
    if config is not None and not config.get("automation_enabled", True):
        return None
    for module in (reminders, web, system_settings, files, apps):
        try:
            outcome = module.handle(text, ctx)
        except Exception as exc:  # automation must never crash a conversation
            outcome = result(f"{module.__name__.rsplit('.', 1)[-1]}.error", False, f"That action failed: {exc}")
        if outcome is not None:
            return outcome
    return None
