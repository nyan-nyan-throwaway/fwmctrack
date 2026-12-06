/* Local data store. Everything lives in localStorage on this device. */
(function () {
  'use strict';
  const KEY = 'fwmc-tracker-v1';

  const blank = () => ({
    version: 1,
    sessions: [],          // {id, kind:'live'|'vod', start, end, ms, videoId?, title?}
    active: null,          // {kind, accum, segStart|null, videoId?, title?, startedAt}
    settings: { apiKey: '', includeCollabs: true },
    lastMilestone: 0,
    deleted: {},           // id -> time deleted (so deletions sync across devices)
  });

  function load() {
    try {
      const raw = localStorage.getItem(KEY);
      if (!raw) return blank();
      const d = JSON.parse(raw);
      const b = blank();
      return {
        ...b, ...d,
        settings: { ...b.settings, ...(d.settings || {}) },
        deleted: d.deleted && typeof d.deleted === 'object' ? d.deleted : {},
        sessions: Array.isArray(d.sessions) ? d.sessions.filter(validSession) : [],
      };
    } catch (e) {
      console.warn('could not read data', e);
      return blank();
    }
  }

  function validSession(s) {
    return s && (s.kind === 'live' || s.kind === 'vod') && Number.isFinite(s.ms) && s.ms > 0 && Number.isFinite(s.end);
  }

  let data = load();

  function save(fromSync) {
    try { localStorage.setItem(KEY, JSON.stringify(data)); }
    catch (e) { console.warn('could not save', e); }
    if (!fromSync && Store.onSave) Store.onSave();
  }

  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

  const Store = {
    get data() { return data; },
    save,

    /* ---- timer ---- */
    elapsed(now = Date.now()) {
      const a = data.active;
      if (!a) return 0;
      return a.accum + (a.segStart ? now - a.segStart : 0);
    },
    start(kind, meta = {}) {
      if (data.active) return;
      const now = Date.now();
      data.active = { kind, accum: 0, segStart: now, startedAt: now, videoId: meta.videoId || null, title: meta.title || null };
      save();
    },
    pause() {
      const a = data.active;
      if (!a || !a.segStart) return;
      a.accum += Date.now() - a.segStart;
      a.segStart = null;
      save();
    },
    resume() {
      const a = data.active;
      if (!a || a.segStart) return;
      a.segStart = Date.now();
      save();
    },
    setKind(kind) {
      if (data.active) { data.active.kind = kind; save(); }
    },
    stop() {
      const a = data.active;
      if (!a) return null;
      const ms = this.elapsed();
      data.active = null;
      let s = null;
      if (ms >= 1000) {
        s = { id: uid(), kind: a.kind, start: a.startedAt, end: Date.now(), ms, videoId: a.videoId, title: a.title };
        data.sessions.push(s);
      }
      save();
      return s;
    },
    discard() { data.active = null; save(); },

    /* ---- sessions ---- */
    add(kind, ms, end, meta = {}) {
      const s = { id: uid(), kind, start: end - ms, end, ms, videoId: meta.videoId || null, title: meta.title || null };
      data.sessions.push(s);
      save();
      return s;
    },
    remove(id) {
      data.sessions = data.sessions.filter(s => s.id !== id);
      data.deleted[id] = Date.now();
      save();
    },

    /* ---- sync ---- */
    syncPayload() {
      return { app: 'fwmc-tracker', version: 1, sessions: data.sessions, deleted: data.deleted,
               lastMilestone: data.lastMilestone || 0, updatedAt: new Date().toISOString() };
    },
    // merge a remote copy into ours. Sessions are never edited, only added or deleted,
    // so a union of sessions minus a union of deletions is conflict-free.
    merge(remote) {
      const before = signature(data);
      const r = remote && Array.isArray(remote.sessions) ? remote : { sessions: [], deleted: {}, lastMilestone: 0 };
      const deleted = { ...(r.deleted || {}), ...data.deleted };
      const byId = new Map();
      for (const s of [...r.sessions, ...data.sessions]) if (validSession(s) && !deleted[s.id]) byId.set(s.id, s);
      data.sessions = [...byId.values()].sort((a, b) => a.end - b.end);
      data.deleted = deleted;
      data.lastMilestone = Math.max(data.lastMilestone || 0, r.lastMilestone || 0);
      const after = signature(data);
      const changedLocal = after !== before;
      const needsUpload = !remote || after !== signature({ sessions: r.sessions.filter(validSession), deleted: r.deleted || {}, lastMilestone: r.lastMilestone || 0 });
      if (changedLocal) save(true);
      return { changedLocal, needsUpload };
    },

    /* ---- totals ---- */
    totals() {
      const t = { live: 0, vod: 0 };
      for (const s of data.sessions) t[s.kind] += s.ms;
      if (data.active) t[data.active.kind] += this.elapsed();
      t.all = t.live + t.vod;
      return t;
    },
    since(ts) {
      let ms = 0;
      for (const s of data.sessions) {
        if (s.end <= ts) continue;
        // only count the part of a session after ts
        ms += Math.min(s.ms, s.end - ts);
      }
      if (data.active) ms += this.elapsed();
      return ms;
    },
    streak() {
      const days = new Set(data.sessions.map(s => dayKey(new Date(s.end))));
      if (data.active) days.add(dayKey(new Date()));
      let n = 0;
      const d = new Date();
      if (!days.has(dayKey(d))) d.setDate(d.getDate() - 1); // today not yet watched: streak can still continue
      while (days.has(dayKey(d))) { n++; d.setDate(d.getDate() - 1); }
      return n;
    },

    /* ---- settings & backup ---- */
    setSettings(patch) { data.settings = { ...data.settings, ...patch }; save(); },
    exportJSON() {
      const { settings, ...rest } = data;
      return JSON.stringify({ ...rest, settings: { includeCollabs: settings.includeCollabs }, exportedAt: new Date().toISOString() }, null, 2);
    },
    importJSON(text) {
      const d = JSON.parse(text);
      if (!d || !Array.isArray(d.sessions)) throw new Error('Not a tracker backup');
      const have = new Set(data.sessions.map(s => s.id));
      let added = 0;
      for (const s of d.sessions) {
        if (validSession(s) && !have.has(s.id) && !data.deleted[s.id]) { data.sessions.push(s); added++; }
      }
      save();
      return added;
    },
    // wipe history everywhere: deletions are remembered so synced devices drop them too
    reset() {
      const deleted = { ...data.deleted };
      for (const s of data.sessions) deleted[s.id] = Date.now();
      const settings = data.settings;
      data = blank();
      data.settings = settings;
      data.deleted = deleted;
      save();
    },
  };

  function signature(d) {
    const ids = (d.sessions || []).map(s => s.id).sort().join(',');
    const del = Object.keys(d.deleted || {}).sort().join(',');
    return ids + '|' + del + '|' + (d.lastMilestone || 0);
  }

  function dayKey(d) { return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }
  Store.dayKey = dayKey;

  window.Store = Store;
})();
