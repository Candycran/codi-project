/**
 * View templates adapted from the Stitch exports:
 *  - widgetView      <- codi_ai_desktop_widget
 *  - listeningView   <- codi_ai_listening_desktop
 *  - historyView     <- codi_ai_chat_history_desktop
 *  - settingsView    <- codi_ai_settings_voice_desktop
 *  - overlayView     <- codi_ai_windows_11_overlay
 *  - androidOverlayView <- codi_ai_android_system_overlay (bottom sheet on phones)
 */

export function esc(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const ORB = '/static/assets/orb.png';

const ICON = (name, cls = 'text-title-lg') =>
  `<span class="material-symbols-outlined ${cls}" aria-hidden="true">${name}</span>`;

const DOT = 'transition-transform duration-state-change ease-state-change active:scale-95';

function themeButton() {
  return `<button data-action="toggle-theme" data-component-id="button-icon" type="button" aria-label="Toggle light or dark mode" class="js-theme-toggle inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
    <span class="js-theme-icon material-symbols-outlined text-title-lg" aria-hidden="true">light_mode</span>
  </button>`;
}

function settingsButton() {
  return `<button data-action="settings" data-component-id="button-icon" type="button" aria-label="Settings" class="inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
    ${ICON('tune')}
  </button>`;
}

export function formatDuration(seconds) {
  const s = Math.max(0, Math.round(seconds || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/* ------------------------------------------------------------------ */
/* Desktop widget (home)                                              */
/* ------------------------------------------------------------------ */
export function widgetView(state) {
  const cfg = state.config || {};
  const silent = !!cfg.silent_mode;
  const lastReply = state.lastReply || 'No messages yet.';
  const duration = state.lastDuration ? formatDuration(state.lastDuration) : '';
  const statusLabel = silent ? 'Silent' : 'Ready';
  return `
  <header class="flex items-center justify-between gap-gutter-sm">
    <button data-action="history" data-component-id="button-icon" type="button" aria-label="Open history" class="inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
      ${ICON('history')}
    </button>

    ${
      state.mobile
        ? `<button data-action="overlay" type="button" aria-label="Open voice overlay" class="flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
      <span class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Codi</span>
      <span id="codi-status-pill" class="font-label text-label-sm text-light-primary dark:text-dark-primary">${statusLabel}</span>
    </button>`
        : `<div class="flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant">
      <span class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Codi</span>
      <span id="codi-status-pill" class="font-label text-label-sm text-light-primary dark:text-dark-primary">${statusLabel}</span>
    </div>`
    }

    <div class="flex items-center gap-gutter-xs">
      ${themeButton()}
      <button id="btn-voice-toggle" data-component-id="button-icon" type="button" aria-label="Toggle silent mode" title="Silent mode" aria-pressed="${silent}" class="inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-primary dark:text-dark-primary border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
        <span id="icon-voice-toggle" class="material-symbols-outlined text-title-lg" aria-hidden="true">${silent ? 'volume_off' : 'volume_up'}</span>
      </button>
      ${settingsButton()}
    </div>
  </header>

  <main class="flex-1 flex flex-col justify-center gap-gutter-xl py-gutter-md min-h-0 overflow-y-auto codi-scroll">
    <section class="flex flex-col items-center text-center gap-gutter-sm px-gutter-md" aria-label="Prompt">
      <h1 id="stage-headline" class="font-headline text-display-lg-mobile text-light-on-surface dark:text-dark-on-surface text-balance">Ask Codi.</h1>
      <p id="user-heard-line" class="font-body text-body-md text-light-primary dark:text-dark-primary text-pretty" ${state.lastUser ? '' : 'hidden'}>${state.lastUser ? `"${esc(state.lastUser)}"` : ''}</p>
    </section>

    <article id="reply-card" data-component-id="card-elevated" class="w-full rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-md">
      <header class="flex items-center justify-between gap-gutter-sm">
        <span class="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Codi</span>
        <div class="flex items-center gap-gutter-sm">
          <span id="reply-duration" class="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${duration}</span>
          <button id="btn-replay" type="button" class="px-gutter-md py-gutter-xs rounded-full bg-light-secondary dark:bg-dark-secondary text-light-on-secondary dark:text-dark-on-secondary border border-light-secondary dark:border-dark-secondary font-label text-label-sm ${DOT}">Replay</button>
        </div>
      </header>
      <p id="codi-reply-text" class="font-body text-body-lg text-light-on-surface dark:text-dark-on-surface text-pretty">${esc(lastReply)}</p>
    </article>

    <section class="w-full flex flex-wrap items-center justify-center gap-gutter-sm" aria-label="Suggested prompts">
      <button data-prompt="Brief my day" type="button" class="prompt-chip px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">Brief my day</button>
      <button data-prompt="What time is it?" type="button" class="prompt-chip px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">Time &amp; date</button>
      <button data-prompt="Set a timer for 5 minutes" type="button" class="prompt-chip px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">5-minute timer</button>
    </section>

    <p id="silent-hint" class="text-center font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant" ${silent ? '' : 'hidden'}>
      Text-only until you open chat history.
    </p>
  </main>

  <footer class="w-full flex flex-col items-center gap-gutter-md pt-gutter-xs">
    <form id="text-ask-form" class="w-full flex items-center gap-gutter-sm rounded-full bg-light-surface-container dark:bg-dark-surface-container border border-light-primary dark:border-dark-primary px-gutter-md py-gutter-xs">
      <input id="text-ask-input" type="text" autocomplete="off" placeholder="Message Codi" aria-label="Message Codi" class="flex-1 bg-transparent border-0 p-0 font-body text-body-md text-light-on-surface dark:text-dark-on-surface placeholder:text-light-on-surface-variant dark:placeholder:text-dark-on-surface-variant focus:ring-0 focus:outline-none">
      <button id="btn-mic" type="button" aria-label="Speak to Codi" title="Speak" class="inline-flex items-center justify-center w-9 h-9 rounded-full bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary ${DOT}">
        <span id="mic-icon" class="material-symbols-outlined text-title-md" aria-hidden="true">mic</span>
      </button>
    </form>

    <div class="w-full flex items-center justify-between gap-gutter-md px-gutter-sm">
      <button data-action="listening" type="button" class="px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">Voice</button>

      <button id="btn-orb-tap" data-action="listening" type="button" aria-label="Start voice" class="orb-idle relative w-16 h-16 rounded-full overflow-hidden border border-light-primary dark:border-dark-primary bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest ${DOT}">
        <img src="${ORB}" alt="" class="w-full h-full object-cover">
        <span class="sr-only">Start voice</span>
      </button>

      <button id="btn-stop-voice" data-action="stop-voice" type="button" class="px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">Stop</button>
    </div>
  </footer>`;
}

/* ------------------------------------------------------------------ */
/* Active listening                                                   */
/* ------------------------------------------------------------------ */
export function listeningView(state) {
  return `
  <header class="flex items-center justify-between gap-gutter-sm">
    <button data-action="back" data-component-id="button-icon" type="button" aria-label="Close voice" class="inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
      ${ICON('close')}
    </button>

    <div class="inline-flex items-center gap-gutter-sm px-gutter-lg py-gutter-xs rounded-full bg-light-surface-container dark:bg-dark-surface-container border border-light-primary dark:border-dark-primary">
      <span id="live-status-text" class="font-label text-label-sm text-light-on-surface dark:text-dark-on-surface">${state.paused ? 'Paused' : 'Listening'}</span>
      <span id="live-timer" class="font-mono text-mono-sm text-light-primary dark:text-dark-primary tabular-nums">${formatDuration(state.timerSeconds || 0)}</span>
    </div>

    <div class="flex items-center gap-gutter-xs">
      ${themeButton()}
      ${settingsButton()}
    </div>
  </header>

  <main class="flex-1 flex flex-col items-center justify-center gap-gutter-xl min-h-0 overflow-y-auto codi-scroll">
    <div class="relative flex items-center justify-center w-44 h-44 shrink-0">
      <div class="pulse-outer absolute inset-0 rounded-full bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-primary dark:border-dark-primary"></div>
      <div class="relative z-10 w-36 h-36 rounded-full overflow-hidden border border-light-primary dark:border-dark-primary bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest">
        <img src="${ORB}" alt="" class="w-full h-full object-cover">
      </div>
    </div>

    <article data-component-id="card-elevated" class="w-full rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-sm">
      <span class="font-label text-label-sm text-light-primary dark:text-dark-primary">Live transcript</span>
      <p id="live-transcript-text" class="font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface text-pretty">${state.lastUser ? `"${esc(state.lastUser)}"` : state.paused ? 'Paused' : 'Listening...'}</p>
      <p id="live-codi-answer" class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant text-pretty">${state.lastReply ? `Codi: ${esc(state.lastReply)}` : ''}</p>
    </article>
  </main>

  <footer class="w-full pt-gutter-sm">
    <div class="flex items-center justify-between gap-gutter-md rounded-full bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant px-gutter-lg py-gutter-sm">
      <button id="btn-pause-listen" type="button" aria-label="${state.paused ? 'Resume listening' : 'Pause listening'}" aria-pressed="${state.paused}" class="inline-flex items-center justify-center w-12 h-12 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
        <span id="icon-pause-listen" class="material-symbols-outlined text-title-md" aria-hidden="true">${state.paused ? 'play_arrow' : 'pause'}</span>
      </button>

      <button data-action="end-listening" type="button" class="flex-1 h-12 inline-flex items-center justify-center px-gutter-xl rounded-full bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border border-light-primary dark:border-dark-primary font-label text-label-lg ${DOT}">End voice</button>

      <button data-action="history" type="button" aria-label="Open history" class="inline-flex items-center justify-center w-12 h-12 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
        ${ICON('history', 'text-title-md')}
      </button>
    </div>
  </footer>`;
}

/* ------------------------------------------------------------------ */
/* Chat history                                                       */
/* ------------------------------------------------------------------ */
export function turnHTML(turn) {
  const isVoice = turn.mode === 'voice';
  return `
  <div class="transcript-turn flex flex-col gap-gutter-sm" data-mode="${isVoice ? 'voice' : 'text'}" data-id="${esc(turn.id)}">
    <span class="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">${esc(turn.time_label || '')} / ${isVoice ? 'Voice' : 'Text'}</span>

    <div class="self-end max-w-[85%] rounded-lg bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary px-gutter-lg py-gutter-md">
      <p class="font-body text-body-md text-pretty">${esc(turn.user)}</p>
    </div>

    <article data-component-id="card-elevated" class="w-full rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-sm">
      <header class="flex items-center justify-between gap-gutter-sm">
        <span class="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Codi</span>
        <button type="button" data-speak="${esc(turn.reply)}" class="play-btn px-gutter-md py-gutter-xs rounded-full bg-light-secondary dark:bg-dark-secondary text-light-on-secondary dark:text-dark-on-secondary border border-light-secondary dark:border-dark-secondary font-label text-label-sm ${DOT}">Play ${formatDuration(turn.duration)}</button>
      </header>
      <p class="font-body text-body-md text-light-on-surface dark:text-dark-on-surface text-pretty">${esc(turn.reply)}</p>
    </article>
  </div>`;
}

export function historyView(state) {
  const count = state.history.length;
  const turns = count
    ? state.history.map(turnHTML).join('')
    : `<p class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant text-center py-gutter-xl">No history yet.</p>`;
  const chipBase = 'filter-chip inline-flex items-center px-gutter-lg py-gutter-xs rounded-full border font-label text-label-sm';
  return `
  <header class="flex items-center justify-between gap-gutter-sm">
    <div class="flex items-center gap-gutter-sm">
      <button data-action="back" type="button" aria-label="Back to Codi" class="inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
        ${ICON('arrow_back')}
      </button>
      <div class="flex flex-col">
        <h1 class="font-headline text-title-lg text-light-on-surface dark:text-dark-on-surface">History</h1>
        <span id="history-count" class="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">${count} ${count === 1 ? 'message' : 'messages'}</span>
      </div>
    </div>
    <div class="flex items-center gap-gutter-xs">
      ${themeButton()}
      ${settingsButton()}
    </div>
  </header>

  <section class="flex flex-col gap-gutter-md" aria-label="Filter history">
    <label class="w-full">
      <span class="sr-only">Search history</span>
      <div class="flex items-center gap-gutter-sm rounded-full bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant px-gutter-lg py-gutter-sm focus-within:border-light-primary dark:focus-within:border-dark-primary">
        ${ICON('search', 'text-title-md text-light-on-surface-variant dark:text-dark-on-surface-variant')}
        <input id="transcript-search" type="search" placeholder="Search history" class="w-full bg-transparent border-0 p-0 font-body text-body-md text-light-on-surface dark:text-dark-on-surface placeholder:text-light-on-surface-variant dark:placeholder:text-dark-on-surface-variant focus:ring-0 focus:outline-none">
      </div>
    </label>

    <div class="flex items-center gap-gutter-sm">
      <button type="button" data-filter="all" aria-pressed="true" class="${chipBase} ${DOT} bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border-light-primary dark:border-dark-primary">All</button>
      <button type="button" data-filter="voice" aria-pressed="false" class="${chipBase} ${DOT} bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border-light-outline-variant dark:border-dark-outline-variant">Voice</button>
      <button type="button" data-filter="text" aria-pressed="false" class="${chipBase} ${DOT} bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border-light-outline-variant dark:border-dark-outline-variant">Text</button>
    </div>
  </section>

  <main id="transcript-feed" class="flex-1 flex flex-col gap-gutter-lg overflow-y-auto codi-scroll min-h-0 pr-gutter-xs">
    ${turns}
  </main>

  <footer class="w-full pt-gutter-sm">
    <button data-action="listening" type="button" class="w-full h-12 inline-flex items-center justify-center px-gutter-xl rounded-full bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border border-light-primary dark:border-dark-primary font-label text-label-lg ${DOT}">Start voice</button>
  </footer>`;
}

/* ------------------------------------------------------------------ */
/* Settings & voice                                                   */
/* ------------------------------------------------------------------ */
function toggleRow(setting, checked, title, extraId = '') {
  const on = !!checked;
  return `<div class="flex items-center justify-between gap-gutter-md pt-gutter-sm border-t border-light-outline-variant dark:border-dark-outline-variant">
    <span class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface">${title}</span>
    <button type="button" role="switch" aria-checked="${on}" data-setting="${setting}" ${extraId ? `id="${extraId}"` : ''} aria-label="${title}" class="toggle-btn shrink-0 w-12 h-7 rounded-full border flex items-center ${on ? 'bg-light-secondary dark:bg-dark-secondary border-light-secondary dark:border-dark-secondary justify-end' : 'bg-light-surface-container-high dark:bg-dark-surface-container-high border-light-outline-variant dark:border-dark-outline-variant justify-start'} px-gutter-xs transition-colors duration-state-change ${DOT}">
      <span class="w-4 h-4 rounded-full ${on ? 'bg-light-on-secondary dark:bg-dark-on-secondary' : 'bg-light-on-surface-variant dark:bg-dark-on-surface-variant'}"></span>
    </button>
  </div>`;
}

function capabilityRows(caps) {
  if (!caps) return '';
  const rows = [
    ['Language model', caps.llm],
    ['Speech to text', caps.stt],
    ['Text to speech', caps.tts],
    ['Wake word', caps.wake],
  ];
  return rows
    .map(([label, info]) => {
      const ok = !!info?.available;
      const cloud = info?.cloud === true || ['gemini', 'groq', 'ollama-cloud'].includes(info?.engine);
      const status = ok ? (cloud ? 'Cloud' : 'Local') : 'Not available';
      const model = ok && info?.model ? ` / ${esc(info.model)}` : '';
      const reason = info?.reason
        ? `<span class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">${esc(info.reason)}</span>`
        : '';
      return `<div class="flex flex-col gap-gutter-xs">
        <div class="flex items-center justify-between gap-gutter-sm">
          <span class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface">${label}</span>
          <span class="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">${status}${model}</span>
        </div>
        ${reason}
      </div>`;
    })
    .join('');
}

function remindersSection(reminders) {
  const items = (reminders || []).filter((r) => !r.fired);
  const body = items.length
    ? items
        .slice(0, 5)
        .map(
          (r) => `<div class="flex items-center justify-between gap-gutter-sm rounded-lg bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant px-gutter-md py-gutter-sm">
            <div class="flex flex-col min-w-0">
              <span class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface truncate">${esc(r.text || 'Timer')}</span>
              <span class="font-mono text-mono-sm text-light-primary dark:text-dark-primary">${esc(r.due_label || '')}</span>
            </div>
            <button type="button" data-action="cancel-reminder" data-id="${esc(r.id)}" aria-label="Cancel reminder" class="inline-flex items-center justify-center w-8 h-8 rounded-full bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface-variant dark:text-dark-on-surface-variant border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
              ${ICON('close', 'text-body-md')}
            </button>
          </div>`
        )
        .join('')
    : `<span class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">No upcoming reminders.</span>`;
  return `<section class="flex flex-col gap-gutter-sm" aria-label="Reminders">
    <h2 class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Reminders</h2>
    <div class="rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-sm">${body}</div>
  </section>`;
}

export function settingsView(state) {
  const cfg = state.config || {};
  const llmCfg = cfg.llm || {};
  const llmProvider = String(llmCfg.provider || 'auto');
  const geminiSet = !!llmCfg.gemini_key_set;
  const groqSet = !!llmCfg.groq_key_set;
  const providerOptions = [
    ['auto', 'Auto: Gemini, Groq, then Ollama'],
    ['gemini', 'Gemini'],
    ['groq', 'Groq'],
    ['ollama', 'Local Ollama'],
  ]
    .map(([value, label]) => `<option value="${value}"${llmProvider === value ? ' selected' : ''}>${label}</option>`)
    .join('');
  const inputCls =
    'flex-1 min-w-0 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant px-gutter-md py-gutter-xs font-body text-body-md text-light-on-surface dark:text-dark-on-surface placeholder:text-light-on-surface-variant dark:placeholder:text-dark-on-surface-variant focus:outline-none focus:border-light-primary dark:focus:border-dark-primary';
  const saveBtnCls = `shrink-0 inline-flex items-center justify-center px-gutter-md py-gutter-xs rounded-full bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border border-light-primary dark:border-dark-primary font-label text-label-sm ${DOT}`;
  const clearBtnCls = `inline-flex items-center justify-center px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface-variant dark:text-dark-on-surface-variant border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm disabled:opacity-50 ${DOT}`;
  const API_KEYS = `
    <section class="flex flex-col gap-gutter-sm" aria-label="Cloud API keys">
      <h2 class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Cloud API keys</h2>
      <div class="rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-md">
        <label class="flex flex-col gap-gutter-xs">
          <span class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface">Provider</span>
          <select id="llm-provider" class="w-full rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant px-gutter-md py-gutter-xs font-body text-body-md text-light-on-surface dark:text-dark-on-surface focus:outline-none focus:border-light-primary dark:focus:border-dark-primary">${providerOptions}</select>
        </label>
        <form id="gemini-key-form" class="flex flex-col gap-gutter-xs">
          <label for="gemini-key-input" class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface">Gemini API key${geminiSet ? '<span class="text-light-secondary dark:text-dark-secondary"> (saved)</span>' : ''}</label>
          <div class="flex items-center gap-gutter-sm">
            <input id="gemini-key-input" type="password" autocomplete="off" spellcheck="false" placeholder="Paste key" class="${inputCls}">
            <button type="submit" class="${saveBtnCls}">Save</button>
          </div>
        </form>
        <form id="groq-key-form" class="flex flex-col gap-gutter-xs">
          <label for="groq-key-input" class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface">Groq API key${groqSet ? '<span class="text-light-secondary dark:text-dark-secondary"> (saved)</span>' : ''}</label>
          <div class="flex items-center gap-gutter-sm">
            <input id="groq-key-input" type="password" autocomplete="off" spellcheck="false" placeholder="Paste key" class="${inputCls}">
            <button type="submit" class="${saveBtnCls}">Save</button>
          </div>
        </form>
        <div class="flex flex-wrap items-center gap-gutter-sm">
          <button type="button" data-clear-key="gemini" class="${clearBtnCls}"${geminiSet ? '' : ' disabled'}>Clear Gemini key</button>
          <button type="button" data-clear-key="groq" class="${clearBtnCls}"${groqSet ? '' : ' disabled'}>Clear Groq key</button>
        </div>
        <span class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Keys: aistudio.google.com/apikey or console.groq.com/keys</span>
      </div>
    </section>`;
  const rate = Number(cfg.rate || 1.05);
  const personas = [
    ['Acoustic Cyan', '1.04', '1.05'],
    ['Midnight Calm', '0.94', '0.95'],
    ['Bright Mint', '1.15', '1.08'],
    ['Warm Amber', '1.00', '1.00'],
  ];
  const personaCards = personas
    .map(([name, pitch, pRate]) => {
      const active = cfg.persona === name;
      return `<button type="button" data-persona="${name}" data-pitch="${pitch}" data-rate="${pRate}" aria-pressed="${active}" class="persona-card rounded-lg border p-gutter-md text-left font-headline text-title-md ${active ? 'bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border-light-primary dark:border-dark-primary' : 'bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface border-light-outline-variant dark:border-dark-outline-variant'} ${DOT}">${name}</button>`;
    })
    .join('');

  return `
  <header class="flex items-center justify-between gap-gutter-sm">
    <div class="flex items-center gap-gutter-sm">
      <button data-action="back" type="button" aria-label="Back to Codi" class="inline-flex items-center justify-center w-11 h-11 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
        ${ICON('arrow_back')}
      </button>
      <h1 class="font-headline text-title-lg text-light-on-surface dark:text-dark-on-surface">Settings</h1>
    </div>
    <button id="btn-test-voice" type="button" class="px-gutter-lg py-gutter-sm rounded-full bg-light-secondary dark:bg-dark-secondary text-light-on-secondary dark:text-dark-on-secondary border border-light-secondary dark:border-dark-secondary font-label text-label-sm ${DOT}">Test voice</button>
  </header>

  <main class="flex-1 flex flex-col gap-gutter-lg overflow-y-auto codi-scroll min-h-0 pr-gutter-xs">
    <section class="flex flex-col gap-gutter-sm" aria-label="Voice persona">
      <h2 class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Voice persona</h2>
      <div class="grid grid-cols-2 gap-gutter-sm">${personaCards}</div>
    </section>

    <section class="flex flex-col gap-gutter-sm" aria-label="Controls">
      <h2 class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Controls</h2>
      <div class="rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-lg pt-gutter-md">

        <div class="flex flex-col gap-gutter-xs">
          <div class="flex items-center justify-between gap-gutter-sm">
            <label for="rate-slider" class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface">Speaking speed</label>
            <span id="rate-value" class="font-mono text-mono-sm text-light-primary dark:text-dark-primary tabular-nums">${rate.toFixed(2)}x</span>
          </div>
          <input id="rate-slider" type="range" min="0.80" max="1.30" step="0.05" value="${rate}" class="w-full accent-light-primary dark:accent-dark-primary">
        </div>

        ${toggleRow('auto_read', cfg.auto_read, 'Auto-read replies')}
        ${toggleRow('wake_enabled', cfg.wake_enabled, 'Wake word')}
        <form id="wake-phrase-form" class="flex items-center gap-gutter-sm">
          <label for="wake-phrase-input" class="font-label text-label-lg text-light-on-surface dark:text-dark-on-surface shrink-0">Phrase</label>
          <input id="wake-phrase-input" type="text" maxlength="60" autocomplete="off" spellcheck="false" value="${esc(cfg.wake_phrase || 'hey codi')}" placeholder="hey codi" class="${inputCls}">
          <button type="submit" class="${saveBtnCls}">Save</button>
        </form>
        ${toggleRow('silent_mode', cfg.silent_mode, 'Silent mode')}
        ${toggleRow('automation_enabled', cfg.automation_enabled, 'Desktop automation')}
        ${toggleRow('open_search_results', cfg.open_search_results, 'Open web results')}
        ${toggleRow('dark_mode', cfg.theme !== 'light', 'Dark mode', 'switch-dark-mode')}
      </div>
    </section>

    ${API_KEYS}

    <section class="flex flex-col gap-gutter-sm" aria-label="Models">
      <h2 class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Models</h2>
      <div class="rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-md">
        ${capabilityRows(state.capabilities)}
      </div>
    </section>

    ${remindersSection(state.reminders)}

    <section class="flex flex-col gap-gutter-sm" aria-label="Data">
      <h2 class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Data</h2>
      <div class="rounded-lg bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-gutter-lg flex flex-col gap-gutter-sm">
        <button id="btn-clear-history" type="button" class="w-full inline-flex items-center justify-center px-gutter-lg py-gutter-sm rounded-full bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container border border-light-error dark:border-dark-error font-label text-label-lg ${DOT}">
          <span id="clear-history-label">Clear history</span>
        </button>
        <a href="/download-zip" download class="w-full inline-flex items-center justify-center px-gutter-lg py-gutter-sm rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-low text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-lg ${DOT}">Download project zip</a>
      </div>
    </section>
  </main>`;
}

/* ------------------------------------------------------------------ */
/* Windows 11 floating overlay                                        */
/* ------------------------------------------------------------------ */
export function overlayView(state) {
  const cfg = state.config || {};
  const silent = !!cfg.silent_mode;
  const transcript = state.lastReply || state.lastUser || 'Say "Hey Codi"';
  return `
  <div class="win-wallpaper relative min-h-screen w-full flex flex-col">

    <header class="relative z-20 w-full px-gutter-xl pt-gutter-lg flex items-center justify-between gap-gutter-md">
      <span class="font-headline text-title-lg text-light-on-surface dark:text-dark-on-surface">Codi</span>
      <div class="flex items-center gap-gutter-sm">
        <div class="flex flex-col items-end leading-tight">
          <span id="overlay-clock" class="font-mono text-mono-sm text-light-on-surface dark:text-dark-on-surface tabular-nums"></span>
          <span id="overlay-date" class="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums"></span>
        </div>
        ${themeButton()}
        <button id="btn-overlay-home" type="button" class="px-gutter-md py-gutter-xs rounded-full bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">Close</button>
      </div>
    </header>

    <main class="relative z-20 flex-1 flex items-center justify-center px-gutter-xl py-gutter-xl min-h-0">
      <p id="win-live-transcript" class="font-headline text-display-lg-mobile md:text-display-lg text-center text-light-on-surface dark:text-dark-on-surface max-w-2xl text-pretty">${esc(transcript)}</p>
    </main>

    <div class="relative z-20 w-full px-gutter-xl pb-gutter-xl flex justify-center">
      <section aria-label="Codi voice controls" class="w-full max-w-xl rounded-full bg-light-surface-container-lowest/90 dark:bg-dark-surface-container-lowest/90 backdrop-blur-xl border border-light-primary/60 dark:border-dark-primary/60 px-gutter-lg py-gutter-sm flex items-center justify-between gap-gutter-md">
        <button id="win-orb-btn" type="button" aria-label="Tap Codi orb to listen" class="orb-glow shrink-0 w-12 h-12 rounded-full overflow-hidden border-2 border-light-primary dark:border-dark-primary bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest ${DOT}">
          <img src="${ORB}" alt="" class="w-full h-full object-cover">
          <span class="sr-only">Listen</span>
        </button>

        <div class="flex items-center gap-gutter-sm">
          <button id="btn-no-voice" type="button" aria-pressed="${silent}" aria-label="Toggle voice replies" class="h-11 px-gutter-md rounded-full bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">${silent ? 'Voice off' : 'Voice on'}</button>
          <button data-action="history" type="button" class="h-11 px-gutter-lg rounded-full bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border border-light-primary dark:border-dark-primary font-label text-label-sm ${DOT}">Chat history</button>
        </div>
      </section>
    </div>
  </div>`;
}

/* ------------------------------------------------------------------ */
/* Android system overlay (mobile bottom sheet)                       */
/* ------------------------------------------------------------------ */
export function androidOverlayView(state) {
  const cfg = state.config || {};
  const silent = !!cfg.silent_mode;
  const transcript = state.listening
    ? 'Listening...'
    : state.lastReply || state.lastUser || 'Say "Hey Codi"';
  return `
  <div class="codi-android-overlay android-wallpaper relative z-40 w-full max-w-md mx-auto overflow-hidden flex flex-col justify-between bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest">
    <div class="relative z-10 flex-1" aria-hidden="true"></div>

    <section aria-label="Codi overlay" class="relative z-20 mx-gutter-sm mb-gutter-sm rounded-t-xl rounded-b-lg bg-light-surface-container-lowest/90 dark:bg-dark-surface-container-lowest/90 backdrop-blur-xl border border-light-outline-variant dark:border-dark-outline-variant px-gutter-lg pt-gutter-lg pb-gutter-lg flex flex-col items-center gap-gutter-md">
      <div class="w-full flex items-center justify-between gap-gutter-sm">
        <span class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface">Codi</span>
        <div class="flex items-center gap-gutter-xs">
          ${themeButton()}
          <button id="btn-overlay-home" type="button" aria-label="Close overlay" class="inline-flex items-center justify-center w-8 h-8 rounded-full bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface-variant dark:text-dark-on-surface-variant border border-light-outline-variant dark:border-dark-outline-variant ${DOT}">
            ${ICON('close', 'text-body-md')}
          </button>
        </div>
      </div>

      <button id="overlay-orb-btn" type="button" aria-label="Tap Codi orb to listen" class="orb-glow relative w-20 h-20 rounded-full overflow-hidden border-2 border-light-primary dark:border-dark-primary bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest ${DOT} ${state.paused ? 'wf-paused' : ''}">
        <img src="${ORB}" alt="" class="w-full h-full object-cover">
        <span class="sr-only">Listen</span>
      </button>

      <p id="overlay-transcript" class="w-full text-center px-gutter-sm font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface text-pretty">${esc(transcript)}</p>

      <div class="w-full flex items-center justify-between gap-gutter-sm pt-gutter-sm border-t border-light-outline-variant dark:border-dark-outline-variant">
        <button id="btn-silent-mode" type="button" aria-pressed="${silent}" aria-label="Toggle voice replies" class="px-gutter-md py-gutter-xs rounded-full bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-sm ${DOT}">${silent ? 'Voice off' : 'Voice on'}</button>
        <button data-action="history" type="button" class="px-gutter-md py-gutter-xs rounded-full bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary border border-light-primary dark:border-dark-primary font-label text-label-sm ${DOT}">History</button>
      </div>
    </section>
  </div>`;
}
