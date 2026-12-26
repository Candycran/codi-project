# Codi — modular local voice AI assistant

Codi is a Python voice assistant with a UI adapted directly from the Stitch exports in
`design/stitch_codi_ai_voice_assistant/`:

| View | Adapted from |
| --- | --- |
| Desktop widget (home side panel) | `codi_ai_desktop_widget` |
| Windows 11 floating overlay (command pill + tray orb) | `codi_ai_windows_11_overlay` |
| Active listening | `codi_ai_listening_desktop` |
| Chat history | `codi_ai_chat_history_desktop` |
| Settings & voice | `codi_ai_settings_voice_desktop` |
| Mobile voice home | `codi_ai_voice_assistant` |
| Mobile listening | `codi_ai_listening` |
| Mobile chat history | `codi_ai_chat_history` |
| Mobile settings | `codi_ai_settings_voice` |
| Mobile Android bottom-sheet overlay | `codi_ai_android_system_overlay` |

The shared Tailwind theme (`web/theme.js`), colors, fonts, spacing tokens, orb image and
custom CSS are taken from the Stitch HTML/CSS files.

## Mobile layout and PWA

Codi is fully responsive. On phones (width up to 767 px, or a short landscape window up to
500 px high) the page uses the `max-w-md` phone layouts from the mobile Stitch exports:
full-screen voice home, listening, history and settings views, each with safe-area padding
for notches and home bars. The **Codi AI** pill at the top opens the Android system
overlay bottom sheet (`codi_ai_android_system_overlay`) with the blurred home screen, orb,
waveform, live transcript, silent-mode pill and **Full chat** button. On desktop the same
button opens the Windows 11 floating overlay instead.

Codi is an installable Progressive Web App:

- `web/manifest.json` is served at `/manifest.webmanifest` (name, icons, theme colors,
  standalone display).
- `web/sw.js` is served at `/sw.js`. It caches the app shell and static files for offline
  use, never caches `/api/*` or `/ws`, and keeps the latest version through a network-first
  strategy for same-origin files.
- Icons are in `web/assets/icon-192.png`, `icon-512.png` and `icon-maskable-512.png`.

To install on a phone, open Codi over HTTPS in Chrome (Android) or Safari (iOS) and choose
**Install app** / **Add to Home Screen**. Speech recognition, microphone access and
service workers need HTTPS or `localhost`.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m codi                 # http://127.0.0.1:8765
```

Options: `python -m codi --host 0.0.0.0 --port 8765`.
Settings, history and reminders are stored in `~/.codi` (override with `CODI_DATA_DIR`).

## Models (free / local / open source)

Codi works without heavy models: the browser provides speech synthesis, speech recognition
and the "Hey Codi" wake loop through the Web Speech API, and a small offline rule-based
brain handles simple questions and all automation commands. For fully offline voice, install
the local engines:

```bash
.venv/bin/pip install -r requirements-local.txt
```

| Capability | Engine | How to enable |
| --- | --- | --- |
| Language model | **Free cloud API** (Google Gemini or Groq) + local **Ollama** fallback (`llama3.2:3b`) | Add a free Gemini or Groq API key in Settings, and install Ollama plus pull `llama3.2:3b` for offline use. See [Free cloud brain + local Ollama fallback](#free-cloud-brain--local-ollama-fallback). |
| Speech to text | **faster-whisper** | `pip install faster-whisper`. Model `base` is used by default (`stt.model`). |
| Text to speech | **Piper** | Install the `piper` binary and set `tts.piper_model` to a `.onnx` voice file. |
| Wake word | Browser Web Speech API loop or **openWakeWord** / **faster-whisper** loop | `pip install sounddevice numpy faster-whisper` for the server loop, or openWakeWord plus `wake_model_path`. |

The Settings view shows which engine is active for each capability and the reason when a
local engine is missing. The server never fails when an optional engine is absent.

### Free cloud brain + local Ollama fallback

Codi uses a free cloud API as the main brain and local Ollama as the automatic offline
fallback. Settings live under `llm` in `~/.codi/config.json`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `llm.provider` | `auto` | `auto` tries Gemini, then Groq, then local Ollama. Values: `auto`, `gemini`, `groq`, `ollama`. |
| `llm.gemini_api_key` | empty | Free Google Gemini API key (or the `GEMINI_API_KEY` env var). |
| `llm.groq_api_key` | empty | Free Groq API key (or the `GROQ_API_KEY` env var). |
| `llm.gemini_model` | `gemini-2.5-flash` | Gemini model name. |
| `llm.groq_model` | `llama-3.1-8b-instant` | Groq model name. |
| `llm.fallback_model` | `llama3.2:3b` | Offline Ollama fallback. Used when no key is set or a cloud call fails. |
| `llm.host` | `http://127.0.0.1:11434` | Ollama server. Reads `OLLAMA_HOST` on first start. |
| `llm.timeout` | `60` | Seconds to wait for one model reply before trying the next. |

