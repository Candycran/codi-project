"""Language model layer: free cloud APIs (Gemini, Groq) with local Ollama fallback, plus an offline rule brain."""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from .config import ConfigStore

SPACE_FACTS = [
    "A single day on Venus is longer than an entire Venusian year because it rotates so slowly.",
    "Neutron stars can spin more than 600 times per second.",
    "Jupiter has the shortest day of any planet: about 10 hours.",
    "The footprints on the Moon will stay for millions of years because there is no wind.",
    "Saturn would float in water, because its average density is lower than water.",
    "Light from the Sun takes about 8 minutes and 20 seconds to reach Earth.",
]

JOKES = [
    "Why did the computer go to the doctor? It had a virus.",
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I asked the calendar for a date. It said it was booked.",
]

HELP_TEXT = (
    "I can open and close apps, open files and folders, write notes, read files, search your files, "
    "change volume, brightness, Wi-Fi and Bluetooth, lock or sleep the PC, search the web, open websites, "
    "and set reminders or timers. Say Hey Codi at any time, or type a request below."
)


def strip_wake_phrase(text: str, phrase: str = "hey codi") -> str:
    clean = text.strip()
    for variant in {phrase, "hey codi", "hey cody", "hi codi", "ok codi", "okay codi"}:
        pattern = r"^\s*" + re.escape(variant) + r"(?=$|[\s,!:.;?-])[\s,!:.-]*"
        new = re.sub(pattern, "", clean, flags=re.I)
        if new != clean:
            clean = new
            break
    return clean.strip()


DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_FALLBACK = "llama3.2:3b"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _env_key(name: str) -> str:
    return os.environ.get(name, "").strip()


