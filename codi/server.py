"""FastAPI server: serves the Codi UI and exposes chat, history, settings and voice APIs."""

from __future__ import annotations

import asyncio
import json
import os
import math
import platform
import re
import socket
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__
from .agent import CodiAgent
from .automation.reminders import ReminderStore
from .config import ConfigStore, PERSONAS
from .events import EventBus
from .history import HistoryStore
from .speech.stt import WhisperSTT
from .speech.tts import PiperTTS
from .speech.wake import WakeWordListener

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"

# Only loopback hosts are trusted by default. Extra hosts/origins must be set explicitly
# (for example when Codi runs behind a trusted HTTPS tunnel or proxy).
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _extra_list(env_name: str) -> set[str]:
    raw = os.environ.get(env_name, "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


MAX_JSON_BODY = 256 * 1024
MAX_AUDIO_BODY = 10 * 1024 * 1024

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data: blob:; "
        "connect-src 'self' ws: wss: https://cdn.tailwindcss.com https://fonts.googleapis.com https://fonts.gstatic.com; "
        "worker-src 'self'; "
        "manifest-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "object-src 'none'"
    ),
}


def _secure_response(response: Any) -> Any:
    """Add security headers to every response, including early errors."""
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    try:
        del response.headers["Access-Control-Allow-Origin"]
    except KeyError:
        pass
    return response


