/** Codi front-end controller: state, views, chat, voice, wake word and overlay wiring. */
import { api, connectEvents } from './api.js';
import * as V from './views.js';
import { voice } from './voice.js';

const $ = (id) => document.getElementById(id);
const panel = $('panel');
const mobilePanel = $('mobile-panel');
const overlayRoot = $('overlay-root');
const desktopShell = $('desktop-shell');
const mobileShell = $('mobile-shell');
const hintPill = $('hint-pill');
const toastEl = $('toast');
const mobileQuery = window.matchMedia('(max-width: 767px), (max-height: 500px)');
const isMobile = () => mobileQuery.matches;
const activePanel = () => (isMobile() ? mobilePanel : panel);

const state = {
  config: null,
  history: [],
  reminders: [],
  capabilities: null,
  system: null,
  view: 'widget',
  mobile: isMobile(),
  overlay: false,
  overlayRendered: false,
  listenToken: 0,
  busy: false,
  paused: false,
  listening: false,
  timerSeconds: 0,
  lastReply: '',
  lastUser: '',
  lastDuration: 0,
  wakeStatus: 'idle',
};

let toastTimer = null;
let clockTimer = null;
let listenTimer = null;

const HINTS = {
  widget: 'Say "Hey Codi"',
  listening: 'Esc to end voice',
  history: 'History',
  settings: 'Settings',
};

const WAKE_LABELS = {
  listening: 'Wake word: listening',
  idle: 'Wake word: on',
  off: 'Wake word: off',
  blocked: 'Wake word: allow mic',
  unsupported: 'Wake word: not supported',
  detected: 'Wake word: heard',
};

/* ------------------------------------------------------------------ */
/* Theme + small UI helpers                                           */
/* ------------------------------------------------------------------ */
function setTheme(theme) {
  document.documentElement.classList.toggle('dark', theme !== 'light');
  try {
    localStorage.setItem('codi-theme', theme === 'light' ? 'light' : 'dark');
  } catch (e) {}
}

function syncThemeIcons() {
  const isDark = document.documentElement.classList.contains('dark');
  document.querySelectorAll('.js-theme-icon').forEach((ic) => {
    ic.textContent = isDark ? 'light_mode' : 'dark_mode';
  });
}

function showToast(message, ms = 3600) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.classList.remove('hidden-toast');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.add('hidden-toast'), ms);
}

function updateClock() {
  const now = new Date();
  const time = now.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  const date = now.toLocaleDateString('en-US');
  if ($('menu-clock')) $('menu-clock').textContent = time;
  if ($('overlay-clock')) $('overlay-clock').textContent = time;
  if ($('overlay-date')) $('overlay-date').textContent = date;
}

function updateWakeChip() {
  const label = $('wake-chip-label');
  const dot = $('wake-dot');
  if (!label || !dot) return;
  const status = state.config && !state.config.wake_enabled ? 'off' : state.wakeStatus;
  label.textContent = WAKE_LABELS[status] || 'Wake word: ready';
  dot.className = 'w-2 h-2 rounded-full ' + (status === 'listening' ? 'bg-light-secondary dark:bg-dark-secondary' : status === 'blocked' || status === 'unsupported' ? 'bg-light-error dark:bg-dark-error' : 'bg-light-tertiary dark:bg-dark-tertiary');
}

function setStatus(kind) {
  const pill = $('codi-status-pill');
  const silent = !!state.config?.silent_mode;
  if (pill) {
    pill.textContent =
      kind === 'thinking'
        ? 'Thinking...'
        : kind === 'listening'
          ? 'Listening...'
          : kind === 'speaking'
            ? 'Speaking'
            : silent
              ? 'Silent'
              : 'Ready';
  }
}

/* ------------------------------------------------------------------ */
/* Render                                                             */
/* ------------------------------------------------------------------ */
function fillView(container, className) {
  container.className = className + (state.paused ? ' wf-paused' : '');
  if (state.view === 'listening') container.innerHTML = V.listeningView(state);
  else if (state.view === 'history') container.innerHTML = V.historyView(state);
  else if (state.view === 'settings') container.innerHTML = V.settingsView(state);
  else container.innerHTML = V.widgetView(state);
  syncThemeIcons();
  updateClock();
  updateWakeChip();
  bindPanel();
}

