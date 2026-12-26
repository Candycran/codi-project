"""The Codi agent: routes automation intents, calls the LLM and stores turns."""

from __future__ import annotations

import threading
from typing import Any

from .automation import dispatch
from .config import ConfigStore
from .events import EventBus
from .history import HistoryStore
from .llm import LLMClient, LocalBrain, strip_wake_phrase


class CodiAgent:
    def __init__(
        self,
        config: ConfigStore,
        history: HistoryStore,
        bus: EventBus,
        reminders: Any,
    ) -> None:
        self.config = config
        self.history = history
        self.bus = bus
        self.reminders = reminders
        self.llm = LLMClient(config)
        self.brain = LocalBrain()
        self._lock = threading.Lock()

    def _context(self) -> str:
        active = self.reminders.list() if self.reminders else []
        if not active:
            return "The user has no upcoming reminders."
        parts = [f"{r['text']} — {r['due_label']}" for r in active[:5]]
        return "The user's upcoming reminders: " + "; ".join(parts) + "."

    def handle(self, text: str, mode: str = "text") -> dict[str, Any]:
        phrase = self.config.get("wake_phrase", "hey codi")
        clean = strip_wake_phrase(text, phrase)
        if not clean:
            clean = text.strip()
        if not clean:
            raise ValueError("Empty request")

        ctx = {
            "config": self.config,
            "reminders": self.reminders,
            "history": self.history,
        }
        action = dispatch(clean, ctx)
        source = "automation"
        if action is not None:
            reply = str(action.get("message") or "")
        else:
            ctx["reminders_list"] = self.reminders.list() if self.reminders else []
            quick = self.brain.quick_reply(clean, ctx)
            if quick is not None:
                reply = quick
                source = "local"
            else:
                ctx["llm_status"] = self.llm.status()
                with self._lock:
                    llm_reply = self.llm.reply(clean, self.history.recent_pairs(), self._context())
                if llm_reply:
                    reply = llm_reply
                    source = "llm"
                else:
                    reply = self.brain.reply(clean, ctx)
                    source = "local"

        intent = action.get("intent") if action else "chat"
        turn = self.history.add(clean, reply, mode=mode, intent=intent or "chat", action=action, source=source)
        speak = self.config.should_speak()
        reminders = self.reminders.list() if self.reminders else []
        payload = {"turn": turn, "speak": speak, "reminders": reminders}
        self.bus.publish({"type": "turn", "turn": turn, "speak": speak, "origin": "server"})
        return payload
