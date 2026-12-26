"""File and folder automation: open, list, read, write notes, search, create folders.

All paths are sandboxed to the user's home folder. Secret files and folders
(``.codi``, ``.ssh``, ``.aws``, ``.env`` files, etc.) are blocked from reading
and writing, and executable files are never launched by file commands.
"""

from __future__ import annotations

import fnmatch
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..config import get_data_dir
from . import result

SYSTEM = platform.system()

HOME = Path.home().resolve()
MAX_READ_CHARS = 65536

KNOWN_FOLDERS = {
    "home": HOME,
    "downloads": HOME / "Downloads",
    "documents": HOME / "Documents",
    "docs": HOME / "Documents",
    "desktop": HOME / "Desktop",
    "pictures": HOME / "Pictures",
    "photos": HOME / "Pictures",
    "music": HOME / "Music",
    "videos": HOME / "Videos",
}

_PROTECTED_DIRS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".codi", ".git"}
_PROTECTED_FILES = {
    ".netrc", ".git-credentials", "id_rsa", "id_ed25519", "id_dsa", "id_ecdsa", "authorized_keys",
    # Shell and tool startup files can run code when a terminal or tool opens.
    ".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".zshrc", ".zprofile",
    ".zshenv", ".zlogin", ".vimrc", ".gitconfig", ".curlrc", ".wgetrc", ".npmrc",
}
# Auto-start folders: a file here runs code at login or boot.
_PROTECTED_SUBPATHS = (
    (".config", "autostart"),
    (".config", "systemd"),
    (".local", "share", "autostart"),
    ("library", "launchagents"),
    ("library", "launchdaemons"),
    ("start menu", "programs", "startup"),
)
_BLOCKED_OPEN_SUFFIXES = {
    ".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
    ".msi", ".scr", ".lnk", ".desktop", ".sh", ".bash", ".app", ".jar", ".reg",
}


class UnsafePath(Exception):
    """Raised when a path is outside the sandbox or is a protected secret."""


def _resolve(raw: str) -> Path:
    value = (raw or "").strip().strip("\"'")
    path = Path(os.path.expandvars(value)).expanduser()
    if not path.is_absolute():
        path = HOME / path
    return path


def _inside_home(path: Path) -> bool:
    try:
        path.resolve().relative_to(HOME)
        return True
    except (ValueError, OSError, RuntimeError):
        return False


def _has_subpath(parts: tuple[str, ...], needle: tuple[str, ...]) -> bool:
    size = len(needle)
    return any(parts[i : i + size] == needle for i in range(0, len(parts) - size + 1))


def _is_protected(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError, ValueError):
        resolved = path
    lower_parts = tuple(p.lower() for p in resolved.parts)
    parts = set(lower_parts)
    if any(p in _PROTECTED_DIRS for p in parts):
        return True
    if any(_has_subpath(lower_parts, sub) for sub in _PROTECTED_SUBPATHS):
        return True
    try:
        resolved.relative_to(Path(get_data_dir()).resolve())
        return True
    except (ValueError, OSError, RuntimeError):
        pass
    name = resolved.name.lower()
    if name in _PROTECTED_FILES or name == ".env" or name.startswith(".env."):
        return True
    if len(resolved.parts) >= 2 and resolved.parts[-2].lower() == ".config":
        if resolved.parts[-1].lower() in {"gcloud", "gh", "git"}:
            return True
    return False


def _safe_path(raw: str) -> Path:
    """Resolve a path and enforce the home-folder sandbox."""
    try:
        resolved = _resolve(raw).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise UnsafePath("I could not resolve that path. It may be a broken or looping link.") from exc
    if not _inside_home(resolved):
        raise UnsafePath("That path is outside your home folder. Codi only works inside your home folder.")
    if _is_protected(resolved):
        raise UnsafePath("That file or folder is protected. Codi will not read, write or open it.")
    return resolved


def _locate(raw: str) -> Path:
    """Resolve a name, also checking Documents, Desktop and Downloads."""
    path = _resolve(raw)
    if path.exists() or "/" in raw or "\\" in raw or raw.strip().startswith("~"):
        return path
    for folder in (HOME / "Documents", HOME / "Desktop", HOME / "Downloads"):
        candidate = folder / raw.strip().strip("\"'")
        try:
            if candidate.exists():
                return candidate
        except OSError:
            continue
    return path


