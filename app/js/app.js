(function () {
  'use strict';
  const $ = s => document.querySelector(s);
  const $$ = s => Array.from(document.querySelectorAll(s));
  const MILESTONE_H = 10;

  let mode = (Store.data.active && Store.data.active.kind) || 'live';
  let holo = Holodex.cached();
  let celebrateUntil = 0;
  let waveUntil = { fuwa: 0, moco: 0 };

  /* ---------- formatting ---------- */
  const pad = n => String(n).padStart(2, '0');
  function clock(ms) {
    const s = Math.floor(ms / 1000);
    return `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
  }
  function hours(ms) {
    const h = ms / 3600000;
    if (h < 10) return h.toFixed(1) + 'h';
    if (h < 1000) return Math.floor(h) + 'h';
    return (h / 1000).toFixed(1) + 'kh';
  }
  function hm(ms) {
    const m = Math.round(ms / 60000);
    if (m < 60) return m + 'm';
    return Math.floor(m / 60) + 'h ' + pad(m % 60) + 'm';
  }
  function until(ts) {
    const d = new Date(ts) - Date.now();
    if (d <= 0) return 'any minute now';
    const m = Math.floor(d / 60000), h = Math.floor(m / 60), days = Math.floor(h / 24);
    if (days >= 1) return `in ${days}d ${h % 24}h`;
    if (h >= 1) return `in ${h}h ${pad(m % 60)}m`;
    return `in ${m}m ${pad(Math.floor(d / 1000) % 60)}s`;
  }
  const when = ts => new Date(ts).toLocaleString([], { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const durSec = s => { const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return h ? `${h}h ${pad(m)}m` : `${m}m`; };

  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') e.className = v;
      else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v != null) e.setAttribute(k, v);
    }
    for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(k));
    return e;
  }

  let toastT;
  function toast(msg) {
    const t = $('#toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastT);
    toastT = setTimeout(() => t.classList.remove('show'), 2600);
  }

  /* ---------- mascots ---------- */
  const LINES = ['BAU BAU!', 'hi hi ruffians!', 'fluffy!', 'fuzzy!', 'thanks for watching!', 'are you hydrated?', 'snack break?', 'good pup!'];
  const sprite = (who, anim) => `assets/sprites/${who}_${anim}.webp`;
  function setPup(who, anim) {
    const img = $('#pup-' + who);
    const src = sprite(who, anim);
    if (!img.getAttribute('src').endsWith(src)) img.setAttribute('src', src);
  }
  let bubbleT;
  function say(text, ms = 2500) {
    const b = $('#bubble');
    b.textContent = text;
    b.style.opacity = 1;
    clearTimeout(bubbleT);
    bubbleT = setTimeout(() => { b.style.opacity = 0; }, ms);
  }
  function updatePups() {
    const a = Store.data.active;
    const now = Date.now();
    const hr = new Date().getHours();
    let f = 'sit', m = 'sit';
    if (now < celebrateUntil) { f = m = 'bounce'; }
    else if (a && a.segStart && a.kind === 'live') { f = m = 'excited'; }
    else if (a && a.segStart) { f = m = 'wag'; }
    else if (a || hr >= 1 && hr < 6) { f = m = 'sleepy'; }
    if (now < waveUntil.fuwa) f = 'wave';
    if (now < waveUntil.moco) m = 'wave';
    setPup('fuwa', f);
    setPup('moco', m);
  }
  function celebrate(text) {
    celebrateUntil = Date.now() + 4000;
    say(text, 4000);
    updatePups();
  }
  ['fuwa', 'moco'].forEach(who => {
    $('#pup-' + who).addEventListener('click', e => {
      const img = e.currentTarget;
      img.classList.remove('boing'); void img.offsetWidth; img.classList.add('boing');
      waveUntil[who] = Date.now() + 2000;
      say((who === 'fuwa' ? 'Fuwawa: ' : 'Mococo: ') + LINES[Math.floor(Math.random() * LINES.length)]);
      if (navigator.vibrate) navigator.vibrate(15);
      updatePups();
    });
  });

  /* ---------- timer ---------- */
  function setMode(k) {
    mode = k;
    $$('.mode-btn').forEach(b => b.setAttribute('aria-checked', String(b.dataset.kind === k)));
    if (Store.data.active) Store.setKind(k);
    renderTimer();
  }
  $$('.mode-btn').forEach(b => b.addEventListener('click', () => setMode(b.dataset.kind)));

  $('#startBtn').addEventListener('click', () => {
    const a = Store.data.active;
    if (!a) { Store.start(mode); say(mode === 'live' ? 'live time! BAU BAU!' : 'VOD time~'); }
    else if (!a.segStart) { Store.resume(); say('welcome back!'); }
    tick();
  });
  $('#pauseBtn').addEventListener('click', () => { Store.pause(); say('paws...'); tick(); });
  $('#stopBtn').addEventListener('click', stopAndSave);

  function stopAndSave() {
    const s = Store.stop();
    if (s) { toast(`Saved ${hm(s.ms)} of ${s.kind === 'live' ? 'live' : 'VOD'}`); celebrate('thanks for watching!'); }
    else toast('Too short to save');
    checkMilestone();
    renderLog();
    tick();
  }

  function startFor(kind, v) {
    if (Store.data.active) Store.stop();
    mode = kind;
    $$('.mode-btn').forEach(b => b.setAttribute('aria-checked', String(b.dataset.kind === kind)));
    Store.start(kind, { videoId: v.id, title: v.title });
    window.open(Holodex.watchUrl(v.id), '_blank', 'noopener');
    switchTab('home');
    say(kind === 'live' ? 'live time! BAU BAU!' : 'VOD time~');
    tick();
  }

  function renderTimer() {
    const a = Store.data.active;
    const card = $('#timerCard');
    card.classList.toggle('running', !!(a && a.segStart));
    card.classList.toggle('paused', !!(a && !a.segStart));
    card.classList.remove('live', 'vod');
    card.classList.add(a ? a.kind : mode);
    $('#clock').textContent = clock(Store.elapsed());
    $('#nowTitle').textContent = a && a.title ? a.title : '';
    $('#startBtn').textContent = !a ? 'Start watching' : 'Resume';
    $('#startBtn').classList.toggle('hidden', !!(a && a.segStart));
    $('#pauseBtn').classList.toggle('hidden', !(a && a.segStart));
    $('#stopBtn').classList.toggle('hidden', !a);
  }

  function renderStats() {
    const t = Store.totals();
    $('#totLive').textContent = hours(t.live);
    $('#totVod').textContent = hours(t.vod);
    $('#totAll').textContent = hours(t.all);
    const now = new Date();
    const day0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    const wk0 = day0 - ((now.getDay() + 6) % 7) * 86400000; // Monday
    const mo0 = new Date(now.getFullYear(), now.getMonth(), 1).getTime();
    $('#pToday').textContent = hm(Store.since(day0));
    $('#pWeek').textContent = hm(Store.since(wk0));
    $('#pMonth').textContent = hm(Store.since(mo0));
    const st = Store.streak();
    $('#pStreak').textContent = st + (st === 1 ? ' day' : ' days');

    const h = t.all / 3600000;
    const next = (Math.floor(h / MILESTONE_H) + 1) * MILESTONE_H;
    const ms = $('#milestone');
    if (t.all > 0) {
      ms.classList.add('show');
      ms.replaceChildren(
        el('div', { class: 'small' }, el('b', {}, `${(next - h).toFixed(1)}h`), ` to the ${next}-hour milestone`),
        el('div', { class: 'bar' }, el('i', { style: `width:${((h % MILESTONE_H) / MILESTONE_H * 100).toFixed(1)}%` })));
    }
  }

  function checkMilestone() {
    const h = Store.totals().all / 3600000;
    const reached = Math.floor(h / MILESTONE_H) * MILESTONE_H;
    if (reached > (Store.data.lastMilestone || 0)) {
      Store.data.lastMilestone = reached;
      Store.save();
      celebrate(`${reached} HOURS! BAU BAU!`);
      toast(`${reached} hours of FUWAMOCO!`);
    }
  }

  /* ---------- Holodex ---------- */
  function vidCard(v, actions) {
    const tags = [];
    if (v.status === 'live') tags.push(el('span', { class: 'tag live' }, 'LIVE'));
    else if (v.status === 'upcoming') tags.push(el('span', { class: 'tag upcoming' }, 'upcoming'));
    if (v.collab) tags.push(el('span', { class: 'tag collab' }, v.host ? 'collab @ ' + v.host : 'collab'));
    let meta;
    if (v.status === 'live') meta = `${v.viewers ? v.viewers.toLocaleString() + ' watching' : 'live now'}`;
    else if (v.status === 'upcoming') meta = el('span', {}, when(v.scheduled), ' · ', el('span', { class: 'countdown', 'data-at': v.scheduled }, until(v.scheduled)));
    else meta = `${when(v.available || v.started)} · ${durSec(v.duration)}`;
    return el('li', { class: 'vid' },
      el('img', { src: Holodex.thumb(v.id), alt: '', loading: 'lazy' }),
      el('div', {}, el('div', {}, tags), el('div', { class: 't' }, v.title), el('div', { class: 'meta' }, meta)),
      actions ? el('div', { class: 'acts' }, actions) : null);
  }

  function renderHolo() {
    const key = Store.data.settings.apiKey;
    const up = $('#upcomingList'), past = $('#pastList'), next = $('#nextBody'), status = $('#holoStatus');
    if (!key) {
      status.textContent = 'Add your Holodex API key in Settings to load the schedule.';
      up.replaceChildren(); past.replaceChildren();
      next.replaceChildren(el('span', { class: 'muted' }, 'Add a Holodex API key in Settings to see upcoming streams.'));
      return;
    }
    if (!holo) { status.textContent = 'Loading…'; return; }
    status.textContent = 'Updated ' + new Date(holo.at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

    up.replaceChildren(...(holo.upcoming.length ? holo.upcoming.map(v => vidCard(v, [
      el('button', { class: 'btn small ' + (v.status === 'live' ? 'live' : 'ghost'), onclick: () => startFor('live', v) },
        v.status === 'live' ? '● Watch live + track' : 'Open waiting room + track'),
    ])) : [el('li', { class: 'muted small' }, 'Nothing scheduled right now. Check their X/Twitter for the weekly schedule!')]));

    past.replaceChildren(...holo.recent.map(v => vidCard(v, [
      el('button', { class: 'btn small vod', onclick: () => startFor('vod', v) }, el('span', { class: 'tri' }), ' Watch VOD + track'),
      el('button', { class: 'btn small ghost', onclick: () => { Store.add('vod', v.duration * 1000, Date.now(), { videoId: v.id, title: v.title }); toast(`Logged ${durSec(v.duration)} VOD`); checkMilestone(); renderLog(); tick(); } }, `+ log all ${durSec(v.duration)}`),
    ])));

    const n = holo.upcoming[0];
    if (n) {
      next.replaceChildren(vidCard(n, [
        el('button', { class: 'btn small ' + (n.status === 'live' ? 'live' : 'ghost'), onclick: () => startFor('live', n) },
          n.status === 'live' ? '● Watch live + track' : 'Open + track'),
      ]));
    } else {
      next.replaceChildren(el('span', { class: 'muted' }, 'No streams scheduled yet.'));
    }
  }

  let loading = false;
  async function refreshHolo(manual) {
    const { apiKey, includeCollabs } = Store.data.settings;
    if (!apiKey || loading) { renderHolo(); return; }
    loading = true;
    if (manual) $('#holoStatus').textContent = 'Loading…';
    try {
      holo = await Holodex.fetchAll(apiKey, includeCollabs);
      const wasLive = document.body.dataset.live === '1';
      const isLive = holo.upcoming.some(v => v.status === 'live');
      document.body.dataset.live = isLive ? '1' : '0';
      if (isLive && !wasLive && !Store.data.active) say('they\'re LIVE! BAU BAU!', 5000);
    } catch (e) {
      $('#holoStatus').textContent = (e.message || 'Could not reach Holodex') + (holo ? ' (showing saved data)' : '');
      if (manual) toast(e.message || 'Could not reach Holodex');
      loading = false;
      if (holo) renderHolo();
      return;
    }
    loading = false;
    renderHolo();
  }
  $('#refreshBtn').addEventListener('click', () => refreshHolo(true));

  /* ---------- log ---------- */
  function renderLog() {
    const list = $('#logList');
    const sessions = [...Store.data.sessions].sort((a, b) => b.end - a.end).slice(0, 300);
    if (!sessions.length) {
      list.replaceChildren(el('p', { class: 'muted small center' }, 'No sessions yet. Start the timer on Home!'));
      return;
    }
    const groups = new Map();
    for (const s of sessions) {
      const k = new Date(s.end).toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(s);
    }
    const out = [];
    for (const [day, ss] of groups) {
      out.push(el('div', { class: 'day' }, el('span', {}, day), el('span', {}, hm(ss.reduce((a, s) => a + s.ms, 0)))));
      for (const s of ss) {
        out.push(el('div', { class: 'entry' },
          el('span', { class: 'dot ' + s.kind }),
          el('div', { class: 'info' },
            el('b', {}, hm(s.ms)), ' ', el('span', { class: 'small muted' }, s.kind === 'live' ? 'live' : 'VOD'),
            el('div', {}, s.title || new Date(s.end).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }))),
          el('button', { 'aria-label': 'Delete', onclick: () => { if (confirm('Delete this session?')) { Store.remove(s.id); renderLog(); tick(); } } }, '×')));
      }
    }
    if (Store.data.sessions.length > 300) out.push(el('p', { class: 'muted small center' }, 'Showing the latest 300 sessions.'));
    list.replaceChildren(...out);
  }

  const form = $('#addForm');
  form.date.value = new Date().toLocaleDateString('en-CA');
  form.addEventListener('submit', e => {
    e.preventDefault();
    const ms = ((+form.h.value || 0) * 60 + (+form.m.value || 0)) * 60000;
    if (ms <= 0) { toast('Add some time first'); return; }
    const [y, mo, d] = form.date.value.split('-').map(Number);
    const end = new Date(y, mo - 1, d, 23, 0).getTime();
    const isToday = form.date.value === new Date().toLocaleDateString('en-CA');
    Store.add(form.kind.value, ms, isToday ? Date.now() : end, { title: form.title.value.trim() || null });
    form.title.value = '';
    toast(`Added ${hm(ms)}`);
    checkMilestone();
    renderLog();
    tick();
  });

  /* ---------- settings ---------- */
  $('#apiKey').value = Store.data.settings.apiKey;
  $('#incCollabs').checked = Store.data.settings.includeCollabs;
  $('#saveKey').addEventListener('click', () => {
    Store.setSettings({ apiKey: $('#apiKey').value.trim(), includeCollabs: $('#incCollabs').checked });
    toast('Saved!');
    holo = null;
    refreshHolo(true);
  });
  $('#exportBtn').addEventListener('click', async () => {
    const text = Store.exportJSON();
    const name = `fuwamoco-tracker-${new Date().toLocaleDateString('en-CA')}.json`;
    const file = new File([text], name, { type: 'application/json' });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      try { await navigator.share({ files: [file], title: 'FUWAMOCO tracker backup' }); return; } catch (e) { if (e.name === 'AbortError') return; }
    }
    const a = el('a', { href: URL.createObjectURL(file), download: name });
    document.body.append(a); a.click(); a.remove();
  });
  $('#importFile').addEventListener('change', async e => {
    const f = e.target.files[0];
    if (!f) return;
    try { const n = Store.importJSON(await f.text()); toast(`Imported ${n} new session${n === 1 ? '' : 's'}`); checkMilestone(); renderLog(); tick(); }
    catch (err) { toast('Import failed: ' + err.message); }
    e.target.value = '';
  });
  $('#resetBtn').addEventListener('click', () => {
    const msg = Sync.connected()
      ? 'Delete ALL your watch history? This also removes it from your other synced devices.'
      : 'Delete ALL your watch history on this device? Export a backup first if unsure.';
    if (confirm(msg)) { Store.reset(); renderLog(); tick(); toast('History cleared'); }
  });

  /* ---------- Dropbox sync ---------- */
  function renderSync() {
    const on = Sync.connected();
    $('#dbxOff').classList.toggle('hidden', on);
    $('#dbxOn').classList.toggle('hidden', !on);
    const st = $('#dbxStatus');
    if (!on) { st.textContent = 'Sync your hours between your phone and PC through your own Dropbox.'; return; }
    const state = Sync.state;
    const last = Sync.lastSync ? new Date(Sync.lastSync).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : 'never';
    const text = state === 'syncing' ? 'Syncing…' : state === 'error' ? 'Sync problem: ' + Sync.detail : 'Synced · ' + last;
    st.replaceChildren(el('span', { class: 'sync-dot ' + state }), text);
  }
  $('#dbxKey').value = Sync.appKey;
  // Phones block tabs opened after an await, so we prepare the link first and
  // let the user tap a real link to open Dropbox.
  $('#dbxConnect').addEventListener('click', async () => {
    $('#dbxOpen').classList.remove('hidden');
    try {
      const url = await Sync.beginConnect($('#dbxKey').value);
      $('#dbxOpen').href = url;
      $('#dbxCodeRow').classList.remove('hidden');
      $('#dbxConnect').textContent = 'Start over';
      $('#dbxOpen').scrollIntoView({ block: 'center', behavior: 'smooth' });
    } catch (e) { toast(e.message); }
  });
  if (!Sync.connected() && Sync.signingIn) {
    // came back after the app was closed mid sign-in: let them paste the code
    $('#dbxCodeRow').classList.remove('hidden');
    $('#dbxOpen').classList.add('hidden');
    $('#dbxConnect').textContent = 'Start over';
  }
  $('#dbxFinish').addEventListener('click', async () => {
    const code = $('#dbxCode').value.trim();
    if (!code) { toast('Paste the code from Dropbox'); return; }
    $('#dbxFinish').disabled = true;
    try { await Sync.finishConnect(code); toast('Dropbox connected!'); $('#dbxCode').value = ''; $('#dbxCodeRow').classList.add('hidden'); }
    catch (e) { toast(e.message); }
    $('#dbxFinish').disabled = false;
    renderSync();
  });
  $('#dbxSync').addEventListener('click', () => Sync.syncNow().then(ok => toast(ok ? 'Synced!' : 'Sync failed: ' + Sync.detail)));
  $('#dbxDisconnect').addEventListener('click', () => { if (confirm('Stop syncing this device? Your hours stay here and in Dropbox.')) { Sync.disconnect(); renderSync(); } });
  Sync.on(renderSync);
  Sync.onRemoteChange = () => { checkMilestone(); renderLog(); tick(); };
  Store.onSave = () => Sync.schedule(4000);
  renderSync();

  /* ---------- tabs ---------- */
  function switchTab(name) {
    $$('.tab').forEach(t => t.classList.toggle('active', t.id === 'tab-' + name));
    $$('.tabs button').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
    if (location.hash !== '#' + name) history.replaceState(null, '', '#' + name);
    window.scrollTo(0, 0);
  }
  $$('.tabs button').forEach(b => b.addEventListener('click', () => switchTab(b.dataset.tab)));
  const startTab = location.hash.slice(1);
  if (['home', 'streams', 'log', 'settings'].includes(startTab)) switchTab(startTab);

  /* ---------- loop ---------- */
  function tick() {
    renderTimer();
    renderStats();
    updatePups();
    $$('.countdown').forEach(c => { c.textContent = until(c.dataset.at); });
    const a = Store.data.active;
    document.title = a && a.segStart ? `${clock(Store.elapsed())} · FUWAMOCO` : 'FUWAMOCO Watch Tracker';
  }
  setMode(mode);
  renderLog();
  renderHolo();
  tick();
  setTimeout(() => say('BAU BAU!'), 400);
  setInterval(tick, 1000);
  setInterval(() => { if (Store.data.active) checkMilestone(); }, 30000);
  refreshHolo(false);
  Sync.syncNow();
  setInterval(() => { if (!document.hidden) refreshHolo(false); }, 5 * 60000);
  setInterval(() => { if (!document.hidden) Sync.syncNow(); }, 3 * 60000);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) { tick(); Sync.syncNow(); if (holo && Date.now() - holo.at > 2 * 60000) refreshHolo(false); }
  });

  if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    navigator.serviceWorker.register('sw.js').catch(e => console.warn('sw', e));
  }
})();
