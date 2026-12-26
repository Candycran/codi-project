"""Open and close desktop applications by name."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from typing import Any

from . import result

SYSTEM = platform.system()  # 'Windows', 'Darwin' or 'Linux'

# name -> {platform: [command templates]}. Commands are tried in order until one is found.
APP_COMMANDS: dict[str, dict[str, list[list[str]]]] = {
    "notepad": {
        "Windows": [["notepad.exe"]],
        "Darwin": [["open", "-a", "TextEdit"]],
        "Linux": [["gedit"], ["kate"], ["gnome-text-editor"], ["xed"], ["mousepad"]],
    },
    "calculator": {
        "Windows": [["calc.exe"]],
        "Darwin": [["open", "-a", "Calculator"]],
        "Linux": [["gnome-calculator"], ["kcalc"], ["mate-calc"], ["galculator"]],
    },
    "file manager": {
        "Windows": [["explorer.exe"]],
        "Darwin": [["open", "/System/Library/CoreServices/Finder.app"]],
        "Linux": [["nautilus"], ["dolphin"], ["thunar"], ["nemo"]],
    },
    "browser": {
        "Windows": [["cmd", "/c", "start", "", "chrome"], ["cmd", "/c", "start", "", "msedge"], ["cmd", "/c", "start", "", "firefox"]],
        "Darwin": [["open", "-a", "Google Chrome"], ["open", "-a", "Safari"], ["open", "-a", "Firefox"]],
        "Linux": [["google-chrome"], ["chromium"], ["chromium-browser"], ["firefox"], ["xdg-open", "about:blank"]],
    },
    "terminal": {
        "Windows": [["wt.exe"], ["cmd.exe"]],
        "Darwin": [["open", "-a", "Terminal"]],
        "Linux": [["gnome-terminal"], ["konsole"], ["xfce4-terminal"], ["xterm"]],
    },
    "settings": {
        "Windows": [["cmd", "/c", "start", "", "ms-settings:"]],
        "Darwin": [["open", "x-apple.systempreferences:"]],
        "Linux": [["gnome-control-center"], ["systemsettings"], ["xfce4-settings-manager"]],
    },
    "spotify": {
        "Windows": [["cmd", "/c", "start", "", "spotify"]],
        "Darwin": [["open", "-a", "Spotify"]],
        "Linux": [["spotify"]],
    },
    "vs code": {
        "Windows": [["cmd", "/c", "start", "", "code"]],
        "Darwin": [["open", "-a", "Visual Studio Code"]],
        "Linux": [["code"], ["codium"]],
    },
    "word": {
        "Windows": [["cmd", "/c", "start", "", "winword"]],
        "Darwin": [["open", "-a", "Microsoft Word"]],
        "Linux": [["libreoffice", "--writer"]],
    },
    "excel": {
        "Windows": [["cmd", "/c", "start", "", "excel"]],
        "Darwin": [["open", "-a", "Microsoft Excel"]],
        "Linux": [["libreoffice", "--calc"]],
    },
    "paint": {
        "Windows": [["mspaint.exe"]],
        "Darwin": [["open", "-a", "Preview"]],
        "Linux": [["krita"], ["gimp"], ["pinta"]],
    },
    "task manager": {
        "Windows": [["taskmgr.exe"]],
        "Darwin": [["open", "-a", "Activity Monitor"]],
        "Linux": [["gnome-system-monitor"], ["plasma-systemmonitor"]],
    },
    "camera": {
        "Windows": [["cmd", "/c", "start", "", "microsoft.windows.camera:"]],
        "Darwin": [["open", "-a", "Photo Booth"]],
        "Linux": [["cheese"]],
    },
    "music": {
        "Windows": [["cmd", "/c", "start", "", "wmplayer"]],
        "Darwin": [["open", "-a", "Music"]],
        "Linux": [["rhythmbox"], ["audacious"], ["vlc"]],
    },
}

ALIASES = {
    "text editor": "notepad",
    "notes": "notepad",
    "note pad": "notepad",
    "file explorer": "file manager",
    "explorer": "file manager",
    "files": "file manager",
    "finder": "file manager",
    "chrome": "browser",
    "google chrome": "browser",
    "edge": "browser",
    "firefox": "browser",
    "command prompt": "terminal",
    "cmd": "terminal",
    "powershell": "terminal",
    "control panel": "settings",
    "system settings": "settings",
    "code": "vs code",
    "vscode": "vs code",
    "visual studio code": "vs code",
    "ms word": "word",
    "ms excel": "excel",
    "media player": "music",
    "mail": "browser",
}

CLOSE_MAP = {
    "notepad": {"Windows": ["notepad.exe"], "Darwin": ["TextEdit"], "Linux": ["gedit", "kate", "xed"]},
    "calculator": {"Windows": ["CalculatorApp.exe", "Calculator.exe"], "Darwin": ["Calculator"], "Linux": ["gnome-calculator", "kcalc"]},
    "browser": {"Windows": ["chrome.exe", "msedge.exe", "firefox.exe"], "Darwin": ["Google Chrome", "Safari", "Firefox"], "Linux": ["chrome", "chromium", "firefox"]},
    "spotify": {"Windows": ["Spotify.exe"], "Darwin": ["Spotify"], "Linux": ["spotify"]},
    "vs code": {"Windows": ["Code.exe"], "Darwin": ["Visual Studio Code"], "Linux": ["code"]},
    "word": {"Windows": ["WINWORD.EXE"], "Darwin": ["Microsoft Word"], "Linux": ["soffice.bin"]},
    "excel": {"Windows": ["EXCEL.EXE"], "Darwin": ["Microsoft Excel"], "Linux": ["soffice.bin"]},
    "music": {"Windows": ["wmplayer.exe"], "Darwin": ["Music"], "Linux": ["rhythmbox", "audible", "vlc"]},
}


def _spawn(cmd: list[str]) -> bool:
    """Start a command without blocking. Returns False when the program is missing."""
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=SYSTEM != "Windows",
        )
        return True
    except (OSError, FileNotFoundError):
        return False


def _normalize(name: str) -> str:
    name = re.sub(r"^(the|my)\s+", "", name.strip().lower())
    name = re.sub(r"\s+(app|application|program)$", "", name)
    return ALIASES.get(name, name)


def _candidates(app: str) -> list[list[str]]:
    # Strict allowlist: only apps in APP_COMMANDS can be launched. Unknown names
    # are never resolved from PATH, so spoken text cannot run arbitrary programs.
    if app in APP_COMMANDS:
        return APP_COMMANDS[app].get(SYSTEM, [])
    return []


def open_app(name: str) -> dict[str, Any]:
    app = _normalize(name)
    if not app:
        return result("apps.open", False, "Tell me which app to open.")
    if app == "settings":
        return _open_settings_home()
    for cmd in _candidates(app):
        if SYSTEM == "Windows" and cmd[0] == "cmd":
            if _spawn(cmd):
                return result("apps.open", True, f"Opening {app}.", app=app)
            continue
        if cmd[0] == "open" or cmd[0] == "xdg-open" or os.path.isabs(cmd[0]) or shutil.which(cmd[0]):
            if _spawn(cmd):
                return result("apps.open", True, f"Opening {app}.", app=app)
    label = name.strip() or app
    return result("apps.open", False, f"I could not find an app called {label} on this computer.", app=app)


def _open_settings_home() -> dict[str, Any]:
    if SYSTEM == "Windows":
        ok = _spawn(["cmd", "/c", "start", "", "ms-settings:"])
    elif SYSTEM == "Darwin":
        ok = _spawn(["open", "x-apple.systempreferences:"])
    else:
        ok = False
        for cmd in (["gnome-control-center"], ["systemsettings"], ["xfce4-settings-manager"]):
            if shutil.which(cmd[0]) and _spawn(cmd):
                ok = True
                break
    return result("apps.open", ok, "Opening settings." if ok else "I could not open the settings app.", app="settings")


def close_app(name: str) -> dict[str, Any]:
    app = _normalize(name)
    # Strict allowlist: only processes in CLOSE_MAP can be stopped. User text is
    # never used as a process name or pattern.
    targets = CLOSE_MAP.get(app, {}).get(SYSTEM)
    if not targets:
        return result(
            "apps.close",
            False,
            f"I can only close apps from the allowlist. {name.strip() or app} is not on it.",
            app=app,
        )
    closed = False
    for target in targets:
        try:
            if SYSTEM == "Windows":
                proc = subprocess.run(["taskkill", "/IM", target, "/F"], capture_output=True, text=True, timeout=8)
            else:
                proc = subprocess.run(["pkill", "-if", target], capture_output=True, text=True, timeout=8)
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode == 0:
            closed = True
    if closed:
        return result("apps.close", True, f"Closed {app}.", app=app)
    return result("apps.close", False, f"I could not close {name.strip() or app}. It may not be running.", app=app)


def handle(text: str, ctx: dict[str, Any]) -> dict[str, Any] | None:
    clean = text.strip().lower().rstrip(".!?")
    m = re.match(r"^(?:open|launch|start|run)\s+(?:the\s+|my\s+)?(.+?)(?:\s+app)?$", clean)
    if m:
        return open_app(m.group(1))
    m = re.match(r"^(?:close|quit|exit|kill)\s+(?:the\s+|my\s+)?(.+?)(?:\s+app)?$", clean)
    if m:
        return close_app(m.group(1))
    if clean in ("open settings", "launch settings"):
        return open_app("settings")
    return None