function render() {
  setTheme(state.config?.theme || 'dark');
  const mobile = isMobile();
  state.mobile = mobile;

  if (state.overlay) {
    desktopShell.hidden = true;
    mobileShell.hidden = true;
    overlayRoot.classList.remove('hidden');
    if (!state.overlayRendered) {
      overlayRoot.innerHTML = mobile ? V.androidOverlayView(state) : V.overlayView(state);
      state.overlayRendered = true;
    }
    syncOverlayDynamic();
    updateClock();
    syncThemeIcons();
    updateWakeChip();
    return;
  }

  overlayRoot.classList.add('hidden');
  overlayRoot.innerHTML = '';
  state.overlayRendered = false;

  if (mobile) {
    desktopShell.hidden = true;
    mobileShell.hidden = false;
    fillView(
      mobilePanel,
      'codi-mobile-panel w-full max-w-md mx-auto bg-light-surface dark:bg-dark-surface flex flex-col flex-1 min-h-0 px-page-margin py-gutter-lg gap-gutter-lg overflow-hidden'
    );
  } else {
    mobileShell.hidden = true;
    desktopShell.hidden = false;
    fillView(
      panel,
      'codi-panel w-full xl:w-[420px] shrink-0 rounded-xl bg-light-surface dark:bg-dark-surface border border-light-outline-variant dark:border-dark-outline-variant flex flex-col px-page-margin py-gutter-lg gap-gutter-lg overflow-hidden'
    );
  }

  if (hintPill) hintPill.textContent = HINTS[state.view] || HINTS.widget;
}

function syncOverlayDynamic() {
  const silent = !!state.config?.silent_mode;
  const transcript = state.listening
    ? 'Listening...'
    : state.lastReply || state.lastUser || 'Say "Hey Codi"';
  ['win-live-transcript', 'overlay-transcript'].forEach((id) => {
    const el = $(id);
    if (el) el.textContent = transcript;
  });
  ['btn-no-voice', 'btn-silent-mode'].forEach((id) => {
    const btn = $(id);
    if (btn) btn.setAttribute('aria-pressed', String(silent));
  });
  ['no-voice-label', 'silent-label'].forEach((id) => {
    const label = $(id);
    if (label) label.textContent = silent ? 'Voice off' : 'Voice on';
  });
  updateClock();
  const orb = $('win-orb-btn') || $('overlay-orb-btn');
  if (orb) orb.classList.toggle('wf-paused', state.paused);
}

/* ------------------------------------------------------------------ */
/* Settings                                                           */
/* ------------------------------------------------------------------ */
async function saveSettings(patch, opts = {}) {
  try {
    const res = await api.saveSettings(patch);
    state.config = res.config;
    if (res.capabilities) state.capabilities = res.capabilities;
    voice.configure(state.config, state.capabilities);
    setTheme(state.config.theme);
    syncThemeIcons();
    updateWakeChip();
    if (state.overlay) syncOverlayDynamic();
    if (opts.rerender) render();
    return true;
  } catch (err) {
    showToast(err.message || 'Could not save settings.');
    return false;
  }
}

async function toggleTheme() {
  const next = state.config?.theme === 'light' ? 'dark' : 'light';
  state.config.theme = next;
  setTheme(next);
  syncThemeIcons();
  if (state.view === 'settings' && !state.overlay) {
    const sw = $('switch-dark-mode');
    if (sw) {
      sw.setAttribute('aria-checked', String(next === 'dark'));
      paintToggle(sw, next === 'dark');
    }
  }
  await saveSettings({ theme: next });
}

async function toggleSilent() {
  const next = !state.config.silent_mode;
  await saveSettings({ silent_mode: next }, { rerender: state.view === 'widget' && !state.overlay });
  if (state.overlay) syncOverlayDynamic();
  setStatus('idle');
}

function paintToggle(btn, on) {
  btn.setAttribute('aria-checked', String(on));
  btn.classList.toggle('bg-light-secondary', on);
  btn.classList.toggle('dark:bg-dark-secondary', on);
  btn.classList.toggle('border-light-secondary', on);
  btn.classList.toggle('dark:border-dark-secondary', on);
  btn.classList.toggle('justify-end', on);
  btn.classList.toggle('justify-start', !on);
  btn.classList.toggle('bg-light-surface-container-high', !on);
  btn.classList.toggle('dark:bg-dark-surface-container-high', !on);
  btn.classList.toggle('border-light-outline-variant', !on);
  btn.classList.toggle('dark:border-dark-outline-variant', !on);
  const knob = btn.querySelector('span');
  if (knob) {
    knob.classList.toggle('bg-light-on-secondary', on);
    knob.classList.toggle('dark:bg-dark-on-secondary', on);
    knob.classList.toggle('bg-light-on-surface-variant', !on);
    knob.classList.toggle('dark:bg-dark-on-surface-variant', !on);
  }
}