Setup:

1. Get a free API key from https://aistudio.google.com/apikey (Gemini) or
   https://console.groq.com/keys (Groq).
2. Open Settings in Codi, go to **Free cloud API keys**, and paste the key. The key is
   saved locally and is not sent back to the browser. You can also set `GEMINI_API_KEY`
   or `GROQ_API_KEY` in the environment.
3. Offline fallback: install Ollama (https://ollama.com/download), start it with
   `ollama serve`, and run `ollama pull llama3.2:3b`.
4. Restart Codi. The Settings view shows **Cloud** or **Local** for the language model and
   tells you when a key or model pull is missing.

No paid Ollama Cloud credits are needed. Codi tries the cloud key first; if no key is set
or the cloud call fails, it uses the local `llama3.2:3b` model through Ollama. If that is
not available either, the offline rule-based brain answers.

## Behaviour

- **Always-on "Hey Codi"**: the UI keeps a continuous recognition loop that looks for
  "hey codi" / "hey cody" and opens the listening view when it hears the phrase.
  You can change the wake phrase in Settings (`wake_phrase`). Browsers
  need one click (or mic permission) before background listening starts. With
  `sounddevice`, `numpy` and `faster-whisper` installed, the Python wake listener also
  listens to the microphone and pushes a `wake` event to the UI.
- **Silent text-only replies until chat history is clicked**: `silent_mode` is `true` by
  default. Replies are shown as text only. Clicking **Open Chat History** (overlay, widget
  history button, or listening view) calls `POST /api/history/open`, leaves silent mode and
  enables spoken replies. The "No voice reply" toggle can turn silent mode back on at any
  time.
- **Voice input**: tap the orb / mic. Uses browser recognition, or records audio and sends
  it to `/api/voice/transcribe` (faster-whisper) when the browser has no recognition.

## System automation

Type or say commands in the side panel, overlay or listening view.

| Area | Examples |
| --- | --- |
| Apps (`codi/automation/apps.py`) | "open notepad", "launch calculator", "open vs code", "close spotify", "open settings" |
| Files (`files.py`) | "list files in downloads", "create a folder called Projects", "create a note called ideas with buy milk", "read ideas.txt", "find files named report in documents", "open desktop" |
| Settings (`system_settings.py`) | "volume up", "set volume to 40", "mute", "brightness down", "pause", "next track", "lock the screen", "sleep", "wifi off", "bluetooth on", "dark mode on", "open display settings" |
| Web (`web.py`) | "search the web for Ollama", "look up Mars", "open github.com" (DuckDuckGo Instant Answer, no API key) |
| Reminders (`reminders.py`) | "remind me to call Alex in 10 minutes", "remind me to stretch at 5 pm tomorrow", "set a timer for 8 minutes", "remind me in half an hour", "list reminders", "cancel timer" |

Creating a note never overwrites an existing file unless the command starts with
"overwrite" or "replace".

Reminders persist to `reminders.json`, fire through a background thread, send a desktop
notification and push a `reminder_fired` event to the UI. Opening search results in a
browser is opt-in (`open_search_results` in Settings). Desktop automation can be turned
off in Settings (`automation_enabled`).

## Fast local answers
Simple requests skip the language model and answer right away, even offline: time, date,
"brief my day", "what can you do", greetings, thanks and "how are you". Everything else
goes to the cloud model, then Ollama, then the offline rule-based brain.

## Project layout

```
codi/
  __main__.py        CLI entry (python -m codi)
  server.py          FastAPI server, REST + WebSocket, static UI
  agent.py           Routes automation intents -> LLM -> offline brain, stores turns
  llm.py             Free cloud client (Gemini/Groq) + local Ollama fallback + offline LocalBrain
  config.py          JSON settings, personas, silent-mode rules
  history.py         Transcript store
  events.py          Thread-safe event bus for WebSocket push
  speech/            stt.py (faster-whisper), tts.py (Piper), wake.py ("Hey Codi")
  automation/        apps.py, files.py, system_settings.py, web.py, reminders.py
web/
  index.html         Desktop shell + mobile shell + overlay layer
  manifest.json      PWA manifest (served at /manifest.webmanifest)
  sw.js              Service worker for offline shell and asset caching (/sw.js)
  theme.js           Tailwind theme from the Stitch exports
  css/codi.css       Animations, responsive phone shell and layout rules
  js/app.js          State, views, chat, settings, mobile/desktop shell and overlay wiring
  js/views.js        View templates adapted from the desktop and mobile Stitch designs
  js/voice.js        Speech output, speech input and always-on wake loop
  js/api.js          REST + WebSocket client
  assets/            Orb image and PWA icons (192, 512, maskable 512)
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
