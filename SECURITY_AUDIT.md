# Codi Security Audit

Audit date: 2026-12-24
Scope: `codi/` (server, automation, speech, config, llm) and `web/` (HTML, CSS, JavaScript), plus `.gitignore` and `codi-project.zip`.

## Summary

- The server had no Host, Origin or WebSocket origin checks. Any website could send
  requests to `http://127.0.0.1` (CSRF) or use DNS rebinding. It could also trigger
  system automation through `POST /api/chat`.
- File automation could read and write any path on the computer, including API key
  config files.
- App close could pass user text as a process pattern. App open could run any program
  on PATH.
- Windows settings links and desktop notification scripts did not quote user text
  safely for `cmd.exe`, PowerShell and AppleScript.
- API keys were already masked in API responses, but the local config file had default
  permissions and `.gitignore` did not list config files.

All listed issues are fixed below.

## 1. Server binding, CORS and origin checks

| # | Issue | Fix |
| --- | --- | --- |
| 1.1 | `python -m codi --host 0.0.0.0` could expose Codi to the network. | `codi/__main__.py` now accepts only `127.0.0.1`, `localhost` or `::1` by default. A non-loopback bind needs the explicit `--allow-remote` flag (or `CODI_ALLOW_REMOTE=1`). |
| 1.2 | No Host header check. DNS rebinding could reach the API from a malicious site. | New HTTP middleware in `codi/server.py` allows only loopback Host values by default. Extra hosts must be listed in `CODI_ALLOWED_HOSTS`. Other hosts get `403`. |
| 1.3 | No Origin check and no cross-site request protection. External pages could call `/api/chat`, `/api/settings`, `/api/reminders` and other routes. | Middleware allows requests with no `Origin`, plus same-origin requests and origins in `CODI_ALLOWED_ORIGINS`. Any other `Origin` or `Sec-Fetch-Site: cross-site` gets `403`. No wildcard CORS header is sent. |
| 1.4 | WebSocket `/ws` had no origin validation. Cross-site WebSocket hijacking could read events. | `/ws` runs the same Host, Origin and Sec-Fetch-Site check before `accept()`. Blocked sockets close with code `1008`. |
| 1.5 | Missing basic browser hardening headers. | Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy: microphone=(self), camera=(), geolocation=()`. |
| 1.6 | No input size limits on chat, TTS and reminder routes. | Added limits: chat text 8000 chars, reminder text 500 chars, TTS text 4000 chars. |

Note: the cloud preview in this workspace runs with `--allow-remote`, `CODI_ALLOWED_HOSTS`
set to the preview hostname and the VM internal proxy address, and `CODI_ALLOWED_ORIGINS`
set to the HTTPS preview origins. `Sec-Fetch-Site: cross-site` is accepted only when the Host
is on that explicit trusted list and the Origin is allowed. A normal desktop run stays on
`127.0.0.1` and rejects every non-local host, origin and cross-site request.

## 2. Automation audit (`codi/automation/`)

| # | File | Issue | Fix |
| --- | --- | --- | --- |
| 2.1 | `files.py` | Path traversal and no sandbox. `read`, `open`, `list`, `find`, `create folder` and `write note` accepted absolute paths, `..`, `$ENV` and symlinks anywhere on disk. `read ~/.codi/config.json` could leak API keys into chat. | Every file action now resolves the path (including symlinks and `..`) and requires it to stay inside the user's home folder. Outside paths return a refusal result. |
| 2.2 | `files.py` | Secret files could be read, written or opened. | Blocked protected dirs `.codi`, `.ssh`, `.gnupg`, `.aws`, `.azure`, `.kube`, `.docker`; the Codi data folder; `.env`, `.env.*`, `.netrc`, `.git-credentials`, SSH private keys and `.config/{gcloud,gh,git}`. |
| 2.3 | `files.py` | `open` could launch executable files (`.exe`, `.bat`, `.ps1`, `.sh`, `.desktop`, `.jar`, etc.). | Executable suffixes are refused by `open_path`. |
| 2.4 | `files.py` | `read_file` loaded an entire file into memory. | Reads are capped at 64 KB. |
| 2.5 | `files.py` | `find_files` could follow symlink files outside home. | Results outside home or in protected paths are skipped. |
| 2.6 | `apps.py` | `open <anything>` fell back to `shutil.which`, so any program on PATH could be started. | Removed the PATH fallback. Only apps in the `APP_COMMANDS` allowlist (with aliases) can start. |
| 2.7 | `apps.py` | `close <anything>` passed user text to `pkill -if <pattern>` / `taskkill /IM`, so a regex like `close .` could stop many processes. | Only processes in the `CLOSE_MAP` allowlist can be stopped. User text is never used as a process name. Added an 8 s timeout and error handling. |
| 2.8 | `system_settings.py` | `open <text> settings` passed arbitrary text into `ms-settings:<text>` through `cmd.exe /c start` on Windows. `cmd.exe` parses metacharacters even without `shell=True`. | The page must be in the fixed allowlist mapping. Unknown pages open the settings home page only. Linux settings page is also allowlisted. |
| 2.9 | `system_settings.py` | No `shell=True` found. All commands use argument lists. | Confirmed clean. Verified all subprocess calls use lists. |
| 2.10 | `reminders.py` | Windows desktop notification put the title and message into a PowerShell double-quoted string. `$()` inside a reminder could run PowerShell code. AppleScript text was only JSON-escaped. | Added `_powershell_string` (single quotes, escaped quotes) and `_applescript_string` (escaped quotes/backslashes, control chars removed). |
| 2.11 | `web.py` | URL opener checked scheme, but accepted control characters. | Control characters are rejected. Only `http` and `https` URLs are opened. Phone search uses `urlencode`/`quote_plus`. |
| 2.12 | `apps.py` / `files.py` / `reminders.py` | Shell injection through `shell=True`. | No `shell=True` anywhere in `codi/`. Confirmed by code search. |

## 3. API keys and secret handling

| # | Issue | Fix |
| --- | --- | --- |
| 3.1 | Hardcoded keys? | None found. Scanned `codi/`, `web/`, README and requirements for `AIza...`, `gsk_...`, `sk-...` and key assignments. No matches. |
| 3.2 | Keys in API responses or WebSocket events. | `ConfigStore.public_snapshot()` removes `gemini_api_key` and `groq_api_key` and exposes only `gemini_key_set` / `groq_key_set`. `/api/state`, `/api/settings`, `/api/history/open` and config WebSocket events all use it. |
| 3.3 | Keys in logs or error text. | The LLM client catches HTTP errors and never logs request headers, URLs with keys, or response bodies. No print/logging of keys in `codi/`. |
| 3.4 | Local `config.json` permissions. | `ConfigStore._save()` now sets mode `0600` before replacing the file. |
| 3.5 | `.gitignore` did not exclude config files that can contain keys. | Added `config.json`, `.codi/`, `data/`, `*.env`, `secrets/`, `*.key`, `*.pem`, `*.p12`, `*.pfx`. `.env` and `.env.*` stay excluded. `!.env.example` stays allowed. |
| 3.6 | Project zip could contain secrets. | Rebuilt `codi-project.zip` from current sources. It excludes `.env*`, `config.json`, `.codi/`, `data/`, `*.key`, `*.pem`, `.venv/`, caches, `.git` and the zip itself. Checked the archive listing for secret files and key patterns: none found. |

## 4. Frontend XSS review (`web/`)

| # | Issue | Result |
| --- | --- | --- |
| 4.1 | Chat history and live transcripts in `views.js`. | Every dynamic value (user text, reply, id, reminder text, due label, model name, reason) passes through `esc()` before insertion into HTML. `esc()` escapes `& < > " '`. |
| 4.2 | Promise/WS event updates in `app.js`. | Dynamic text is written with `textContent`, not `innerHTML`. `innerHTML` is used only with view templates that escape their data. |
| 4.3 | `data-speak` replay attribute. | Value is escaped with `esc()` and read back through `dataset`, so quotes cannot break out of the attribute. |
| 4.4 | Dynamic class or style injection. | Theme, toggle and badge classes come from fixed values. Rate is converted to a clamped number. |
| 4.5 | Third-party scripts. | `index.html` loads Tailwind and Google Fonts from CDNs. This is a supply-chain surface, not a code injection bug. To remove it, self-host those assets. Not changed here because it changes the page design setup. |