def _open_path(path: Path) -> bool:
    try:
        if SYSTEM == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True
        if SYSTEM == "Darwin":
            return subprocess.Popen(["open", str(path)]).pid is not None
        if not shutil.which("xdg-open"):
            return False
        return subprocess.Popen(
            ["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ).pid is not None
    except OSError:
        return False


def open_path(raw: str) -> dict[str, Any]:
    known = KNOWN_FOLDERS.get(raw.strip().lower())
    try:
        path = _safe_path(str(known)) if known else _safe_path(str(_locate(raw)))
    except UnsafePath as exc:
        return result("files.open", False, str(exc))
    try:
        exists = path.exists()
        is_file = path.is_file() if exists else False
    except OSError as exc:
        return result("files.open", False, f"I could not open {path}: {exc}", path=str(path))
    if not exists:
        return result("files.open", False, f"I could not find {path}.", path=str(path))
    if is_file and path.suffix.lower() in _BLOCKED_OPEN_SUFFIXES:
        return result("files.open", False, "I will not open executable files.", path=str(path))
    ok = _open_path(path)
    kind = "folder" if path.is_dir() else "file"
    if ok:
        return result("files.open", True, f"Opened {kind} {path}.", path=str(path))
    return result("files.open", False, f"{path} exists, but I could not open it on this system.", path=str(path))


def _looks_like_path(raw: str) -> bool:
    value = raw.strip().lower()
    if value in KNOWN_FOLDERS:
        return True
    path = _resolve(raw)
    return path.exists() or "/" in value or "\\" in value or "." in value or value.startswith("~")


def list_files(raw: str) -> dict[str, Any]:
    known = KNOWN_FOLDERS.get((raw or "").strip().lower())
    try:
        path = _safe_path(str(known)) if known else _safe_path(raw or "home")
    except UnsafePath as exc:
        return result("files.list", False, str(exc))
    if not path.exists() or not path.is_dir():
        return result("files.list", False, f"I could not find the folder {path}.", path=str(path))
    try:
        entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError as exc:
        return result("files.list", False, f"I could not read {path}: {exc}", path=str(path))
    names = [f"{p.name}/" if p.is_dir() else p.name for p in entries[:40]]
    if not names:
        return result("files.list", True, f"The folder {path.name} is empty.", path=str(path), entries=[])
    preview = ", ".join(names[:12])
    more = "" if len(names) <= 12 else f" and {len(names) - 12} more"
    return result("files.list", True, f"{path.name} has {len(names)} items: {preview}{more}.", path=str(path), entries=names)


def create_folder(raw: str) -> dict[str, Any]:
    name = raw.strip().strip("\"'")
    if not name:
        return result("files.mkdir", False, "Tell me the name of the folder to create.")
    candidate = _resolve(name) if ("/" in name or "\\" in name or name.startswith("~")) else HOME / name
    try:
        path = _safe_path(str(candidate))
        path.mkdir(parents=True, exist_ok=True)
    except UnsafePath as exc:
        return result("files.mkdir", False, str(exc))
    except OSError as exc:
        return result("files.mkdir", False, f"I could not create {path}: {exc}", path=str(path))
    return result("files.mkdir", True, f"Created folder {path}.", path=str(path))


def write_note(name: str, content: str, overwrite: bool = False) -> dict[str, Any]:
    name = name.strip().strip("\"'")
    if not name:
        return result("files.write", False, "Tell me what to name the file.")
    if not Path(name).suffix:
        name += ".txt"
    candidate = _resolve(name) if ("/" in name or "\\" in name or name.startswith("~")) else HOME / "Documents" / name
    try:
        path = _safe_path(str(candidate))
        if path.exists() and not overwrite:
            return result(
                "files.write",
                False,
                f"{path.name} already exists. Say overwrite to replace it.",
                path=str(path),
                exists=True,
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content or "", encoding="utf-8")
    except UnsafePath as exc:
        return result("files.write", False, str(exc))
    except OSError as exc:
        return result("files.write", False, f"I could not write {path}: {exc}", path=str(path))
    return result("files.write", True, f"Saved {path}.", path=str(path))


def read_file(raw: str) -> dict[str, Any]:
    known = KNOWN_FOLDERS.get(raw.strip().lower())
    try:
        path = _safe_path(str(known)) if known else _safe_path(str(_locate(raw)))
    except UnsafePath as exc:
        return result("files.read", False, str(exc))
    if not path.exists() or not path.is_file():
        return result("files.read", False, f"I could not find the file {path}.", path=str(path))
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            text = handle.read(MAX_READ_CHARS)
    except OSError as exc:
        return result("files.read", False, f"I could not read {path}: {exc}", path=str(path))
    snippet = text.strip()
    if len(snippet) > 600:
        snippet = snippet[:600].rstrip() + " ..."
    message = f"{path.name} says: {snippet}" if snippet else f"{path.name} is empty."
    return result("files.read", True, message, path=str(path), preview=snippet)


def find_files(pattern: str, raw_folder: str | None = None) -> dict[str, Any]:
    candidate = _resolve(raw_folder) if raw_folder else HOME
    try:
        folder = _safe_path(str(candidate))
    except UnsafePath as exc:
        return result("files.find", False, str(exc))
    if not folder.exists() or not folder.is_dir():
        return result("files.find", False, f"I could not find the folder {folder}.", path=str(folder))
    needle = pattern.strip().strip("\"'").lower()
    matches: list[str] = []
    scanned = 0
    skip = {"node_modules", ".git", ".venv", "venv", "__pycache__", "AppData", "Library"}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [
            d for d in dirs
            if d not in skip and not d.startswith(".") and not _is_protected(Path(root) / d)
        ]
        for filename in files:
            scanned += 1
            if needle in filename.lower() or fnmatch.fnmatch(filename.lower(), f"*{needle}*"):
                full = Path(root) / filename
                if _is_protected(full) or not _inside_home(full):
                    continue
                matches.append(str(full))
                if len(matches) >= 10:
                    break
        if len(matches) >= 10 or scanned > 20000:
            break
    if not matches:
        return result("files.find", True, f"I found no files matching {needle} in {folder}.", matches=[])
    preview = ", ".join(Path(m).name for m in matches[:5])
    return result("files.find", True, f"I found {len(matches)} files: {preview}.", matches=matches)


def handle(text: str, ctx: dict[str, Any]) -> dict[str, Any] | None:
    clean = text.strip()
    lower = clean.lower()

    m = re.match(r"^(?:create|make|new)\s+(?:a\s+|the\s+)?(?:folder|directory)\s+(?:called\s+|named\s+)?(.+)$", clean, re.I)
    if m:
        return create_folder(m.group(1))

    m = re.match(
        r"^(?:overwrite|replace|create|make|write|save|new)\s+(?:a\s+|the\s+)?(?:note|file)\s+(?:called\s+|named\s+)?(.+?)(?:\s+(?:with|saying|containing|that\s+says)\s+(.+))?$",
        clean,
        re.I,
    )
    if m:
        overwrite = bool(re.match(r"^(?:overwrite|replace)\b", clean, re.I))
        return write_note(m.group(1), m.group(2) or "", overwrite=overwrite)

    m = re.match(r"^(?:list|show)\s+(?:me\s+)?(?:the\s+)?files(?:\s+in|\s+inside)?\s*(.*)$", clean, re.I)
    if m:
        return list_files(m.group(1) or "home")

    m = re.match(r"^(?:find|locate)\s+(?:files?|a\s+file)\s+(?:named\s+|called\s+|for\s+)?(.+?)(?:\s+in\s+(.+))?$", clean, re.I)
    if m:
        return find_files(m.group(1), (m.group(2) or "").strip() or None)

    m = re.match(r"^read\s+(?:the\s+)?(?:file\s+)?(.+)$", clean, re.I)
    if m and _looks_like_path(m.group(1)):
        return read_file(m.group(1))

    m = re.match(r"^(?:open|show|go\s+to)\s+(?:the\s+|my\s+)?(?:folder\s+|directory\s+|file\s+)?(.+)$", clean, re.I)
    if m:
        target = m.group(1)
        target = re.sub(r"^(?:called|named)\s+", "", target, flags=re.I)
        if lower.startswith("open file ") or lower.startswith("open folder ") or _looks_like_path(target):
            return open_path(target)

    return None