async function onToggleSetting(btn) {
  const setting = btn.dataset.setting;
  if (setting === 'dark_mode') {
    await toggleTheme();
    return;
  }
  const on = btn.getAttribute('aria-checked') === 'true';
  const next = !on;
  paintToggle(btn, next);
  await saveSettings({ [setting]: next });
  if (setting === 'wake_enabled') {
    if (next) {
      state.wakeStatus = 'idle';
      voice.startWake();
    } else {
      voice.stopWake();
    }
  }
  if (setting === 'silent_mode') setStatus('idle');
  // Refresh the whole card (persona summary chip, capability rows) without losing the clicked toggle.
  if (!state.overlay) render();
}

/* ------------------------------------------------------------------ */
/* Panel binding                                                      */
/* ------------------------------------------------------------------ */
function bindPanel() {
  if (state.view === 'widget') {
    $('text-ask-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const input = $('text-ask-input');
      const text = input?.value.trim();
      if (!text) return;
      input.value = '';
      sendPrompt(text, 'text');
    });
    $('btn-mic')?.addEventListener('click', () => openListening());
    $('btn-voice-toggle')?.addEventListener('click', () => toggleSilent());
    $('btn-replay')?.addEventListener('click', () => {
      if (state.lastReply) voice.speak(state.lastReply);
      else showToast('Ask Codi something first.');
    });
  }

  if (state.view === 'listening') {
    $('btn-pause-listen')?.addEventListener('click', togglePause);
  }

  if (state.view === 'history') {
    const search = $('transcript-search');
    search?.addEventListener('input', applyHistoryFilters);
    document.querySelectorAll('.filter-chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        document.querySelectorAll('.filter-chip').forEach((c) => setFilterChip(c, c === chip));
        applyHistoryFilters();
      });
    });
  }

  if (state.view === 'settings') {
    document.querySelectorAll('.persona-card').forEach((card) => {
      card.addEventListener('click', async () => {
        const persona = card.dataset.persona;
        const pitch = Number(card.dataset.pitch);
        const rate = Number(card.dataset.rate);
        await saveSettings({ persona, pitch, rate }, { rerender: true });
        voice.speak(`Hi, I'm Codi in ${persona} mode.`);
      });
    });

    const slider = $('rate-slider');
    slider?.addEventListener('input', () => {
      const value = Number(slider.value);
      if ($('rate-value')) $('rate-value').textContent = `${value.toFixed(2)}x`;
      const summary = $('active-persona-summary');
      if (summary) summary.textContent = `${state.config.persona} / ${value.toFixed(2)}x`;
      state.config.rate = value;
      voice.configure(state.config, state.capabilities);
    });
    slider?.addEventListener('change', () => saveSettings({ rate: Number(slider.value) }));

    document.querySelectorAll('.toggle-btn').forEach((btn) => {
      btn.addEventListener('click', () => onToggleSetting(btn));
    });

    $('llm-provider')?.addEventListener('change', async (e) => {
      await saveSettings({ llm: { provider: e.target.value } }, { rerender: true });
    });

    $('wake-phrase-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const value = ($('wake-phrase-input')?.value || '').trim().toLowerCase();
      if (!value) {
        showToast('Enter a wake phrase, for example "hey codi".');
        return;
      }
      if (await saveSettings({ wake_phrase: value }, { rerender: true })) {
        showToast(`Wake phrase saved: "${value}".`);
        if (state.config?.wake_enabled) {
          voice.stopWake();
          voice.startWake();
        }
      }
    });

    const wireKeyForm = (formId, inputId, field, label) => {
      $(formId)?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const value = $(inputId)?.value.trim();
        if (!value) {
          showToast(`Enter a ${label} API key first.`);
          return;
        }
        if (await saveSettings({ llm: { [field]: value } }, { rerender: true })) {
          showToast(`${label} API key saved.`);
        }
      });
    };
    wireKeyForm('gemini-key-form', 'gemini-key-input', 'gemini_api_key', 'Gemini');
    wireKeyForm('groq-key-form', 'groq-key-input', 'groq_api_key', 'Groq');

    document.querySelectorAll('[data-clear-key]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const label = btn.dataset.clearKey === 'gemini' ? 'Gemini' : 'Groq';
        const field = btn.dataset.clearKey === 'gemini' ? 'gemini_api_key' : 'groq_api_key';
        if (await saveSettings({ llm: { [field]: '' } }, { rerender: true })) {
          showToast(`${label} API key cleared.`);
        }
      });
    });

    $('btn-test-voice')?.addEventListener('click', () => {
      voice.speak(`Hi, I'm Codi in ${state.config.persona} mode.`);
    });

    $('btn-clear-history')?.addEventListener('click', async () => {
      try {
        await api.clearHistory();
        state.history = [];
        state.lastReply = '';
        state.lastUser = '';
        if ($('clear-history-label')) $('clear-history-label').textContent = 'History cleared';
        showToast('History cleared.');
      } catch (err) {
        showToast(err.message || 'Could not clear history.');
      }
    });
  }
}

