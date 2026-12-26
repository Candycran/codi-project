# Codi — local voice AI assistant

Codi is a Python voice assistant that runs on your own computer. It has a clean web
interface, a mobile layout and an installable PWA. It listens for **"Hey Codi"**, answers
by text silently until you open **History**, and can control apps, files, system settings,
web search and reminders with your permission.

Codi is free and open source under the [MIT License](LICENSE).

## Screenshots

### Desktop

| Home | Overlay |
| --- | --- |
| ![Desktop home](shots/desktop-home.png) | ![Desktop overlay](shots/desktop-overlay.png) |
| **History** | **Settings** |
| ![Desktop history](shots/desktop-history.png) | ![Desktop settings](shots/desktop-settings-full.png) |

### Mobile

| Home | Overlay | Settings |
| --- | --- | --- |
| ![Mobile home](shots/mobile-home.png) | ![Mobile overlay](shots/mobile-overlay.png) | ![Mobile settings](shots/mobile-settings.png) |

## Features

- **"Hey Codi" wake word**: change the phrase in Settings (default `hey codi`).
- **Text-first replies**: silent mode is on by default. Replies are shown as text only.
  Opening History switches to spoken replies. Use **Voice off / Voice on** to change it
  again.
- **Voice and text input**: tap the orb or mic for voice, or type in **Message Codi**.
- **Desktop and mobile layouts**: a side panel on desktop, a full-screen phone layout and
  bottom-sheet overlay on mobile. **Overlay** opens the floating voice overlay.
- **History**: search, filter by **All / Voice / Text**, replay a reply and clear history.
- **Reminders and timers**: ask for a reminder or timer in plain English. Active reminders
  appear in Settings and can be cancelled there.
- **System automation**: open or close allowlisted apps, read and write notes inside your
  home folder, change volume and settings, search the web and open pages.
- **Free cloud model with local fallback**: use a free Gemini or Groq API key, or run
  Ollama locally, or use the built-in offline rule-based brain.
- **PWA**: install on a phone over HTTPS and keep the app shell offline.

## Technologies

- **Backend**: Python 3, FastAPI, Uvicorn, WebSocket events.
- **Frontend**: plain HTML, CSS and JavaScript modules, Tailwind CSS, Google Fonts,
  Material Symbols icons.
- **Speech**: browser Web Speech API (voice input and speech output), optional
  faster-whisper, Piper and openWakeWord for offline speech.
- **Language models**: Google Gemini, Groq, Ollama, plus the built-in offline brain.
- **Storage**: local JSON files in `~/.codi` (settings, history, reminders).

## Requirements

- Python 3.10 or newer (Python 3.12 was tested).
- Windows 10/11, macOS or Linux.
- Chrome or Edge is recommended for voice. The Web Speech API works best in Chromium
  browsers. Other browsers can still use text commands and the optional local speech
  engines.
- Internet access is needed for the Tailwind CDN and Google Fonts, and for cloud model
  replies. The core app and local models work offline after the first load.

## Install

Download the project from GitHub (**Code → Download ZIP**, or clone it), then open a
terminal in the project folder.

### Windows

Open **PowerShell** or **Command Prompt** in the project folder:

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m codi
```

If `py` is not available, use `python` or `python3` in the first line. If PowerShell blocks
the activate script, run this one time in the same window, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

You can also skip activation and run the commands directly:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m codi
```

### macOS and Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m codi
```

The server starts on `http://127.0.0.1:8765`. Open that address in Chrome or Edge.

### Run options

```bash
python -m codi --port 8765
```

Codi listens only on `127.0.0.1` by default. Binding to another address needs the explicit
`--allow-remote` flag (or `CODI_ALLOW_REMOTE=1`) and matching `CODI_ALLOWED_HOSTS` /
`CODI_ALLOWED_ORIGINS`. Use that only behind a trusted proxy or tunnel. Do not expose Codi
directly to the public internet.