class LLMClient:
    """Minimal HTTP client with no extra dependency.

    Main brain: a free cloud API (Google Gemini or Groq, selected with the API keys
    in Settings or GEMINI_API_KEY / GROQ_API_KEY). Ollama (llama3.2:3b) is the
    automatic offline fallback when no cloud key is set or a cloud call fails.
    """

    def __init__(self, config: ConfigStore) -> None:
        self.config = config
        self.last_model: str | None = None
        self.last_provider: str | None = None
        self.last_error: str | None = None

    def _settings(self) -> dict[str, Any]:
        return self.config.get("llm", {}) or {}

    @staticmethod
    def _host(cfg: dict[str, Any]) -> str:
        return str(cfg.get("host") or DEFAULT_HOST).rstrip("/")

    @staticmethod
    def _keys(cfg: dict[str, Any]) -> tuple[str, str]:
        gemini = str(cfg.get("gemini_api_key") or "").strip() or _env_key("GEMINI_API_KEY")
        groq = str(cfg.get("groq_api_key") or "").strip() or _env_key("GROQ_API_KEY")
        return gemini, groq

    def _cloud_order(self, cfg: dict[str, Any]) -> list[tuple[str, str, str]]:
        gemini_key, groq_key = self._keys(cfg)
        provider = str(cfg.get("provider") or "auto").lower()
        order: list[tuple[str, str, str]] = []
        if provider in ("auto", "gemini") and gemini_key:
            model = str(cfg.get("gemini_model") or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
            order.append(("gemini", gemini_key, model))
        if provider in ("auto", "groq") and groq_key:
            model = str(cfg.get("groq_model") or DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL
            order.append(("groq", groq_key, model))
        return order

    @staticmethod
    def _has_local(names: list[str], model: str) -> bool:
        if not model:
            return False
        base = model.split(":")[0]
        for name in names:
            if name == model or name == f"{model}:latest":
                return True
            if name == f"{base}:latest" and ":" not in model:
                return True
        return False

    _probe_cache: dict[str, tuple[float, bool, list[str]]] = {}
    _probe_lock = threading.Lock()
    _probe_ttl = 5.0

    @staticmethod
    def _probe_local(host: str, timeout: float = 1.5) -> tuple[bool, list[str]]:
        now = time.monotonic()
        with LLMClient._probe_lock:
            cached = LLMClient._probe_cache.get(host)
            if cached and now - cached[0] < LLMClient._probe_ttl:
                return cached[1], list(cached[2])
        try:
            with urllib.request.urlopen(f"{host}/api/tags", timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            names = [str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)]
            reachable = True
        except Exception:
            names = []
            reachable = False
        with LLMClient._probe_lock:
            LLMClient._probe_cache[host] = (now, reachable, names)
        return reachable, list(names)

    def status(self) -> dict[str, Any]:
        cfg = self._settings()
        host = self._host(cfg)
        fallback = str(cfg.get("fallback_model") or DEFAULT_FALLBACK).strip() or DEFAULT_FALLBACK
        provider = str(cfg.get("provider") or "auto").lower()
        base = {
            "provider": provider,
            "preferred_model": "",
            "model": "",
            "fallback_model": fallback,
            "host": host,
        }
        if not cfg.get("enabled", True):
            return {
                **base,
                "model": fallback,
                "engine": "local-fallback",
                "cloud": False,
                "available": False,
                "reason": "The language model is disabled in settings.",
            }

        reachable, names = self._probe_local(host)
        local_ready = reachable and self._has_local(names, fallback)
        cloud = self._cloud_order(cfg)
        if cloud:
            cloud_provider, _key, cloud_model = cloud[0]
            reason = ""
            if not reachable:
                reason = f"Local fallback is off because Ollama is not reachable at {host}. Start it with: ollama serve"
            elif not local_ready:
                reason = f"Local fallback {fallback} is not pulled. Run: ollama pull {fallback}"
            if self.last_error:
                reason = (reason + " " if reason else "") + (
                    f"The last cloud request failed ({self.last_error}). Codi will use the local fallback."
                )
            return {
                **base,
                "preferred_model": cloud_model,
                "model": cloud_model,
                "engine": cloud_provider,
                "cloud": True,
                "available": True,
                "models": names,
                "reason": reason,
            }

        if local_ready:
            return {
                **base,
                "preferred_model": fallback,
                "model": fallback,
                "engine": "ollama",
                "cloud": False,
                "available": True,
                "models": names,
                "reason": "",
            }

        reason = (
            "No cloud API key is set. Add a free Gemini or Groq API key in Settings "
            "(or set GEMINI_API_KEY / GROQ_API_KEY)."
        )
        if not reachable:
            reason += f" Local fallback needs Ollama at {host}. Start it with: ollama serve"
        else:
            reason += f" Local fallback model {fallback} is not pulled. Run: ollama pull {fallback}"
        return {
            **base,
            "model": fallback,
            "engine": "local-fallback",
            "cloud": False,
            "available": False,
            "models": names,
            "reason": reason,
        }

    def _gemini_chat(self, key: str, model: str, system: str, messages: list[dict[str, str]], timeout: float) -> str | None:
        contents = []
        for msg in messages:
            role = msg.get("role")
            if role == "system":
                continue
            contents.append(
                {
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": str(msg.get("content") or "")}],
                }
            )
        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.5, "maxOutputTokens": 220},
            }
        ).encode("utf-8")
        url = GEMINI_URL.format(model=urllib.parse.quote(model, safe=""))
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            candidates = data.get("candidates") or []
            content_obj = (candidates[0] or {}).get("content") if candidates else {}
            parts = (content_obj or {}).get("parts") or []
            content = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
            if content:
                self.last_error = None
                return content
            self.last_error = "Gemini returned an empty answer"
            return None
        except Exception as exc:
            self.last_error = f"Gemini request failed ({getattr(exc, 'code', '') or type(exc).__name__})"
            return None

    def _groq_chat(self, key: str, model: str, messages: list[dict[str, str]], timeout: float) -> str | None:
        body = json.dumps(
            {"model": model, "messages": messages, "temperature": 0.5, "max_tokens": 220, "stream": False}
        ).encode("utf-8")
        req = urllib.request.Request(
            GROQ_URL,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            choices = data.get("choices") or []
            message = (choices[0] or {}).get("message") if choices else {}
            content = str((message or {}).get("content") or "").strip()
            if content:
                self.last_error = None
                return content
            self.last_error = "Groq returned an empty answer"
            return None
        except Exception as exc:
            self.last_error = f"Groq request failed ({getattr(exc, 'code', '') or type(exc).__name__})"
            return None

    @staticmethod
    def _ollama_chat(host: str, model: str, messages: list[dict[str, str]], timeout: float) -> str | None:
        body = json.dumps(
            {"model": model, "messages": messages, "stream": False, "options": {"temperature": 0.5, "num_predict": 220}}
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{host}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            content = str((data.get("message") or {}).get("content") or "").strip()
            return content or None
        except Exception:
            return None

    def reply(self, text: str, history: list[dict[str, str]] | None = None, context: str = "") -> str | None:
        cfg = self._settings()
        if not cfg.get("enabled", True):
            return None
        host = self._host(cfg)
        fallback = str(cfg.get("fallback_model") or DEFAULT_FALLBACK).strip() or DEFAULT_FALLBACK
        system = (
            "You are Codi, a friendly, concise voice assistant that runs on the user's computer. "
            "Reply in one to three short sentences that sound natural when spoken. Do not use markdown lists. "
            "If you are unsure, say so briefly. "
            f"Current local time: {datetime.now().strftime('%A, %B %d, %Y, %I:%M %p').lstrip('0')}."
        )
        if context:
            system += " " + context
        messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        messages.extend(history or [])
        messages.append({"role": "user", "content": text})
        try:
            timeout = min(300.0, max(5.0, float(cfg.get("timeout", 60))))
        except (TypeError, ValueError):
            timeout = 60.0

        self.last_model = None
        self.last_provider = None
        self.last_error = None
        for provider, key, model in self._cloud_order(cfg):
            if provider == "gemini":
                content = self._gemini_chat(key, model, system, messages, timeout)
            else:
                content = self._groq_chat(key, model, messages, timeout)
            if content:
                self.last_provider = provider
                self.last_model = model
                return content

        content = self._ollama_chat(host, fallback, messages, timeout)
        if content:
            self.last_provider = "ollama"
            self.last_model = fallback
            return content
        return None


# Backwards-compatible name for older imports.
OllamaClient = LLMClient


class LocalBrain:
    """Offline rule-based answers. Used when no language model is reachable."""

    def quick_reply(self, text: str, ctx: dict[str, Any]) -> str | None:
        """Instant answers for simple requests. These skip the model, so they work offline."""
        lower = " ".join(text.strip().lower().split()).rstrip(".!? ")
        now = datetime.now()
        if re.fullmatch(r"(?:hi|hello|hiya|hey|good\s+(?:morning|afternoon|evening))", lower):
            return f"Hi! It is {now.strftime('%I:%M %p').lstrip('0')}. What can I help you with?"
        if re.fullmatch(
            r"(?:what(?:'s| is) the time|what time is it|current time|tell me the time)(?: now| please)?", lower
        ):
            return f"It is {now.strftime('%I:%M %p').lstrip('0')}."
        if re.fullmatch(
            r"(?:what(?:'s| is) the date|what(?:'s| is) the date today|today'?s date|what day is it|what day is today)(?: today| now| please)?",
            lower,
        ):
            return f"Today is {now.strftime('%A, %B %d, %Y').replace(' 0', ' ')}."
        if re.fullmatch(r"(?:brief my day|brief me|my day|my schedule|what do i have today)(?: please)?", lower):
            reminders = ctx.get("reminders_list") or []
            upcoming = [r for r in reminders if not r.get("fired")]
            clock = now.strftime("%I:%M %p").lstrip("0")
            if upcoming:
                parts = [f"{r['text']} — {r['due_label']}" for r in upcoming[:5]]
                return f"Good {self._part_of_day(now)}, it is {clock}. Upcoming: " + "; ".join(parts) + ". I can add more reminders any time."
            return f"Good {self._part_of_day(now)}, it is {clock}. You have no reminders queued. Tell me to remind you about anything."
        if re.fullmatch(r"(?:what can you do|help|commands|capabilities|what are your commands)(?: please)?", lower):
            return HELP_TEXT
        if re.fullmatch(r"(?:thanks|thank you|thank you so much|thanks a lot|cheers)", lower):
            return "You are welcome."
        if re.fullmatch(r"(?:how are you|how are you doing|how's it going)", lower):
            return "I am running well, right here on your computer. What can I do for you?"
        return None

    def reply(self, text: str, ctx: dict[str, Any]) -> str:
        clean = text.strip()
        lower = clean.lower().rstrip(".!?")

        quick = self.quick_reply(clean, ctx)
        if quick is not None:
            return quick
        if re.search(r"\b(space fact|fact about space|tell me a fact)\b", lower):
            return random.choice(SPACE_FACTS)
        if re.search(r"\b(joke|make me laugh)\b", lower):
            return random.choice(JOKES)

        result = ctx.get("last_action")
        if result and result.get("ok"):
            return str(result.get("message"))

        llm = ctx.get("llm_status") or {}
        reason = llm.get("reason") or "No language model is running."
        return (
            f'I heard "{clean}". I do not have a language model running right now, so I can only handle direct commands. '
            f"{reason} You can also ask me to open apps, manage files, change settings, search the web, or set reminders."
        )

    @staticmethod
    def _part_of_day(now: datetime) -> str:
        hour = now.hour
        if hour < 12:
            return "morning"
        if hour < 18:
            return "afternoon"
        return "evening"
