// KinFolio's page. Talks to server.py on this PC; every /api/ call carries the key of this start.
'use strict';

const token = new URLSearchParams(location.hash.slice(1)).get('token') || sessionStorage.getItem('kinfolioToken') || '';
if (/(^#|&)token=/.test(location.hash)) { sessionStorage.setItem('kinfolioToken', token); history.replaceState(null, '', location.pathname); }   // begin.js starts the rest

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
// A problem, as a sentence: in the dialog that is open, or else at the top of the page
function banner(msg) {
  const box = [...document.querySelectorAll('dialog[open] > .boxError')].at(-1);
  if (box) { box.textContent = msg || ''; if (msg) return; }
  $('bannerText').textContent = msg || ''; show('banner', !!msg);
}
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

// ---------------------------------------------------------------- the frame: pages, and which one is shown

// Each page file says  page('person', { title, draw(host, route) { ... } }).  Also: place: which item of the menu is marked, when it isn't the page's own;
// ruler: true shows the ruler of years; bare: true leaves the top bar and the menu away.  The address is #name/part/part?key=value:
// route = { name, parts: ['p-...'], query: { key: 'value' }, hash }. draw may be async; when the person has gone on meanwhile,
// `route.gone` is true, and what it still puts in its host is never seen. It may return a function to call when the page is left.
const PAGES = {}, HOME = 'home', KINDS = { place: ['place', 'places'], event: ['event', 'events'], group: ['album', 'albums'] }, KIND_OF = { l: 'place', e: 'event', g: 'group' };
const page = (name, what) => { PAGES[name] = what; };
let route = { name: '', parts: [], query: {}, hash: '' }, leavePage = null;

function parseRoute(hash) {
  const [path, query] = hash.replace(/^#/, '').split(/\?(.*)/s), [name, ...parts] = path.split('/').map(decodeURIComponent);
  return { name, parts: parts.filter(Boolean), query: Object.fromEntries(new URLSearchParams(query || '')), hash };
}
// address('thing', [id]) and address('things', [kind]) give the page for that kind: #place/<id>, #events
const address = (name, parts = [], query = {}) => {
  if (name === 'thing' && parts && parts[0]) name = (KINDS[KIND_OF[parts[0][0]]] || KINDS.group)[0]; else if (name === 'things') { name = (KINDS[parts && parts[0]] || KINDS.place)[1]; parts = []; }
  const q = new URLSearchParams(Object.entries(query || {}).filter(([, v]) => v !== '' && v != null)).toString();
  return `#${[name, ...(parts || [])].map(encodeURIComponent).join('/')}${q ? `?${q}` : ''}`;
};
const go = (name, parts, query) => { location.hash = address(name, parts, query); };
// Back: KinFolio has a window without the buttons of a browser. Each page that was open keeps its title and how far it was scrolled.
const visits = { titles: new Map(), down: new Map(), now: null, key: () => (window.navigation && navigation.currentEntry ? navigation.currentEntry.key : null),
  draw() {
    const b = $('back'), can = window.navigation ? navigation.canGoBack : history.length > 1, before = can && window.navigation ? navigation.entries()[navigation.currentEntry.index - 1] : null, title = before && visits.titles.get(before.key);
    b.disabled = !can; b.title = !can ? 'Nothing to go back to yet' : title ? `Back to ${title}` : 'Back to the page before'; b.setAttribute('aria-label', can && title ? b.title : 'Back');
  } };
$('back').addEventListener('click', () => history.back());
// back: how the Back button calls it, when that is different
function heading(text, back = text) { document.title = text && text !== 'KinFolio' ? `${text} - KinFolio` : 'KinFolio'; visits.titles.set(visits.key(), text && text !== 'KinFolio' ? back : 'the welcome page'); }

function readRoute(keepFocus) {
  const first = !route.name;
  let next = parseRoute(location.hash); const before = route.hash;
  if (!PAGES[next.name]) next = parseRoute('#' + HOME);
  if (visits.now && !route.gone) visits.down.set(visits.now, $('detail').scrollTop);
  const again = visits.key() !== visits.now ? visits.down.get(visits.key()) : 0; visits.now = visits.key(); visits.draw();      // again: this page was open before, and this far down
  route.gone = true; route = next;
  if (typeof leavePage === 'function') leavePage();
  leavePage = null; banner(); if (!first && next.hash !== before) drafts.left(before);
  const settings = next.name === 'settings', what = PAGES[next.name], host = el('div', { class: `pane p-${next.name}` });
  show('p-settings', settings); show('page', !settings);
  $('page').replaceChildren(host); $('detail').scrollTop = 0;
  ruler.plain(); show('ruler', !!what.ruler); document.body.classList.toggle('bare', !!what.bare); openMenu(false);
  heading(what.title);
  let here = what.title;
  for (const a of [...document.querySelectorAll('a.place'), $('home'), $('settings')]) {
    const name = a.id === 'settings' ? 'settings' : a.getAttribute('href').slice(1);
    if (name === (what.place || next.name)) { a.setAttribute('aria-current', 'page'); if (a.matches('.place')) here = a.firstChild.textContent; } else a.removeAttribute('aria-current');
  }
  $('menuName').textContent = next.name === HOME ? 'Welcome' : here;
  if (!first && keepFocus !== true) $('detail').focus({ preventScroll: true });
  Promise.resolve().then(() => what.draw(host, next)).then((leave) => { if (next.gone) { if (typeof leave === 'function') leave(); } else { leavePage = leave; if (again && !$('detail').scrollTop) $('detail').scrollTop = again; } })
    .catch((e) => { if (!next.gone) { banner(e.message); if (!host.childElementCount) host.append(el('p', { class: 'empty' }, e.message)); } });
}
window.addEventListener('hashchange', () => readRoute());
// In a narrow window the menu is a button with the name of the page, and opens below it
function openMenu(on) { $('places').classList.toggle('open', on); $('menuButton').setAttribute('aria-expanded', String(on)); }
$('menuButton').addEventListener('click', () => { const on = !$('places').classList.contains('open'); openMenu(on); if (on) (document.querySelector('a.place[aria-current]') || document.querySelector('a.place')).focus(); });
document.addEventListener('click', (e) => { if (!e.target.closest('#menuButton, #places') || e.target.closest('a.place')) openMenu(false); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && $('places').classList.contains('open')) { openMenu(false); $('menuButton').focus(); } });
$('bannerClose').addEventListener('click', () => banner());
$('settings').addEventListener('click', () => { location.hash = 'settings'; });
// Where the app is running. KinFolio never needs administrator rights, so going without is no warning.
const drawMachine = (app) => $('machine').replaceChildren(
  el('span', { title: 'The PC KinFolio runs on' }, el('span', { class: 'muted' }, 'PC '), app.pc),
  app.admin ? el('span', { title: 'KinFolio was started as administrator. It does not need that.' }, pill('ok', '\u2713', 'Administrator')) : el('span', { class: 'muted', title: 'KinFolio needs no administrator rights' }, 'Standard user'),
  el('span', { title: 'The Windows account KinFolio runs as' }, el('span', { class: 'muted' }, 'Running as '), app.user));

$('quit').addEventListener('click', guard(async () => {
  if (drafts.any && !(await sure(`${drafts.any.what} is not kept yet`, 'It is gone when KinFolio stops.', 'Quit without it', 'danger'))) return;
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