function setFilterChip(chip, selected) {
  chip.setAttribute('aria-pressed', String(selected));
  const base = ['inline-flex', 'items-center', 'gap-gutter-xs', 'px-gutter-lg', 'py-gutter-xs', 'rounded-full', 'border'];
  const on = ['bg-light-primary', 'dark:bg-dark-primary', 'text-light-on-primary', 'dark:text-dark-on-primary', 'border-light-primary', 'dark:border-dark-primary'];
  const off = ['bg-light-surface-container-low', 'dark:bg-dark-surface-container-low', 'text-light-on-surface', 'dark:text-dark-on-surface', 'border-light-outline-variant', 'dark:border-dark-outline-variant'];
  chip.className = [...base, ...(selected ? on : off), 'transition-transform', 'duration-state-change', 'ease-state-change', 'active:scale-95'].join(' ');
}

function applyHistoryFilters() {
  const query = ($('transcript-search')?.value || '').trim().toLowerCase();
  const activeChip = document.querySelector('.filter-chip[aria-pressed="true"]');
  const mode = activeChip?.dataset.filter || 'all';
  document.querySelectorAll('.transcript-turn').forEach((turn) => {
    const modeOk = mode === 'all' || turn.dataset.mode === mode;
    const textOk = !query || turn.textContent.toLowerCase().includes(query);
    turn.hidden = !(modeOk && textOk);
  });
}

/* ------------------------------------------------------------------ */
/* Chat                                                               */
/* ------------------------------------------------------------------ */
async function sendPrompt(text, mode = 'text') {
  const clean = String(text || '').trim();
  if (!clean || state.busy) return false;
  state.busy = true;
  state.lastUser = clean;
  const heard = $('user-heard-line');
  if (heard) {
    heard.textContent = `"${clean}"`;
    heard.hidden = false;
  }
  if (state.view === 'listening') {
    const t = $('live-transcript-text');
    if (t) t.textContent = `"${clean}"`;
  }
  setStatus('thinking');
  try {
    const res = await api.chat(clean, mode);
    applyTurn(res);
    return true;
  } catch (err) {
    showToast(err.message || 'Codi could not answer.');
    return false;
  } finally {
    state.busy = false;
    setStatus(voice.speaking ? 'speaking' : 'idle');
  }
}

function applyTurn(res) {
  const turn = res.turn;
  if (!turn) return;
  if (!state.history.some((t) => t.id === turn.id)) state.history.push(turn);
  if (Array.isArray(res.reminders)) state.reminders = res.reminders;
  state.lastReply = turn.reply;
  state.lastUser = turn.user;
  state.lastDuration = turn.duration || 0;

  if (state.overlay) {
    syncOverlayDynamic();
  } else if (state.view === 'history') {
    render();
  } else if (state.view === 'listening') {
    const t = $('live-transcript-text');
    if (t) t.textContent = `"${turn.user}"`;
    const a = $('live-codi-answer');
    if (a) a.textContent = `Codi: ${turn.reply}`;
  } else {
    const reply = $('codi-reply-text');
    if (reply) reply.textContent = turn.reply;
    const dur = $('reply-duration');
    if (dur) dur.textContent = V.formatDuration(turn.duration);
    const heard = $('user-heard-line');
    if (heard) {
      heard.textContent = `"${turn.user}"`;
      heard.hidden = false;
    }
  }

  // Silent text-only replies stay silent until chat history has been clicked.
  if (res.speak) voice.speak(turn.reply);
}

