/** Thin API client + WebSocket bridge for the Codi backend. */

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: options.body && !(options.body instanceof Blob) ? { 'Content-Type': 'application/json' } : undefined,
    ...options,
  });
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch (e) {
    data = { error: text };
  }
  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  state: () => request('/api/state'),
  chat: (text, mode = 'text') => request('/api/chat', { method: 'POST', body: JSON.stringify({ text, mode }) }),
  openHistory: () => request('/api/history/open', { method: 'POST', body: '{}' }),
  clearHistory: () => request('/api/history', { method: 'DELETE' }),
  saveSettings: (patch) => request('/api/settings', { method: 'POST', body: JSON.stringify(patch) }),
  addReminder: (payload) => request('/api/reminders', { method: 'POST', body: JSON.stringify(payload) }),
  cancelReminder: (id) => request(`/api/reminders/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  async transcribe(blob) {
    const res = await fetch('/api/voice/transcribe', {
      method: 'POST',
      headers: { 'Content-Type': blob.type || 'audio/webm' },
      body: blob,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || 'Transcription failed.');
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  },
  async tts(text) {
    const res = await fetch('/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) return null;
    return res.blob();
  },
};

/** Reconnecting WebSocket with simple event dispatch. */
export function connectEvents(onEvent, onStatus) {
  let ws = null;
  let retry = 800;
  let closed = false;

  function open() {
    if (closed) return;
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => {
      retry = 800;
      onStatus?.('connected');
    };
    ws.onmessage = (evt) => {
      try {
        onEvent(JSON.parse(evt.data));
      } catch (e) {
        /* ignore malformed frames */
      }
    };
    ws.onclose = () => {
      onStatus?.('disconnected');
      if (!closed) {
        setTimeout(open, retry);
        retry = Math.min(6000, retry * 1.6);
      }
    };
    ws.onerror = () => {
      try {
        ws.close();
      } catch (e) {}
    };
  }

  open();
  return {
    close() {
      closed = true;
      try {
        ws?.close();
      } catch (e) {}
    },
  };
}