## 5. Residual notes

- Loopback binding plus Host/Origin checks stop remote websites from reaching Codi.
  A local program running as the same user can still call the API, as with any local
  desktop app. Do not run Codi on a shared machine with untrusted local users.
- `--allow-remote` (or `CODI_ALLOW_REMOTE=1`) is needed only behind a trusted proxy
  or tunnel. Also set `CODI_ALLOWED_HOSTS` and `CODI_ALLOWED_ORIGINS` in that case.
- Cloud keys are stored in `config.json` (mode `0600`). Prefer environment variables
  `GEMINI_API_KEY` / `GROQ_API_KEY` if you do not want the key on disk.

## 6. Defensive penetration test (round 2)

A second test pass ran against the live server on port 3000 and the automation modules
(104 checks). It found and fixed these bypasses:

| # | Finding | Fix |
| --- | --- | --- |
| 6.1 | A symlink loop inside the home folder raised an uncaught `RuntimeError` from `Path.resolve()` in `files.py`. A direct call crashed; through chat it returned a generic error. | `_safe_path`, `_inside_home` and `_is_protected` now catch `OSError`, `RuntimeError` and `ValueError`, and return a clean refusal. |
| 6.2 | The Host parser split at the last colon, so `Host: 127.0.0.1:3000.evil.example` was accepted as loopback. | Host parsing is now strict: one optional numeric port, bracketed IPv6 only, and no spaces, userinfo or extra delimiters. |
| 6.3 | Cross-site `POST` requests through an allowed preview host were accepted without an `Origin` header. | Cross-site `GET`/`HEAD`/`OPTIONS` stay allowed for the trusted preview iframe. Cross-site state-changing methods now also require the `Origin` to be in `CODI_ALLOWED_ORIGINS`. |
| 6.4 | Request bodies had no transport size limit. A 3 MB `/api/settings` body was parsed, and `/api/voice/transcribe` read an unlimited body. | New `_read_body_limited` / `_json_body` helpers enforce 256 KB for JSON routes and 10 MB for audio, check `Content-Length` and count chunked bytes. Oversized bodies get `413`. |
| 6.5 | JSON routes accepted `Content-Type: text/plain`, which makes simple cross-site form posts possible if origin checks ever fail. | JSON routes now require `application/json` (or `+json`) and return `415` for other types. |
| 6.6 | WebSocket `receive_text()` had no frame size limit. A 1 MB message was accepted and parsed. | Frames over 8192 bytes now close the socket with code `1009`. |
| 6.7 | `web.open_url` accepted URLs with spaces (for example `https://example.com; touch /tmp/x`). It passed to `webbrowser.open` as one argument, so no shell ran, but the URL was not clean. | URLs with whitespace, control characters or more than 2048 characters are now rejected. |
| 6.8 | `write_note` could have written auto-start entries such as `~/.config/autostart/x.desktop`, shell startup files or git config. | Protected files now include shell/tool startup files (`.bashrc`, `.profile`, `.zshrc`, `.gitconfig`, etc.), `authorized_keys`, `.git`, and auto-start folders (`.config/autostart`, `.local/share/autostart`, systemd user units, macOS LaunchAgents/Daemons, Windows Startup). |

