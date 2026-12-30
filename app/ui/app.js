// KinFolio's page. Talks to server.py on this PC; every /api/ call carries the key of this start.
'use strict';

const token = new URLSearchParams(location.hash.slice(1)).get('token') || sessionStorage.getItem('kinfolioToken') || '';
if (/(^#|&)token=/.test(location.hash)) { sessionStorage.setItem('kinfolioToken', token); history.replaceState(null, '', location.pathname); }

const $ = (id) => document.getElementById(id);
let leaving = false;    // Quit or Restart: this page says nothing more to the server

async function api(method, path, body) {
  const opts = { method, headers: { 'X-Token': token } };
  if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers['Content-Type'] = 'application/json'; }
  let res;
  try { res = await fetch(path, opts); }
  catch (e) { throw new Error('KinFolio is not running any more. Close this window and start it again with Start.cmd.'); }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error((data && data.error) || `${res.status} ${res.statusText}`);
  return data;
}
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kids.flat(Infinity).filter((k) => k != null));
  return e;
}
const show = (id, on) => $(id).classList.toggle('hidden', !on);
function banner(msg) { $('bannerText').textContent = msg || ''; show('banner', !!msg); }
const guard = (fn) => async (...args) => { banner(); try { await fn(...args); } catch (e) { banner(e.message); } };
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
// A state: always a mark and a word
const pill = (cls, glyph, text) => el('span', { class: `st ${cls}` }, el('i', { 'aria-hidden': 'true' }, glyph), text);

// ---------------------------------------------------------------- settings: light or dark

const formRow = (label, control, hint) => el('div', { class: 'f' }, el('div', { class: 'lb' }, label), el('div', {}, control, el('p', { class: 'hint' }, hint)));
// The palettes for light or for dark, each drawn small in its own colours.
const palettePick = (mode) => el('div', { class: 'pals', role: 'radiogroup', 'aria-label': `Palette when ${mode}` }, PALETTES[mode].map((p) => el('label', {},
  el('span', { class: 'pv', [`data-${mode}`]: p, 'aria-hidden': 'true' }, el('span', {}, el('span', {}, '1986'), el('span', { class: 'on' }, '1987')),
    el('span', { class: 'box' }, el('span', {}, 'Swim meet'), el('span', { class: 'ok' }, '\u2713 Tagged'), el('span', { class: 'sub' }, '42 photos'), el('span', { class: 'go' }, 'Open'))),
  el('span', { class: 'name' }, el('input', { type: 'radio', name: mode + 'Palette', value: p, checked: p === paletteOf(mode), onchange: () => { prefs.set(mode + 'Palette', p); applyTheme(); } }), p[0].toUpperCase() + p.slice(1)))));
$('looks').append(
  formRow('Light or dark', el('span', { class: 'seg', role: 'radiogroup', 'aria-label': 'Light or dark' }, [['system', 'System'], ['light', 'Light'], ['dark', 'Dark']].map(([v, t]) => el('label', {},
    el('input', { type: 'radio', name: 'theme', value: v, checked: v === prefs.get('theme', 'system'), onchange: () => { prefs.set('theme', v); applyTheme(); } }), t))), 'System follows Windows.'),
  formRow('Light palette', palettePick('light'), 'Used whenever the page is light.'),
  formRow('Dark palette', palettePick('dark'), 'Used whenever the page is dark.'));

// ---------------------------------------------------------------- the frame

const PLACES = ['start', 'settings'];
function readRoute() {
  const to = PLACES.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'start';
  for (const p of PLACES) show(`p-${p}`, p === to);
  for (const a of [...document.querySelectorAll('a.place'), $('settings')]) {
    if ((a.getAttribute('href') || `#${a.id}`) === `#${to}`) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
}
window.addEventListener('hashchange', readRoute);
$('bannerClose').addEventListener('click', () => banner());
$('settings').addEventListener('click', () => { location.hash = 'settings'; });
// Where the app is running. KinFolio never needs administrator rights, so going without is no warning.
const drawMachine = (app) => $('machine').replaceChildren(
  el('span', { title: 'The PC KinFolio runs on' }, el('span', { class: 'muted' }, 'PC '), app.pc),
  app.admin ? el('span', { title: 'KinFolio was started as administrator. It does not need that.' }, pill('ok', '\u2713', 'Administrator')) : el('span', { class: 'muted', title: 'KinFolio needs no administrator rights' }, 'Standard user'),
  el('span', { title: 'The Windows account KinFolio runs as' }, el('span', { class: 'muted' }, 'Running as '), app.user));

$('quit').addEventListener('click', guard(async () => {
  await api('POST', '/api/quit'); leaving = true;
  document.body.replaceChildren(el('main', { class: 'pane' }, el('p', {}, 'KinFolio has stopped. You can close this window.')));
}));
// Another server takes this one's place, at the same address.
async function restartServer() {
  const old = (await api('POST', '/api/restart')).pid;
  leaving = true;
  for (let i = 0; i < 60; i++) {
    await new Promise((r) => setTimeout(r, 500));
    const now = await api('GET', '/api/ping').catch(() => null);
    if (now && now.pid !== old) { location.reload(); return; }
  }
  throw new Error("KinFolio didn't come back. Close this window and start it again with Start.cmd.");
}
$('restart').addEventListener('click', guard(async () => {
  $('restart').disabled = true; $('restart').textContent = 'Restarting';
  try { await restartServer(); } catch (e) { $('restart').disabled = false; $('restart').textContent = 'Restart app'; throw e; }
}));

// The server stops when its last page closes, so each page says when it opens, now and then, and when it closes
// (PageLife in server.py). A page that comes back from the browser's memory is a new one.
const newPage = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, '0')).join('');
let pageId = newPage();
const sayPage = (open) => fetch('/api/page', { method: 'POST', keepalive: true, headers: { 'X-Token': token, 'Content-Type': 'application/json' }, body: JSON.stringify({ id: pageId, open }) }).catch(() => {});
window.addEventListener('pagehide', () => { if (!leaving) sayPage(false); });
window.addEventListener('pageshow', (e) => { if (e.persisted && !leaving) { pageId = newPage(); sayPage(true); } });
setInterval(() => { if (!leaving) { sayPage(true); drawUpdates(); } }, 5 * 60 * 1000);

sayPage(true);
readRoute();
guard(async () => {
  // The scripts after this one have to be there first
  if (document.readyState === 'loading') await new Promise((r) => document.addEventListener('DOMContentLoaded', r, { once: true }));
  const app = await api('GET', '/api/app');
  drawMachine(app);
  startUpdates(app);
  if (!prefs.get('tourSeen')) startTour();
})();