/* ------------------------------------------------------------------ */
/* History / voice views                                              */
/* ------------------------------------------------------------------ */
async function openHistory() {
  stopListeningTimers();
  state.listenToken += 1;
  state.listening = false;
  state.paused = false;
  voice.stopAll();
  try {
    const res = await api.openHistory();
    state.config = res.config;
    if (Array.isArray(res.history)) {
      // Keep turns added while the history request was in flight.
      const merged = res.history.slice();
      for (const turn of state.history) {
        if (!merged.some((m) => m.id === turn.id)) merged.push(turn);
      }
      state.history = merged;
    }
    voice.configure(state.config, state.capabilities);
  } catch (err) {
    showToast(err.message || 'Could not open chat history.');
    return;
  }
  state.view = 'history';
  state.overlay = false;
  render();
  setStatus('idle');
}

function startListeningTimers() {
  stopListeningTimers();
  listenTimer = setInterval(() => {
    if (state.view !== 'listening' || state.paused) return;
    state.timerSeconds += 1;
    const el = $('live-timer');
    if (el) el.textContent = V.formatDuration(state.timerSeconds);
  }, 1000);
}

function stopListeningTimers() {
  clearInterval(listenTimer);
  listenTimer = null;
}

function restartWake() {
  if (state.config?.wake_enabled && !state.overlay) voice.startWake();
}

function nextListenToken() {
  state.listenToken += 1;
  return state.listenToken;
}

async function openListening() {
  voice.stop();
  const token = nextListenToken();
  state.view = 'listening';
  state.overlay = false;
  state.paused = false;
  state.listening = true;
  state.timerSeconds = 0;
  render();
  startListeningTimers();
  listenLoop(token);
}

function waitUntilQuiet(ms = 20000) {
  // Wait for Codi to finish speaking so the microphone does not hear its own reply.
  return new Promise((resolve) => {
    const start = Date.now();
    const tick = () => {
      if (!voice.speaking || !state.listening || state.paused || Date.now() - start > ms) {
        resolve();
        return;
      }
      setTimeout(tick, 150);
    };
    setTimeout(tick, 200);
  });
}

async function listenLoop(token = state.listenToken) {
  while (state.listening && !state.paused && token === state.listenToken) {
    setStatus('listening');
    const statusText = $('live-status-text');
    if (statusText) statusText.textContent = 'Listening';
    voice.stopWake();
    let text = '';
    try {
      text = await voice.listenOnce();
    } catch (err) {
      if (token !== state.listenToken) return;
      if (state.listening && !state.paused) {
        showToast(err.message || 'Voice input is not available here.');
      }
      break;
    }
    if (token !== state.listenToken) return;
    if (text && text.trim()) {
      const sent = await sendPrompt(text.trim(), 'voice');
      if (token !== state.listenToken) return;
      if (!sent) showToast('Codi is still answering. Please repeat that.', 2600);
      if (voice.speaking) await waitUntilQuiet();
      if (token !== state.listenToken) return;
    } else {
      break;
    }
    if (state.view !== 'listening') break;
  }
  if (token !== state.listenToken) return;
  if (state.view === 'listening' && !state.paused) {
    // Loop ended because of an error or silence: pause the view so the timer stops
    // and the play button retries listening.
    state.listening = false;
    state.paused = true;
    const btn = $('btn-pause-listen');
    const icon = $('icon-pause-listen');
    const statusText = $('live-status-text');
    if (btn) btn.setAttribute('aria-pressed', 'true');
    if (icon) icon.textContent = 'play_arrow';
    if (statusText) statusText.textContent = 'Paused';
    activePanel().classList.add('wf-paused');
    setStatus('idle');
    updateWakeChip();
  }
  restartWake();
}

function togglePause() {
  const next = !state.paused;
  state.paused = next;
  state.listening = !next;
  const btn = $('btn-pause-listen');
  const icon = $('icon-pause-listen');
  const statusText = $('live-status-text');
  if (btn) btn.setAttribute('aria-pressed', String(next));
  if (icon) icon.textContent = next ? 'play_arrow' : 'pause';
  if (statusText) statusText.textContent = next ? 'Paused' : 'Listening';
  activePanel().classList.toggle('wf-paused', next);
  nextListenToken();
  if (next) {
    voice.stopWake();
    voice.stop();
    try {
      voice._listenRec?.abort();
    } catch (e) {}
  } else {
    listenLoop(state.listenToken);
  }
  updateWakeChip();
}

