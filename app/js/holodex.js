/* Holodex API v2 client: live/upcoming and recent streams for FUWAMOCO. */
(function () {
  'use strict';
  const API = 'https://holodex.net/api/v2';
  const CHANNEL = 'UCt9H_RpQzhxzlyBxFqrdHqA'; // FUWAMOCO Ch. hololive-EN
  const CACHE = 'fwmc-holodex-cache';

  async function get(path, params, key) {
    const url = new URL(API + path);
    Object.entries(params || {}).forEach(([k, v]) => url.searchParams.set(k, v));
    const res = await fetch(url, { headers: { 'X-APIKEY': key } });
    if (res.status === 401 || res.status === 403) throw new Error('Holodex rejected the API key');
    if (res.status === 429) throw new Error('Holodex rate limit, try again in a minute');
    if (!res.ok) throw new Error('Holodex error ' + res.status);
    return res.json();
  }

  function slim(v, collab) {
    return {
      id: v.id,
      title: v.title,
      status: v.status,              // live | upcoming | past
      type: v.type,
      scheduled: v.start_scheduled || null,
      started: v.start_actual || null,
      available: v.available_at || null,
      duration: v.duration || 0,     // seconds
      viewers: v.live_viewers || 0,
      topic: v.topic_id || null,
      collab: !!collab,
      host: v.channel && v.channel.id !== CHANNEL ? (v.channel.english_name || v.channel.name) : null,
    };
  }

  async function fetchAll(key, includeCollabs) {
    const jobs = [
      get('/live', { channel_id: CHANNEL, max_upcoming_hours: 336, limit: 50 }, key),
      get('/videos', { channel_id: CHANNEL, status: 'past', type: 'stream', limit: 15, sort: 'available_at', order: 'desc' }, key),
    ];
    if (includeCollabs) {
      jobs.push(get('/live', { mentioned_channel_id: CHANNEL, max_upcoming_hours: 336, limit: 50 }, key).catch(() => []));
    }
    const [own, past, collabs] = await Promise.all(jobs);
    const seen = new Set();
    const upcoming = [];
    for (const [list, isCollab] of [[own, false], [collabs || [], true]]) {
      for (const v of list) {
        if (seen.has(v.id) || v.status === 'past' || v.status === 'missing') continue;
        // skip free chat / placeholder frames scheduled far ahead
        if (v.topic_id === 'FreeChat') continue;
        seen.add(v.id);
        upcoming.push(slim(v, isCollab || (v.channel && v.channel.id !== CHANNEL)));
      }
    }
    upcoming.sort((a, b) => {
      if ((a.status === 'live') !== (b.status === 'live')) return a.status === 'live' ? -1 : 1;
      return new Date(a.scheduled || a.started) - new Date(b.scheduled || b.started);
    });
    const recent = past.map(v => slim(v, false)).filter(v => v.duration > 0);
    const out = { at: Date.now(), upcoming, recent };
    try { localStorage.setItem(CACHE, JSON.stringify(out)); } catch (e) { /* ignore */ }
    return out;
  }

  function cached() {
    try { return JSON.parse(localStorage.getItem(CACHE)) || null; } catch (e) { return null; }
  }

  const thumb = id => `https://i.ytimg.com/vi/${encodeURIComponent(id)}/mqdefault.jpg`;
  const watchUrl = id => `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`;

  window.Holodex = { fetchAll, cached, thumb, watchUrl, CHANNEL };
})();
