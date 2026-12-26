/**
 * Browser speech layer for Codi.
 *  - Speak: server Piper TTS when available, otherwise the Web Speech API.
 *  - Listen: Web Speech API recognition, otherwise MediaRecorder -> /api/voice/transcribe.
 *  - Always-on wake word: continuous recognition that looks for "Hey Codi".
 */
import { api } from './api.js';

export const WAKE_VARIANTS = ['hey codi', 'hey cody', 'hey kodi', 'hi codi', 'ok codi', 'okay codi'];

export function matchesWake(text, phrase = 'hey codi') {
  const clean = String(text || '')
    .toLowerCase()
    .replace(/-/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const candidates = new Set([phrase.toLowerCase().trim(), ...WAKE_VARIANTS].filter(Boolean));
  for (const candidate of candidates) {
    const escaped = candidate.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    if (new RegExp(`(^|[^a-z])${escaped}($|[^a-z])`).test(clean)) return true;
  }
  return false;
}

const SpeechRecognitionCtor = () => window.SpeechRecognition || window.webkitSpeechRecognition || null;

export const voice = {
  cfg: { rate: 1.05, pitch: 1.04, persona: 'Acoustic Cyan', wake_phrase: 'hey codi', wake_enabled: true },
  serverTts: false,
  speaking: false,
  onSpeaking: null,
  onWake: null,
  onWakeStatus: null,

  _audio: null,
  _audioUrl: null,
  _speakTimer: null,
  _speakToken: 0,
  _wakeRec: null,
  _wakeWanted: false,
  _wakeTimer: null,
  _listenRec: null,

  configure(cfg, caps) {
    if (cfg) this.cfg = { ...this.cfg, ...cfg };
    if (caps && caps.tts) this.serverTts = !!caps.tts.available;
  },

  _setSpeaking(value) {
    if (this.speaking === value) return;
    this.speaking = value;
    this.onSpeaking?.(value);
  },

  _emitWakeStatus(status) {
    this.wakeStatus = status;
    this.onWakeStatus?.(status);
  },

  /* ----------------------------- speaking ----------------------------- */
  async speak(text) {
    const clean = String(text || '').trim();
    if (!clean) return false;
    this.stop();
    const token = ++this._speakToken;

    if (this.serverTts) {
      let blob = null;
      try {
        blob = await api.tts(clean);
      } catch (e) {
        blob = null;
      }
      if (token !== this._speakToken) return false;
      if (blob) {
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        this._audio = audio;
        this._audioUrl = url;
        let finished = false;
        const done = () => {
          if (finished) return;
          finished = true;
          if (this._audio === audio) this._audio = null;
          try {
            URL.revokeObjectURL(url);
          } catch (e) {}
          if (this._audioUrl === url) this._audioUrl = null;
          if (token === this._speakToken) this._setSpeaking(false);
        };
        audio.onended = done;
        audio.onerror = done;
        this._setSpeaking(true);
        try {
          await audio.play();
          return true;
        } catch (e) {
          try {
            audio.pause();
          } catch (err) {}
          done();
          /* Browser blocked audio playback: fall through to speech synthesis. */
        }
      }
    }

    if (!('speechSynthesis' in window)) return false;
    try {
      const synth = window.speechSynthesis;
      synth.cancel();
      let voices = synth.getVoices ? synth.getVoices() : [];
      if (!voices.length && synth.addEventListener) {
        // Some browsers load the voice list asynchronously.
        await new Promise((resolve) => {
          let settled = false;
          const finish = () => {
            if (settled) return;
            settled = true;
            resolve();
          };
          try {
            synth.addEventListener('voiceschanged', finish, { once: true });
          } catch (e) {}
          setTimeout(finish, 350);
        });
        if (token !== this._speakToken) return false;
        voices = synth.getVoices ? synth.getVoices() : [];
      }
      const utterance = new SpeechSynthesisUtterance(clean);
      utterance.lang = 'en-US';
      utterance.rate = Number(this.cfg.rate || 1.05);
      utterance.pitch = Number(this.cfg.pitch || 1.04);
      const preferred =
        voices.find((v) => /^en[-_]/i.test(v.lang) && /google|natural|online|zira|aria|samantha|david/i.test(v.name)) ||
        voices.find((v) => /^en[-_]US/i.test(v.lang)) ||
        voices.find((v) => /^en/i.test(v.lang));
      if (preferred) utterance.voice = preferred;

      let finished = false;
      const done = () => {
        if (finished) return;
        finished = true;
        if (token === this._speakToken) {
          clearTimeout(this._speakTimer);
          this._setSpeaking(false);
        }
      };
      utterance.onstart = () => {
        if (token === this._speakToken) this._setSpeaking(true);
      };
      utterance.onend = done;
      utterance.onerror = done;
      this._setSpeaking(true);
      synth.speak(utterance);
      clearTimeout(this._speakTimer);
      const startedAt = Date.now();
      const watchdog = () => {
        if (finished || token !== this._speakToken) return;
        if (synth.speaking && Date.now() - startedAt < 60000) {
          this._speakTimer = setTimeout(watchdog, 1000);
          return;
        }
        if (synth.speaking) {
          try {
            synth.cancel();
          } catch (e) {}
        }
        done();
      };
      this._speakTimer = setTimeout(watchdog, 1000);
      return true;
    } catch (e) {
      if (token === this._speakToken) this._setSpeaking(false);
      return false;
    }
  },

  stop() {
    this._speakToken += 1;
    clearTimeout(this._speakTimer);
    if ('speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch (e) {}
    }
    if (this._audio) {
      try {
        this._audio.pause();
      } catch (e) {}
      this._audio = null;
    }
    if (this._audioUrl) {
      try {
        URL.revokeObjectURL(this._audioUrl);
      } catch (e) {}
      this._audioUrl = null;
    }
    this._setSpeaking(false);
  },

  /* ----------------------------- listening ----------------------------- */
  supportsRecognition() {
    return !!SpeechRecognitionCtor();
  },

  _recognitionOnce() {
    return new Promise((resolve, reject) => {
      const SR = SpeechRecognitionCtor();
      if (!SR) {
        reject(new Error('Speech recognition is not supported in this browser.'));
        return;
      }
      let rec;
      try {
        rec = new SR();
      } catch (e) {
        reject(new Error('Speech recognition is not available in this browser.'));
        return;
      }
      rec.lang = 'en-US';
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.continuous = false;
      let settled = false;
      let heard = '';
      const finish = (fn, value) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        this._listenRec = null;
        fn(value);
      };
      const timer = setTimeout(() => {
        try {
          rec.abort();
        } catch (e) {}
        finish(reject, new Error('I did not hear anything. Tap the mic and try again.'));
      }, 12000);

      rec.onresult = (event) => {
        for (let i = 0; i < event.results.length; i++) {
          heard += event.results[i][0].transcript + ' ';
        }
      };
      rec.onerror = (event) => {
        const code = event?.error || 'unknown';
        if (code === 'not-allowed' || code === 'service-not-allowed') {
          finish(reject, new Error('Microphone access is blocked. Allow the microphone in your browser.'));
        } else if (code === 'no-speech') {
          finish(reject, new Error('I did not hear anything. Tap the mic and try again.'));
        } else if (code === 'network') {
          finish(reject, new Error('The browser speech service is offline. Install local speech-to-text for offline use.'));
        } else {
          finish(reject, new Error(`Voice input failed (${code}).`));
        }
      };
      rec.onend = () => {
        const text = heard.trim();
        if (text) finish(resolve, text);
        else finish(reject, new Error('I did not hear anything. Tap the mic and try again.'));
      };
      this._listenRec = rec;
      try {
        rec.start();
      } catch (e) {
        finish(reject, new Error('Voice input is already running.'));
      }
    });
  },

  async _mediaRecorderOnce() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      throw new Error('This browser has no microphone capture. Type your request instead.');
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      throw new Error('Microphone access is blocked or no microphone was found.');
    }
    return new Promise((resolve, reject) => {
      const chunks = [];
      let recorder;
      try {
        recorder = new MediaRecorder(stream);
      } catch (e) {
        stream.getTracks().forEach((t) => t.stop());
        reject(new Error('Recording is not supported in this browser.'));
        return;
      }
      recorder.ondataavailable = (evt) => {
        if (evt.data && evt.data.size) chunks.push(evt.data);
      };
      recorder.onerror = () => {
        stream.getTracks().forEach((t) => t.stop());
        reject(new Error('Recording failed.'));
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
        try {
          const data = await api.transcribe(blob);
          if (data.text) resolve(String(data.text).trim());
          else reject(new Error('I did not hear anything. Try again.'));
        } catch (err) {
          if (err.status === 503) {
            reject(new Error('Local speech-to-text is not installed. Install it with: pip install -r requirements-local.txt'));
          } else {
            reject(new Error(err.message || 'Transcription failed.'));
          }
        }
      };
      recorder.start();
      setTimeout(() => {
        if (recorder.state !== 'inactive') recorder.stop();
      }, 5000);
    });
  },

  async listenOnce() {
    if (this.supportsRecognition()) {
      return this._recognitionOnce();
    }
    return this._mediaRecorderOnce();
  },

  /* ----------------------------- wake word ----------------------------- */
  startWake() {
    if (!this.cfg.wake_enabled) {
      this._emitWakeStatus('off');
      return;
    }
    if (!SpeechRecognitionCtor()) {
      this._emitWakeStatus('unsupported');
      return;
    }
    this._wakeWanted = true;
    if (this._wakeRec || this._wakeTimer) return;
    this._startWakeRec();
  },

  _startWakeRec() {
    if (!this._wakeWanted) return;
    const SR = SpeechRecognitionCtor();
    if (!SR) return;
    let rec;
    try {
      rec = new SR();
    } catch (e) {
      this._emitWakeStatus('unsupported');
      return;
    }
    rec.lang = 'en-US';
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = (event) => {
      let text = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        text += event.results[i][0].transcript + ' ';
      }
      if (matchesWake(text, this.cfg.wake_phrase)) {
        this._stopWakeRec();
        this._wakeWanted = false;
        this._emitWakeStatus('detected');
        this.onWake?.();
      }
    };
    rec.onerror = (event) => {
      const code = event?.error || '';
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        this._wakeWanted = false;
        this._stopWakeRec();
        this._emitWakeStatus('blocked');
      } else if (code === 'network' || code === 'language-not-supported') {
        // The browser speech service is offline: stop retrying to avoid an error loop.
        this._wakeWanted = false;
        this._stopWakeRec();
        this._emitWakeStatus('unsupported');
      }
      // no-speech / aborted are handled by onend restart
    };
    rec.onend = () => {
      if (this._wakeRec !== rec) return;
      this._wakeRec = null;
      if (this._wakeWanted) {
        this._wakeTimer = setTimeout(() => {
          this._wakeTimer = null;
          this._startWakeRec();
        }, 450);
      }
    };
    this._wakeRec = rec;
    try {
      rec.start();
      this._emitWakeStatus('listening');
    } catch (e) {
      this._wakeRec = null;
    }
  },

  _stopWakeRec() {
    clearTimeout(this._wakeTimer);
    this._wakeTimer = null;
    const rec = this._wakeRec;
    this._wakeRec = null;
    if (rec) {
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      try {
        rec.abort();
      } catch (e) {}
    }
  },

  stopWake() {
    this._wakeWanted = false;
    this._stopWakeRec();
    this._emitWakeStatus(this.cfg.wake_enabled ? 'idle' : 'off');
  },

  stopAll() {
    this.stop();
    this.stopWake();
    if (this._listenRec) {
      try {
        this._listenRec.abort();
      } catch (e) {}
    }
  },
};