Checks that passed after the fixes:

- Path traversal (`..`, absolute paths, `~`, encoded `..`), symlink files pointing to
  `/etc/passwd`, symlink dirs, symlink loops, and SSH/Ollama private keys: all blocked with
  no crash and no file change.
- Write probes to `.env`, `.env.*`, `.codi/config.json`, autostart folders and systemd user
  units: blocked. A normal note inside `Documents` still saves and reads.
- Command injection probes in app open/close, system settings, web search/open and reminder
  notification quoting: no injected command ran; every shell payload stayed inside an
  allowlist refusal or a quoted string.
- Live HTTP: loopback same-origin works; forged Host (`evil.example`, `127.0.0.1:3000.evil.example`,
  non-numeric port, userinfo), forged Origin (`evil.example`, `null`, suffix spoof) and
  cross-site loopback requests get `403`. The preview origin is allowed only through the
  trusted preview host, and cross-site POST needs the allowed preview origin.
- Oversized JSON (Content-Length and chunked), oversized reminder/TTS bodies and `text/plain`
  JSON posts get `413` / `415`. Malformed JSON gets `400`.
- WebSocket: same-origin and non-browser local clients connect; evil Origin, `null` Origin,
  spoofed Origin, cross-site without origin and evil Host are rejected with HTTP `403` /
  close `1008`. Preview host plus allowed Origin connects. Oversized frames close with `1009`.
- Malicious chat prompts (shell metacharacters, `../../etc/passwd`, `.env` write, PowerShell/
  AppleScript quote break-out) returned normal refusal/reply turns, and no marker file was
  created.
- `/api/state` and WebSocket events never contain API key field names or key values.

## Checks run

- Python compile check for `codi/`, `node --check` for `web/js/views.js`, `app.js`, `voice.js`, `api.js`, `web/sw.js`.
- Unit checks for Origin/Host blocking, File sandbox, app allowlists, notification quoting,
  API key masking, XSS escaping, `.gitignore` patterns, and zip contents.
- Live server check: loopback request works, forged Origin/Host/cross-site requests return
  `403`, same-origin settings save returns `200` with no keys, security headers are present,
  and the preview WebSocket is accepted only through the allowed preview host.
- Round 2: 104 penetration checks passed (see section 6).
- Mobile/PWA check in a browser at 390x844: phone shell visible, desktop shell hidden, no
  horizontal overflow on home, listening, history and settings, Android bottom-sheet overlay
  opens and toggles silent mode, manifest loads, and the service worker is registered and active.

## 7. Hardening after the fresh review (round 3)

A fresh reviewer pass looked at the server, frontend voice flow, automation, LLM and service worker. Fixed findings:

- **Content Security Policy**: every response now sends a CSP that allows only the app
  origin, the Tailwind CDN script and Google Fonts. It is also applied to early 403/413
  responses. The preview proxy's own Cloudflare analytics script is blocked.
- **Origin parsing**: `Origin` values with a path, query, fragment or credentials are now
  rejected.
- **Service worker cache**: navigations are cached under `/` only for the real `/` route,
  cross-origin caching is limited to Tailwind and Google Fonts hosts, the cache has an
  entry limit, runtime writes use `event.waitUntil`, and the shell must precache fully.
- **Wake phrase**: matching now needs word boundaries, so "hey codify" does not trigger
  "hey codi".
- **File notes**: creating a note no longer overwrites an existing file unless the command
  starts with "overwrite" or "replace". File-open errors return a normal result.
- **LLM settings**: the Ollama host must be an `http`/`https` URL without credentials, query
  or fragment. A failed cloud request is reported in the model status reason.