class BodyError(Exception):
    """Raised when a request body is too large, malformed or has the wrong type."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


async def _read_body_limited(request: Request, limit: int) -> bytes:
    """Read a request body and stop as soon as it passes the byte limit."""
    length = request.headers.get("content-length")
    if length is not None:
        try:
            if int(length) > limit:
                raise BodyError("Request is too large.", 413)
        except ValueError as exc:
            raise BodyError("Invalid Content-Length.", 400) from exc
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise BodyError("Request is too large.", 413)
        chunks.append(chunk)
    return b"".join(chunks)


async def _json_body(request: Request, limit: int = MAX_JSON_BODY) -> Any:
    """Parse a JSON body with a size limit and an application/json content type."""
    content_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if content_type and content_type != "application/json" and not content_type.endswith("+json"):
        raise BodyError("Content-Type must be application/json.", 415)
    raw = await _read_body_limited(request, limit)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise BodyError("Invalid JSON.", 400) from exc


def _split_host(host_header: str) -> tuple[str, str]:
    """Return (hostname, host:port) from a valid Host header, lowercased."""
    value = (host_header or "").strip().lower()
    if not value or len(value) > 255:
        return "", value
    if any(ch.isspace() or ch in "/\\@,;\"'<>" for ch in value):
        return "", value
    if value.startswith("["):
        end = value.find("]")
        if end <= 1:
            return "", value
        hostname = value[1:end]
        rest = value[end + 1 :]
        if rest and (not rest.startswith(":") or not rest[1:].isdigit()):
            return "", value
        if not all(ch in "0123456789abcdef:" for ch in hostname):
            return "", value
        return hostname, value
    if ":" in value:
        # Unbracketed IPv6 and extra colons are not valid here. The port must be digits,
        # so a value like 127.0.0.1:3000.evil.example cannot pass as loopback.
        if value.count(":") != 1:
            return "", value
        hostname, port = value.rsplit(":", 1)
        if not hostname or not port.isdigit():
            return "", value
        if not all(ch.isalnum() or ch in ".-_" for ch in hostname):
            return "", value
        return hostname, value
    if not all(ch.isalnum() or ch in ".-_" for ch in value):
        return "", value
    return value, value


def _allowed_host(host_header: str) -> bool:
    hostname, full = _split_host(host_header)
    if not hostname:
        return False
    if hostname in _LOOPBACK_HOSTS or full in _LOOPBACK_HOSTS:
        return True
    return hostname in _extra_list("CODI_ALLOWED_HOSTS") or full in _extra_list("CODI_ALLOWED_HOSTS")


def _allowed_origin(origin: str, host_header: str) -> bool:
    """Allow same-origin requests and explicitly listed origins only."""
    value = (origin or "").strip()
    if not value:
        return True
    if any(ch.isspace() for ch in value):
        return False
    if value.lower() in _extra_list("CODI_ALLOWED_ORIGINS"):
        return True
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    if parts.path not in ("", "/") or parts.query or parts.fragment or parts.username or parts.password:
        return False
    hostname, full = _split_host(host_header)
    if not hostname:
        return False
    return parts.netloc.lower() == full


def _request_allowed(headers: Any, method: str = "GET") -> bool:
    method = (method or "GET").upper()
    host = headers.get("host", "")
    if not _allowed_host(host):
        return False
    origin = headers.get("origin", "")
    if origin and not _allowed_origin(origin, host):
        return False
    if headers.get("sec-fetch-site", "").strip().lower() == "cross-site":
        # Browsers mark iframes and cross-site pages as cross-site. Reject that by
        # default on loopback, and allow it only through an operator-trusted proxy host.
        hostname, full = _split_host(host)
        extras = _extra_list("CODI_ALLOWED_HOSTS")
        if hostname in _LOOPBACK_HOSTS or full in _LOOPBACK_HOSTS:
            return False
        if hostname not in extras and full not in extras:
            return False
        # Cross-site state changes also need an explicitly allowed Origin. GET/HEAD
        # stay allowed so an embedded preview iframe can load the page.
        if method not in ("GET", "HEAD", "OPTIONS"):
            if not origin or origin.strip().lower() not in _extra_list("CODI_ALLOWED_ORIGINS"):
                return False
    return True


class CodiRuntime:
    def __init__(self) -> None:
        self.config = ConfigStore()
        self.bus = EventBus()
        self.history = HistoryStore()
        self.reminders = ReminderStore(self.bus)
        self.agent = CodiAgent(self.config, self.history, self.bus, self.reminders)
        stt_cfg = self.config.get("stt", {})
        tts_cfg = self.config.get("tts", {})
        self.stt = WhisperSTT(stt_cfg.get("model", "base"), stt_cfg.get("language", "en"))
        self.tts = PiperTTS(tts_cfg.get("piper_model", ""))
        self.wake = WakeWordListener(
            self.bus, self.stt, phrase=self.config.get("wake_phrase", "hey codi"), model_path=self.config.get("wake_model_path", "")
        )

    def capabilities(self) -> dict[str, Any]:
        return {
            "llm": self.agent.llm.status(),
            "stt": self.stt.status(),
            "tts": self.tts.status(),
            "wake": self.wake.status(),
            "browser": {
                "speech_recognition": "Web Speech API (browser) is used when no local STT server is available",
                "speech_synthesis": "Web Speech API (browser) is used when Piper is not configured",
            },
        }

    def system_info(self) -> dict[str, Any]:
        return {
            "os": platform.system(),
            "os_release": platform.release(),
            "hostname": socket.gethostname(),
            "python": platform.python_version(),
            "version": __version__,
            "personas": PERSONAS,
        }

    def state(self) -> dict[str, Any]:
        return {
            "config": self.config.public_snapshot(),
            "history": self.history.all(),
            "reminders": self.reminders.list(),
            "capabilities": self.capabilities(),
            "system": self.system_info(),
        }


runtime: CodiRuntime | None = None


def get_runtime() -> CodiRuntime:
    global runtime
    if runtime is None:
        runtime = CodiRuntime()
    return runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    rt = get_runtime()
    rt.bus.attach_loop(asyncio.get_running_loop())
    rt.reminders.start()
    if rt.config.get("wake_enabled", True):
        rt.wake.start()
    try:
        yield
    finally:
        rt.reminders.stop()
        rt.wake.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="Codi AI", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def security_guard(request: Request, call_next):
        """Block cross-origin, cross-site and non-allowed Host requests (CSRF/DNS rebinding)."""
        if not _request_allowed(request.headers, request.method):
            return _secure_response(JSONResponse({"error": "Request blocked by Codi origin policy."}, status_code=403))
        if request.method in ("POST", "PUT", "PATCH"):
            length = request.headers.get("content-length", "")
            if length.isdigit() and int(length) > MAX_AUDIO_BODY:
                return _secure_response(JSONResponse({"error": "Request is too large."}, status_code=413))
        response = await call_next(request)
        return _secure_response(response)

    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/manifest.webmanifest")
    async def manifest() -> FileResponse:
        return FileResponse(WEB_DIR / "manifest.json", media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @app.get("/sw.js")
    async def service_worker() -> FileResponse:
        return FileResponse(
            WEB_DIR / "sw.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    # Temporary download route for the preview server.
    @app.get("/download-zip")
    async def download_zip():
        zip_path = ROOT / "codi-project.zip"
        if not zip_path.is_file():
            return JSONResponse({"error": "codi-project.zip is not built yet."}, status_code=404)
        return FileResponse(
            zip_path,
            media_type="application/zip",
            filename="codi-project.zip",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/state")
    async def api_state() -> dict[str, Any]:
        return get_runtime().state()

    @app.get("/api/history")
    async def api_history() -> dict[str, Any]:
        rt = get_runtime()
        return {"history": rt.history.all()}

    @app.post("/api/history/open")
    async def api_history_open() -> dict[str, Any]:
        """Called when chat history is clicked. Leaves the silent text-only mode."""
        rt = get_runtime()
        rt.config.unlock_history()
        cfg = rt.config.public_snapshot()
        rt.bus.publish({"type": "config", "config": cfg})
        return {"config": cfg, "history": rt.history.all()}

    @app.delete("/api/history")
    async def api_history_clear() -> dict[str, Any]:
        rt = get_runtime()
        rt.history.clear()
        rt.bus.publish({"type": "history_cleared"})
        return {"ok": True, "history": []}

    @app.post("/api/chat")
    async def api_chat(request: Request) -> JSONResponse:
        rt = get_runtime()
        try:
            body = await _json_body(request)
        except BodyError as exc:
            return JSONResponse({"error": exc.message}, status_code=exc.status)
        if not isinstance(body, dict):
            return JSONResponse({"error": "Request must be an object."}, status_code=400)
        text = str(body.get("text") or "").strip()
        mode = "voice" if body.get("mode") == "voice" else "text"
        if not text:
            return JSONResponse({"error": "Text is required."}, status_code=400)
        if len(text) > 8000:
            return JSONResponse({"error": "Text is too long (maximum 8000 characters)."}, status_code=400)
        try:
            payload = await asyncio.to_thread(rt.agent.handle, text, mode)
        except Exception:
            import traceback

            traceback.print_exc(file=sys.stderr)
            return JSONResponse({"error": "Codi could not answer that. Check the server log for details."}, status_code=500)
        return JSONResponse(payload)

    @app.post("/api/settings")
    async def api_settings(request: Request) -> JSONResponse:
        rt = get_runtime()
        try:
            patch = await _json_body(request)
        except BodyError as exc:
            return JSONResponse({"error": exc.message}, status_code=exc.status)
        if not isinstance(patch, dict):
            return JSONResponse({"error": "Settings must be an object."}, status_code=400)
        cfg = rt.config.update(patch)
        if "wake_enabled" in patch:
            if cfg.get("wake_enabled"):
                rt.wake.start()
            else:
                rt.wake.stop()
        public_cfg = rt.config.public_snapshot()
        rt.bus.publish({"type": "config", "config": public_cfg})
        return JSONResponse({"config": public_cfg, "capabilities": rt.capabilities()})

    @app.get("/api/reminders")
    async def api_reminders() -> dict[str, Any]:
        return {"reminders": get_runtime().reminders.list()}

    @app.post("/api/reminders")
    async def api_reminder_add(request: Request) -> JSONResponse:
        from .automation import reminders as reminder_mod

        rt = get_runtime()
        try:
            body = await _json_body(request)
        except BodyError as exc:
            return JSONResponse({"error": exc.message}, status_code=exc.status)
        if not isinstance(body, dict):
            return JSONResponse({"error": "Request must be an object."}, status_code=400)
        text = str(body.get("text") or "").strip()
        if not text:
            return JSONResponse({"error": "Text is required."}, status_code=400)
        if len(text) > 500:
            return JSONResponse({"error": "Reminder text is too long (maximum 500 characters)."}, status_code=400)
        due_raw = body.get("due")
        if due_raw:
            from datetime import datetime

            try:
                due_ts = float(due_raw)
            except (TypeError, ValueError):
                return JSONResponse({"error": "Invalid due time."}, status_code=400)
            now = time.time()
            if not math.isfinite(due_ts) or due_ts < now - 5 or due_ts > now + 5 * 365 * 86400:
                return JSONResponse({"error": "Due time must be in the future (within five years)."}, status_code=400)
            due = datetime.fromtimestamp(due_ts)
            parsed_text = text
        else:
            parsed = reminder_mod.parse_when(text)
            if parsed is None:
                return JSONResponse({"error": "Could not understand the time."}, status_code=400)
            parsed_text, due = parsed
            is_timer = bool(re.match(r"^(?:set\s+)?(?:a\s+)?(?:timer|countdown)\b", text.strip().lower()))
            parsed_text = reminder_mod.extract_task(parsed_text, is_timer)
        item = rt.reminders.add(parsed_text, due)
        rt.bus.publish({"type": "reminders", "reminders": rt.reminders.list()})
        return JSONResponse({"reminder": item, "reminders": rt.reminders.list()})

    @app.delete("/api/reminders/{rid}")
    async def api_reminder_delete(rid: str) -> dict[str, Any]:
        rt = get_runtime()
        item = rt.reminders.cancel(rid)
        rt.bus.publish({"type": "reminders", "reminders": rt.reminders.list()})
        return {"ok": item is not None, "reminders": rt.reminders.list()}

    @app.post("/api/voice/transcribe")
    async def api_transcribe(request: Request) -> JSONResponse:
        rt = get_runtime()
        status = rt.stt.status()
        if not status.get("available"):
            return JSONResponse(
                {"error": "Local speech-to-text is not available.", "reason": status.get("reason"), "fallback": "browser"},
                status_code=503,
            )
        try:
            audio = await _read_body_limited(request, MAX_AUDIO_BODY)
        except BodyError as exc:
            return JSONResponse({"error": exc.message}, status_code=exc.status)
        if not audio:
            return JSONResponse({"error": "No audio received."}, status_code=400)
        suffix = ".webm" if "webm" in request.headers.get("content-type", "") else ".wav"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(audio)
            tmp.flush()
            text = await asyncio.to_thread(rt.stt.transcribe, tmp.name)
        if text is None:
            return JSONResponse({"error": "Transcription failed."}, status_code=500)
        return JSONResponse({"text": text})

    @app.post("/api/tts")
    async def api_tts(request: Request) -> Response:
        rt = get_runtime()
        try:
            body = await _json_body(request)
        except BodyError as exc:
            return JSONResponse({"error": exc.message}, status_code=exc.status)
        if not isinstance(body, dict):
            return JSONResponse({"error": "Request must be an object."}, status_code=400)
        text = str(body.get("text") or "").strip()
        if not text:
            return JSONResponse({"error": "Text is required."}, status_code=400)
        if len(text) > 4000:
            return JSONResponse({"error": "Text is too long (maximum 4000 characters)."}, status_code=400)
        if not rt.tts.status().get("available"):
            return JSONResponse(
                {"error": "Piper TTS is not available.", "reason": rt.tts.status().get("reason"), "fallback": "browser"},
                status_code=503,
            )
        audio = await asyncio.to_thread(rt.tts.synthesize, text, float(rt.config.get("rate", 1.0)))
        if not audio:
            return JSONResponse({"error": "Speech synthesis failed."}, status_code=500)
        return Response(content=audio, media_type="audio/wav")

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        if not _request_allowed(websocket.headers, "GET"):
            await websocket.close(code=1008)
            return
        rt = get_runtime()
        await websocket.accept()
        queue = rt.bus.subscribe()
        await websocket.send_text(json.dumps({"type": "hello", "system": rt.system_info(), "ts": time.time()}))
        try:
            while True:
                receive = asyncio.create_task(websocket.receive_text())
                push = asyncio.create_task(queue.get())
                done, pending = await asyncio.wait({receive, push}, return_when=asyncio.FIRST_COMPLETED)
                for task in pending:
                    task.cancel()
                if receive in done:
                    raw = receive.result()
                    if len(raw) > 8192:
                        await websocket.close(code=1009)
                        break
                    try:
                        msg = json.loads(raw)
                    except ValueError:
                        msg = {}
                    if isinstance(msg, dict) and msg.get("type") == "ping":
                        await websocket.send_text(json.dumps({"type": "pong"}))
                if push in done:
                    await websocket.send_text(json.dumps(push.result()))
        except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
            pass
        finally:
            rt.bus.unsubscribe(queue)

    return app


app = create_app()