async function endListening() {
  nextListenToken();
  state.listening = false;
  state.paused = false;
  stopListeningTimers();
  voice.stopAll();
  state.view = 'widget';
  render();
  restartWake();
  setStatus('idle');
}

async function overlayCapture() {
  if (state.busy) return;
  const transcriptEl = $('win-live-transcript');
  if (transcriptEl) transcriptEl.textContent = 'Listening...';
  voice.stopWake();
  try {
    const text = await voice.listenOnce();
    if (text && text.trim()) {
      const sent = await sendPrompt(text.trim(), 'voice');
      if (!sent) showToast('Codi is still answering. Please repeat that.', 2600);
    } else if (transcriptEl) {
      syncOverlayDynamic();
    }
  } catch (err) {
    showToast(err.message || 'Voice input is not available here.');
    syncOverlayDynamic();
  } finally {
    restartWake();
  }
}

/* ------------------------------------------------------------------ */
/* Actions + shell                                                    */
/* ------------------------------------------------------------------ */
async function handleAction(action, el) {
  if (action === 'history') {
    openHistory();
  } else if (action === 'back' || action === 'home') {
    if (state.view === 'listening') {
      endListening();
    } else {
      state.view = 'widget';
      state.overlay = false;
      render();
      restartWake();
      setStatus('idle');
    }
  } else if (action === 'end-listening') {
    endListening();
  } else if (action === 'settings') {
    stopListeningTimers();
    nextListenToken();
    state.listening = false;
    state.paused = false;
    voice.stopWake();
    state.view = 'settings';
    state.overlay = false;
    render();
    restartWake();
  } else if (action === 'listening') {
    openListening();
  } else if (action === 'overlay') {
    openOverlay();
  } else if (action === 'stop-voice') {
    voice.stop();
    setStatus('idle');
  } else if (action === 'toggle-theme') {
    toggleTheme();
  } else if (action === 'cancel-reminder') {
    try {
      const res = await api.cancelReminder(el.dataset.id);
      state.reminders = res.reminders || [];
      render();
      showToast('Reminder cancelled.');
    } catch (err) {
      showToast(err.message || 'Could not cancel the reminder.');
    }
  }
}

function openOverlay() {
  stopListeningTimers();
  nextListenToken();
  state.listening = false;
  state.paused = false;
  voice.stopWake();
  state.overlay = true;
  state.overlayRendered = false;
  render();
}

function closeOverlay() {
  state.overlay = false;
  render();
  restartWake();
}

