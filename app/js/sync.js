/* Dropbox sync: keeps one JSON file in the app's own Dropbox folder
   (Dropbox/Apps/<your app name>/fwmc-tracker.json) and merges it with every
   device. Sign-in is OAuth 2 PKCE with a pasted code, so no server, no app
   secret and no redirect URL are needed. */
(function () {
  'use strict';
  const KEY = 'fwmc-dropbox';
  const FILE = '/fwmc-tracker.json';
  const AUTH = 'https://www.dropbox.com/oauth2/authorize';
  const TOKEN = 'https://api.dropboxapi.com/oauth2/token';
  const CONTENT = 'https://content.dropboxapi.com/2/files/';

  let cfg = load();
  let pending = null;          // {verifier} while the user is signing in
  let busy = null;
  let timer = null;
  const listeners = [];

  function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(cfg)); } catch (e) { /* ignore */ } }
  function emit(state, detail) { cfg.state = state; cfg.detail = detail || ''; save(); listeners.forEach(f => f(state, detail)); }

  const b64url = buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  function randomVerifier() {
    const a = new Uint8Array(48);
    crypto.getRandomValues(a);
    return b64url(a);
  }

  /* ---------- sign-in ---------- */
  async function beginConnect(appKey) {
    appKey = (appKey || '').trim();
    if (!appKey) throw new Error('Paste your Dropbox app key first');
    if (!crypto.subtle) throw new Error('Sign-in needs https or localhost');
    const verifier = randomVerifier();
    const challenge = b64url(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier)));
    pending = { verifier, appKey };
    try { localStorage.setItem(KEY + '-pkce', JSON.stringify(pending)); } catch (e) { /* ignore */ }
    const url = new URL(AUTH);
    url.searchParams.set('client_id', appKey);
    url.searchParams.set('response_type', 'code');
    url.searchParams.set('code_challenge', challenge);
    url.searchParams.set('code_challenge_method', 'S256');
    url.searchParams.set('token_access_type', 'offline');
    return url.toString();
  }

  async function finishConnect(code) {
    if (!pending) { try { pending = JSON.parse(localStorage.getItem(KEY + '-pkce')); } catch (e) { /* ignore */ } }
    if (!pending) throw new Error('Tap "Connect Dropbox" first');
    const body = new URLSearchParams({ code: code.trim(), grant_type: 'authorization_code', code_verifier: pending.verifier, client_id: pending.appKey });
    const res = await fetch(TOKEN, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body });
    const j = await res.json().catch(() => ({}));
    if (!res.ok || !j.refresh_token) throw new Error(j.error_description || 'Dropbox did not accept that code');
    cfg = { appKey: pending.appKey, refresh: j.refresh_token, access: j.access_token, exp: Date.now() + (j.expires_in - 60) * 1000, account: j.account_id };
    pending = null;
    try { localStorage.removeItem(KEY + '-pkce'); } catch (e) { /* ignore */ }
    save();
    return syncNow();
  }

  function disconnect() {
    const token = cfg.access;
    if (token) fetch('https://api.dropboxapi.com/2/auth/token/revoke', { method: 'POST', headers: { Authorization: 'Bearer ' + token } }).catch(() => {});
    cfg = {};
    save();
    emit('off');
  }

  async function accessToken() {
    if (cfg.access && Date.now() < cfg.exp) return cfg.access;
    const body = new URLSearchParams({ grant_type: 'refresh_token', refresh_token: cfg.refresh, client_id: cfg.appKey });
    const res = await fetch(TOKEN, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 400 || res.status === 401) { cfg.refresh = null; save(); throw new Error('Dropbox sign-in expired, please reconnect'); }
      throw new Error('Could not reach Dropbox');
    }
    cfg.access = j.access_token;
    cfg.exp = Date.now() + (j.expires_in - 60) * 1000;
    save();
    return cfg.access;
  }

  /* ---------- file transfer ---------- */
  // Dropbox-API-Arg must be ASCII: escape anything else as \uXXXX
  const apiArg = o => JSON.stringify(o).replace(/[\u007f-￿]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));

  async function download(token) {
    const res = await fetch(CONTENT + 'download', { method: 'POST', headers: { Authorization: 'Bearer ' + token, 'Dropbox-API-Arg': apiArg({ path: FILE }) } });
    if (res.status === 409) return { data: null, rev: null };          // no file yet
    if (!res.ok) throw new Error('Dropbox download failed (' + res.status + ')');
    let rev = null;
    try { rev = JSON.parse(res.headers.get('Dropbox-API-Result')).rev; } catch (e) { /* ignore */ }
    const data = await res.json();
    return { data, rev };
  }

  async function upload(token, payload, rev) {
    const mode = rev ? { '.tag': 'update', update: rev } : { '.tag': 'add' };
    const res = await fetch(CONTENT + 'upload', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/octet-stream', 'Dropbox-API-Arg': apiArg({ path: FILE, mode, mute: true, autorename: false }) },
      body: JSON.stringify(payload),
    });
    if (res.status === 409) return null;      // someone else wrote first: retry
    if (!res.ok) throw new Error('Dropbox upload failed (' + res.status + ')');
    return (await res.json()).rev;
  }

  /* ---------- sync ---------- */
  function syncNow() {
    if (!connected()) return Promise.resolve(false);
    if (busy) return busy;
    busy = (async () => {
      emit('syncing');
      try {
        const token = await accessToken();
        for (let attempt = 0; attempt < 4; attempt++) {
          const { data, rev } = await download(token);
          const { changedLocal, needsUpload } = Store.merge(data);
          if (changedLocal && Sync.onRemoteChange) Sync.onRemoteChange();
          if (!needsUpload) break;
          const newRev = await upload(token, Store.syncPayload(), rev);
          if (newRev) break;
        }
        cfg.last = Date.now();
        emit('ok');
        return true;
      } catch (e) {
        emit('error', e.message || String(e));
        return false;
      } finally {
        busy = null;
      }
    })();
    return busy;
  }

  function schedule(ms = 3000) {
    if (!connected()) return;
    clearTimeout(timer);
    timer = setTimeout(syncNow, ms);
  }

  function connected() { return !!(cfg.refresh && cfg.appKey); }

  const Sync = {
    beginConnect, finishConnect, disconnect, syncNow, schedule, connected,
    get lastSync() { return cfg.last || 0; },
    get state() { return cfg.state || (connected() ? 'ok' : 'off'); },
    get detail() { return cfg.detail || ''; },
    get appKey() { return cfg.appKey || (pending && pending.appKey) || ''; },
    get signingIn() { try { return !!localStorage.getItem(KEY + '-pkce'); } catch (e) { return false; } },
    on(f) { listeners.push(f); },
    onRemoteChange: null,
  };
  window.Sync = Sync;
})();
