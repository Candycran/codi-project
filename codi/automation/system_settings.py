"""System controls: volume, media keys, brightness, lock, sleep, wifi, dark mode."""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
from typing import Any

from . import result

SYSTEM = platform.system()


def _run(cmd: list[str], timeout: int = 8) -> bool:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _windows_media_key(vk: int) -> bool:
    try:
        import ctypes

        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        return True
    except Exception:
        return False


def _volume(action: str, percent: int | None = None) -> bool:
    if SYSTEM == "Windows":
        vk = {"up": 0xAF, "down": 0xAE, "mute": 0xAD}.get(action)
        if action == "set" and percent is not None:
            steps = max(1, round(percent / 2))
            return all(_windows_media_key(0xAF) for _ in range(steps))
        return bool(vk) and _windows_media_key(vk)
    if SYSTEM == "Darwin":
        if action == "mute":
            return _run(["osascript", "-e", "set volume output muted true"])
        if action == "up":
            return _run(["osascript", "-e", "set volume output volume ((output volume of (get volume settings)) + 10)"])
        if action == "down":
            return _run(["osascript", "-e", "set volume output volume ((output volume of (get volume settings)) - 10)"])
        if action == "set" and percent is not None:
            return _run(["osascript", "-e", f"set volume output volume {percent}"])
    pactl = shutil.which("pactl")
    if pactl:
        if action == "mute":
            return _run([pactl, "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
        if action == "up":
            return _run([pactl, "set-sink-volume", "@DEFAULT_SINK@", "+5%"])
        if action == "down":
            return _run([pactl, "set-sink-volume", "@DEFAULT_SINK@", "-5%"])
        if action == "set" and percent is not None:
            return _run([pactl, "set-sink-volume", "@DEFAULT_SINK@", f"{percent}%"])
    amixer = shutil.which("amixer")
    if amixer:
        arg = {"up": "5%+", "down": "5%-", "mute": "toggle", "set": f"{percent}%"}.get(action, "toggle")
        target = "Master" if action == "set" else "Master"
        return _run([amixer, "-q", "sset", target, arg])
    return False


def _media(action: str) -> bool:
    if SYSTEM == "Windows":
        vk = {"play": 0xB3, "pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}.get(action)
        return vk is not None and _windows_media_key(vk)
    if SYSTEM == "Darwin":
        code = {"play": 16, "pause": 16, "next": 17, "previous": 18}.get(action)
        return code is not None and _run(
            ["osascript", "-e", f'tell application "System Events" to key code {code}']
        )
    playerctl = shutil.which("playerctl")
    if playerctl:
        verb = {"play": "play", "pause": "pause", "next": "next", "previous": "previous", "stop": "stop"}[action]
        return _run([playerctl, verb])
    return False


def _brightness(action: str) -> bool:
    if SYSTEM == "Windows":
        ps = (
            "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,"
            + ("+10" if action == "up" else "-10" if action == "down" else "50")
            + ")"
        )
        return _run(["powershell", "-NoProfile", "-Command", ps], timeout=12)
    if SYSTEM == "Darwin":
        if shutil.which("brightness"):
            return _run(["brightness", "-v", "1" if action == "up" else "-1" if action == "down" else "0.5"])
        return False
    if shutil.which("brightnessctl"):
        return _run(["brightnessctl", "set", "10%+" if action == "up" else "10%-" if action == "down" else "50%"])
    return False


def _settings_page(page: str) -> bool:
    # Only pages from the allowlist are passed to the settings command. Unknown
    # text never reaches cmd.exe or the settings binary.
    page = page.lower().strip()
    if SYSTEM == "Windows":
        mapping = {
            "display": "display",
            "sound": "sound",
            "volume": "sound",
            "bluetooth": "bluetooth",
            "wifi": "network-wifi",
            "network": "network",
            "apps": "appsfeatures",
            "update": "windowsupdate",
            "power": "powersleep",
            "keyboard": "keyboard",
            "mouse": "mousetouchpad",
            "background": "personalization-background",
            "theme": "personalization",
            "privacy": "privacy",
        }
        return _run(["cmd", "/c", "start", "", f"ms-settings:{mapping[page]}" if page in mapping else "ms-settings:"])
    if SYSTEM == "Darwin":
        mapping = {
            "display": "x-apple.systempreferences:com.apple.Displays-Settings.extension",
            "sound": "x-apple.systempreferences:com.apple.Sound-Settings.extension",
            "wifi": "x-apple.systempreferences:com.apple.wifi-settings-extension",
            "bluetooth": "x-apple.systempreferences:com.apple.Bluetooth-Settings.extension",
            "keyboard": "x-apple.systempreferences:com.apple.Keyboard-Settings.extension",
            "privacy": "x-apple.systempreferences:com.apple.preference.security",
        }
        return _run(["open", mapping.get(page, "x-apple.systempreferences:")])
    allowed = ("display", "sound", "wifi", "bluetooth", "privacy", "power", "keyboard")
    if shutil.which("gnome-control-center"):
        return _run(["gnome-control-center"] + ([page] if page in allowed else []))
    return False


def _lock() -> bool:
    if SYSTEM == "Windows":
        return _run(["rundll32.exe", "user32.dll,LockWorkStation"])
    if SYSTEM == "Darwin":
        return _run(["osascript", "-e", 'tell application "System Events" to keystroke "q" using {command down, control down}'])
    return _run(["loginctl", "lock-session"]) or _run(["gnome-screensaver-command", "-l"])


def _sleep() -> bool:
    if SYSTEM == "Windows":
        return _run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    if SYSTEM == "Darwin":
        return _run(["pmset", "sleepnow"])
    return _run(["systemctl", "suspend"])


def _wireless(kind: str, state: str) -> bool:
    on = state == "on"
    if SYSTEM == "Windows":
        if kind == "wifi":
            return _run(["netsh", "interface", "set", "interface", "Wi-Fi", "admin=" + ("enabled" if on else "disabled")])
        return False
    if SYSTEM == "Linux":
        if kind == "wifi" and shutil.which("nmcli"):
            return _run(["nmcli", "radio", "wifi", state])
        if kind == "bluetooth" and shutil.which("bluetoothctl"):
            return _run(["bluetoothctl", "power", state])
        if kind == "wifi" and shutil.which("rfkill"):
            return _run(["rfkill", "unblock" if on else "block", "wifi"])
        if kind == "bluetooth" and shutil.which("rfkill"):
            return _run(["rfkill", "unblock" if on else "block", "bluetooth"])
    return False


def _dark_mode(enabled: bool) -> bool:
    if SYSTEM == "Windows":
        value = "0" if enabled else "1"
        return _run([
            "reg", "add", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            "/v", "AppsUseLightTheme", "/t", "REG_DWORD", "/d", value, "/f",
        ])
    if SYSTEM == "Darwin":
        return _run(["osascript", "-e", 'tell app "System Events" to tell appearance preferences to set dark mode to ' + ("true" if enabled else "false")])
    if shutil.which("gsettings"):
        return _run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark" if enabled else "default"])
    return False


def handle(text: str, ctx: dict[str, Any]) -> dict[str, Any] | None:
    clean = text.strip().lower().rstrip(".!?")
    m = re.match(r"^(?:turn\s+)?(?:the\s+)?volume\s+(up|down)$", clean)
    if m:
        action = m.group(1)
        ok = _volume(action)
        return result("settings.volume", ok, f"Volume {action}." if ok else "I could not change the volume on this system.")
    if re.match(r"^(?:mute|unmute)(?:\s+(?:the\s+)?(?:volume|sound|audio))?$", clean):
        ok = _volume("mute")
        return result("settings.volume", ok, "Toggled mute." if ok else "I could not mute the audio on this system.")
    m = re.match(r"^(?:set\s+)?(?:the\s+)?volume\s+(?:to\s+)?(\d{1,3})\s*%?$", clean)
    if m:
        percent = min(100, int(m.group(1)))
        ok = _volume("set", percent)
        return result("settings.volume", ok, f"Volume set to {percent}%." if ok else "I could not set the volume on this system.")

    m = re.match(r"^(?:set\s+)?(?:the\s+)?brightness\s+(up|down)$", clean)
    if m:
        action = m.group(1)
        ok = _brightness(action)
        return result("settings.brightness", ok, f"Brightness {action}." if ok else "I could not change the brightness on this system.")

    m = re.match(r"^(play|pause|resume|next|previous|stop)(?:\s+(?:the\s+)?(?:music|song|track|media|video))?$", clean)
    if m:
        action = {"resume": "play"}.get(m.group(1), m.group(1))
        ok = _media(action)
        return result("settings.media", ok, f"Media {action}." if ok else "I could not control media playback on this system.")
    if clean in ("play music", "play some music", "play a song"):
        ok = _media("play")
        return result("settings.media", ok, "Playing media." if ok else "I could not start media playback on this system.")

    if re.match(r"^(?:lock|lock\s+the\s+(?:screen|computer|pc))$", clean):
        ok = _lock()
        return result("settings.lock", ok, "Locking the screen." if ok else "I could not lock the screen on this system.")
    if re.match(r"^(?:sleep|hibernate|sleep\s+the\s+(?:computer|pc))$", clean):
        ok = _sleep()
        return result("settings.sleep", ok, "Putting the computer to sleep." if ok else "I could not put the computer to sleep.")

    m = re.match(r"^(?:turn\s+)?(wifi|wi-fi|bluetooth)\s+(on|off)$", clean)
    if m:
        kind = "wifi" if m.group(1) in ("wifi", "wi-fi") else "bluetooth"
        state = m.group(2)
        ok = _wireless(kind, state)
        return result(f"settings.{kind}", ok, f"Turned {kind} {state}." if ok else f"I could not turn {kind} {state} on this system.")

    m = re.match(r"^(?:turn\s+)?(dark\s+mode|light\s+mode)\s*(on|off)?$", clean)
    if m:
        enabled = m.group(1) == "dark mode" if m.group(2) is None else (m.group(2) == "on") == (m.group(1) == "dark mode")
        ok = _dark_mode(enabled)
        return result("settings.theme", ok, f"Switched to {'dark' if enabled else 'light'} mode." if ok else "I could not change the system theme.")

    m = re.match(r"^(?:open|show)\s+(?:the\s+)?(.+?)\s+settings$", clean)
    if m:
        page = m.group(1)
        ok = _settings_page(page)
        return result("settings.open", ok, f"Opening {page} settings." if ok else f"I could not open the {page} settings page.")

    return None