function bindShell() {
  $('btn-open-overlay')?.addEventListener('click', openOverlay);

  document.addEventListener('click', (event) => {
    const actionEl = event.target.closest('[data-action]');
    if (actionEl) {
      event.preventDefault();
      handleAction(actionEl.dataset.action, actionEl);
      return;
    }
    const chip = event.target.closest('.prompt-chip');
    if (chip && chip.dataset.prompt) {
      sendPrompt(chip.dataset.prompt, 'text');
      return;
    }
    const play = event.target.closest('.play-btn');
    if (play && play.dataset.speak) {
      voice.speak(play.dataset.speak);
    }
  });

  overlayRoot.addEventListener('click', (event) => {
    if (event.target.closest('#win-orb-btn, #tray-orb-btn, #overlay-orb-btn')) {
      overlayCapture();
      return;
    }
    if (event.target.closest('#btn-no-voice, #btn-silent-mode')) {
      toggleSilent();
      return;
    }
    if (event.target.closest('#btn-overlay-home')) {
      closeOverlay();
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    if (state.view === 'listening') endListening();
    else if (state.overlay) closeOverlay();
  });

  document.addEventListener('pointerdown', () => {
    if (!state.config?.wake_enabled) return;
    if (state.overlay) return;
    if (state.view === 'listening' && state.listening && !state.paused) return;
    if (state.wakeStatus === 'listening' || state.wakeStatus === 'unsupported') return;
    voice.startWake();
  });
}

/* ------------------------------------------------------------------ */
/* Server events                                                      */
/* ------------------------------------------------------------------ */
function onServerEvent(evt) {
  if (!evt || !evt.type) return;
  if (evt.type === 'turn' && evt.turn) {
    const turn = evt.turn;
    if (state.history.some((t) => t.id === turn.id)) return;
    state.history.push(turn);
    state.lastReply = turn.reply;
    state.lastUser = turn.user;
    state.lastDuration = turn.duration || 0;
    if (state.overlay) syncOverlayDynamic();
    else if (state.view === 'history') render();
    else if (state.view === 'widget') {
      const reply = $('codi-reply-text');
      if (reply) reply.textContent = turn.reply;
      const heard = $('user-heard-line');
      if (heard) {
        heard.textContent = `"${turn.user}"`;
        heard.hidden = false;
      }
      const dur = $('reply-duration');
      if (dur) dur.textContent = V.formatDuration(turn.duration);
    } else if (state.view === 'listening') {
      const t = $('live-transcript-text');
      if (t) t.textContent = `"${turn.user}"`;
      const a = $('live-codi-answer');
      if (a) a.textContent = `Codi: ${turn.reply}`;
    }
  } else if (evt.type === 'reminder_fired' && evt.reminder) {
    state.reminders = state.reminders.filter((r) => r.id !== evt.reminder.id);
    showToast(evt.message || 'Reminder!', 8000);
    if (state.config && !state.config.silent_mode && state.config.auto_read) voice.speak(evt.message || 'Reminder!');
    if (state.overlay) {
      state.overlayRendered = false;
      render();
    } else if (state.view === 'settings') {
      render();
    }
  } else if (evt.type === 'reminders') {
    state.reminders = evt.reminders || [];
    if (!state.overlay && state.view === 'settings') render();
  } else if (evt.type === 'history_cleared') {
    state.history = [];
    state.lastReply = '';
    state.lastUser = '';
    if (!state.overlay && (state.view === 'history' || state.view === 'widget')) render();
  } else if (evt.type === 'config' && evt.config) {
    state.config = evt.config;
    voice.configure(state.config, state.capabilities);
    setTheme(state.config.theme);
    syncThemeIcons();
    updateWakeChip();
    if (state.overlay) syncOverlayDynamic();
  } else if (evt.type === 'wake') {
    if (!state.overlay && !(state.view === 'listening' && state.listening && !state.paused)) {
      showToast('Heard "Hey Codi".', 2000);
      openListening();
    }
  }
}

/* ------------------------------------------------------------------ */
/* Boot                                                               */
/* ------------------------------------------------------------------ */
async function init() {
  try {
    const snapshot = await api.state();
    state.config = snapshot.config;
    state.history = snapshot.history || [];
    state.reminders = snapshot.reminders || [];
    state.capabilities = snapshot.capabilities;
    state.system = snapshot.system;
    const last = state.history[state.history.length - 1];
    if (last) {
      state.lastReply = last.reply;
      state.lastUser = last.user;
      state.lastDuration = last.duration || 0;
    }
  } catch (err) {
    showToast('Cannot reach the Codi backend. Start it with: python -m codi', 6000);
  }

  voice.configure(state.config || {}, state.capabilities);
  voice.onSpeaking = (speaking) => setStatus(speaking ? 'speaking' : state.busy ? 'thinking' : 'idle');
  voice.onWake = () => {
    if (state.view === 'listening' && state.listening && !state.paused) return;
    showToast('Heard "Hey Codi".', 2000);
    openListening();
  };
  voice.onWakeStatus = (status) => {
    state.wakeStatus = status;
    updateWakeChip();
  };

  setTheme(state.config?.theme || 'dark');
  bindShell();
  render();
  updateClock();
  clockTimer = setInterval(updateClock, 15000);
  connectEvents(onServerEvent, () => {});

  // Switch between the desktop shell and the phone shell when the window changes size.
  let wasMobile = isMobile();
  const onViewportChange = () => {
    const nowMobile = isMobile();
    if (nowMobile === wasMobile) return;
    wasMobile = nowMobile;
    state.mobile = nowMobile;
    state.overlayRendered = false;
    render();
  };
  if (mobileQuery.addEventListener) mobileQuery.addEventListener('change', onViewportChange);
  else if (mobileQuery.addListener) mobileQuery.addListener(onViewportChange);

  if (state.config?.wake_enabled) {
    voice.startWake();
  }
}

function registerServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  const register = () => navigator.serviceWorker.register('/sw.js').catch(() => {});
  if (document.readyState === 'complete') register();
  else window.addEventListener('load', register, { once: true });
}

init();
registerServiceWorker();