Data is stored in `~/.codi` on macOS/Linux and `%USERPROFILE%\.codi` on Windows. Override
it with `CODI_DATA_DIR`.

## Optional models and API keys

Codi runs without any optional model. For better answers and fully offline speech, install
what you need.

### Free cloud model + local Ollama fallback

1. Get a free API key from https://aistudio.google.com/apikey (Gemini) or
   https://console.groq.com/keys (Groq).
2. Open **Settings → Cloud API keys** in Codi and paste the key. Or set `GEMINI_API_KEY` /
   `GROQ_API_KEY` in the environment. Keys are stored locally and are never sent back to
   the browser.
3. For offline fallback, install [Ollama](https://ollama.com/download), start it, then
   run `ollama pull llama3.2:3b`.
4. Restart Codi. **Settings → Models** shows **Cloud**, **Local** or **Not available** for
   each capability.

The provider order is **Auto**: Gemini, then Groq, then local Ollama. If none are ready,
the offline rule-based brain answers simple questions and all automation commands.

### Offline speech engines

```bash
# macOS / Linux
.venv/bin/pip install -r requirements-local.txt

# Windows
.venv\Scripts\python -m pip install -r requirements-local.txt
```

| Capability | Engine | How to enable |
| --- | --- | --- |
| Speech to text | faster-whisper | Installed by `requirements-local.txt`. Model `base` is used by default. |
| Text to speech | Piper | Install the Piper binary and set `tts.piper_model` to a `.onnx` voice file. |
| Wake word | openWakeWord / faster-whisper | Installed by `requirements-local.txt`, or use the browser Web Speech API loop. |

Codi does not fail when a local engine is missing. The row in **Settings → Models** shows
the reason.

## How to use Codi

1. Open `http://127.0.0.1:8765`. Allow microphone access when the browser asks.
2. Click **Voice**, the orb or the mic, then speak. Or type in **Message Codi** and press
   Enter.
3. Say **"Hey Codi"** to open the listening view. The wake loop needs one click or mic
   permission before it can listen in the background.
4. Open **History** (the clock icon) to read past turns, search, filter, replay a reply or
   clear history. Opening History turns spoken replies on.
5. Use the **Overlay** button on desktop, or the **Codi** pill at the top on mobile, to
   open the floating voice controls. Mobile uses a bottom sheet.
6. Open **Settings** (the tune icon) to choose a voice persona, speaking speed, wake
   phrase, dark mode, API keys and automation permissions.

### System automation examples

| Area | Examples |
| --- | --- |
| Apps | "open notepad", "launch calculator", "open vs code", "close spotify", "open settings" |
| Files | "list files in downloads", "create a folder called Projects", "create a note called ideas with buy milk", "read ideas.txt", "find files named report in documents", "open desktop" |
| System settings | "volume up", "set volume to 40", "mute", "brightness down", "pause", "next track", "lock the screen", "sleep", "wifi off", "bluetooth on", "dark mode on", "open display settings" |
| Web | "search the web for Ollama", "look up Mars", "open github.com" (DuckDuckGo Instant Answer, no API key) |
| Reminders | "remind me to call Alex in 10 minutes", "remind me to stretch at 5 pm tomorrow", "set a timer for 8 minutes", "remind me in half an hour", "list reminders", "cancel timer" |

Automation can be turned off in **Settings → Controls → Desktop automation**. File actions
stay inside your home folder, block secret and system files, and creating a note never
overwrites an existing file unless the command starts with "overwrite" or "replace".

## Mobile and PWA

On phones (width up to 767 px) Codi uses a full-screen phone layout with safe-area
padding. It can be installed as a Progressive Web App:

- `web/manifest.json` is served at `/manifest.webmanifest`.
- `web/sw.js` is served at `/sw.js` and caches the app shell and static files for offline
  use. It never caches `/api/*` or `/ws`.
- Icons are in `web/assets/icon-192.png`, `icon-512.png` and `icon-maskable-512.png`.

Microphone access, speech recognition and service workers need **HTTPS or localhost**. To
use Codi on a phone, host it behind an HTTPS proxy or tunnel with `--allow-remote`, or open
it on the phone's own local network only behind a trusted setup.

## Project structure

```text
codi/
  __main__.py        CLI entry (python -m codi)
  server.py          FastAPI server, REST + WebSocket, static UI
  agent.py           Routes automation intents -> LLM -> offline brain, stores turns
  llm.py             Cloud client (Gemini/Groq) + Ollama fallback + offline LocalBrain
  config.py          JSON settings, personas, silent-mode rules
  history.py         Transcript store
  events.py          Thread-safe event bus for WebSocket push
  speech/            stt.py (faster-whisper), tts.py (Piper), wake.py ("Hey Codi")
  automation/        apps.py, files.py, system_settings.py, web.py, reminders.py
web/
  index.html         Desktop shell, mobile shell and overlay layer
  manifest.json      PWA manifest (served at /manifest.webmanifest)
  sw.js              Service worker for offline shell and asset caching (/sw.js)
  theme.js           Tailwind theme
  css/codi.css       Animations, responsive phone shell and layout rules
  js/app.js          State, views, chat, settings, overlay wiring
  js/views.js        View templates for desktop, mobile and overlays
  js/voice.js        Speech output, speech input and always-on wake loop
  js/api.js          REST + WebSocket client
  assets/            Orb image and PWA icons
design/              Original Stitch design exports
shots/               Screenshots used in this README
```

## API summary

- `GET /api/state` — config, history, reminders, capability status, system info
- `POST /api/chat {text, mode}` — ask Codi
- `POST /api/history/open` — chat history clicked (unlocks spoken replies)
- `GET|DELETE /api/history` — read or clear transcripts
- `POST /api/settings` — update settings (persona, rate, silent_mode, wake_enabled, wake_phrase, automation_enabled, ...)
- `GET|POST /api/reminders`, `DELETE /api/reminders/{id}`
- `POST /api/voice/transcribe` — raw audio body -> text (faster-whisper)
- `POST /api/tts {text}` — WAV audio (Piper)
- `WS /ws` — pushes `turn`, `config`, `reminder_fired`, `reminders`, `wake` events

## Security and privacy

- Codi binds to `127.0.0.1` by default and checks Host and Origin headers. This stops other
  websites from calling your local API.
- API keys are stored locally with file permissions `0600` and are masked in API responses
  and WebSocket events. Prefer environment variables if you do not want keys on disk.
- File automation is limited to your home folder, with secret files, startup files and
  executable files blocked. Automation can be disabled in Settings.
- `.gitignore` excludes `.env`, local config, history, reminders and logs. Never commit
  your `~/.codi` folder or keys.
- See [SECURITY_AUDIT.md](SECURITY_AUDIT.md) for the full audit and test notes.

## Testing

Manual checks and the security test notes are in [SECURITY_AUDIT.md](SECURITY_AUDIT.md).
Automated `pytest` tests and GitHub Actions are planned next.

```bash
# Basic syntax check
python -m compileall -q codi
```

For the UI: open the app, send a quick prompt such as "What time is it?", open History,
open Settings, and open the overlay on desktop and mobile widths.

## Current limitations

- Desktop automation runs only on the computer that runs the Codi server.
- App and system-setting commands are allowlisted. Many are tailored to Windows; macOS and
  Linux support is partial.
- Browser speech recognition works best in Chrome or Edge and may need an internet
  connection. For offline voice, install the optional local speech engines.
- Cloud replies need your own free Gemini or Groq key. Local replies need Ollama running
  with `llama3.2:3b`; otherwise simple questions use the offline rule-based brain.
- Voice tests on a real microphone and PWA install on a physical phone were not part of
  the automated checks. Test these on your own computer and phone.
- The UI loads Tailwind CSS and Google Fonts from CDNs. Self-host them if you need a
  fully offline or stricter Content Security Policy.

## License

MIT License. See [LICENSE](LICENSE).
