// The pieces every page uses: asking the server, pictures, people, marks, grids, pickers, dialogs, jobs and undo.
// The page files come after this one. The server's rules forbid style="..." in the page: set e.style.x instead.
'use strict';

// ---------------------------------------------------------------- asking

// ask('person/life', { person }) -> the answer. When KinFolio has to know who is speaking, it asks, and then does what was asked.
async function ask(name, body) {
  try { return await askOnce(name, body); }
  catch (e) {
    if (e.code !== 'who' || !(await whoDialog())) throw e;
    return askOnce(name, body);
  }
}
async function askOnce(name, body) {
  let res;
  try { res = await fetch(`/api/${name}`, { method: 'POST', headers: { 'X-Token': token, 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }); }
  catch (e) { throw new Error('KinFolio is not running any more. Close this window and start it again with Start.cmd.'); }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw Object.assign(new Error((data && data.error) || `${res.status} ${res.statusText}`), { code: data && data.code });
  return data;
}
// A button that works: it can't be pressed twice, and a problem is shown at the top.
const act = (fn) => async (e) => {
  const b = e && e.currentTarget; if (b && b.tagName === 'BUTTON') b.disabled = true;
  banner(); try { await fn(e); } catch (x) { banner(x.message); } finally { if (b && b.isConnected) b.disabled = false; }
};
const button = (text, fn, cls, more) => el('button', { type: 'button', class: cls, onclick: act(fn), ...more }, text);
const link = (text, name, parts, query, cls) => el('a', { href: address(name, parts, query), class: cls }, text);

// ---------------------------------------------------------------- how the archive is, and the long jobs

// live.now is the latest answer to `status`. live.on(fn) is called after every look; it returns a function that ends that.
const live = {
  now: { state: 'opening', jobs: [], text: 'Starting' }, heard: new Set(), timer: 0, seen: {},
  on(fn) { this.heard.add(fn); return () => this.heard.delete(fn); },
  busy() { return (this.now.jobs || []).filter((j) => ['waiting', 'running', 'stopping'].includes(j.state)); },
  ready() {     // for a page that needs the archive: waits until it is open
    if (this.now.state === 'ready') return Promise.resolve();
    if (this.now.state === 'failed') return Promise.reject(new Error(this.now.error));
    return new Promise((yes, no) => { const off = this.on(() => { if (this.now.state === 'ready') { off(); yes(); } else if (this.now.state === 'failed') { off(); no(new Error(this.now.error)); } }); });
  },
  async look() {
    clearTimeout(this.timer);
    if (leaving) return;
    try { this.now = await askOnce('status'); } catch (e) { if (!leaving) banner(e.message); return; }
    drawFrame();
    for (const fn of [...this.heard]) fn(this.now);
    this.timer = setTimeout(() => this.look(), this.now.state === 'opening' || this.busy().length ? 700 : 20000);
  },
};
// Start a job and follow it: const end = await follow(await ask('import/start', {...})). Its status, when it is over. Leaving the page doesn't stop it.
async function follow({ job }) {
  await live.look();
  const find = () => (live.now.jobs || []).find((j) => j.id === job);
  return new Promise((yes, no) => { const off = live.on(() => { const j = find(); if (!j || ['done', 'stopped', 'failed'].includes(j.state)) { off(); if (j && j.state === 'failed') no(new Error(j.error)); else yes(j); } }); live.look(); });
}
// Taking a change back, or doing it again; a very large one is a job, and this waits for it
async function undoBatch(batch, again) { const done = await ask(again ? 'many/redo' : 'many/undo', { batch }); if (done.job) await follow(done); }
const span = (s) => (s < 90 ? plural(Math.max(1, Math.round(s)), 'second') : s < 5400 ? plural(Math.round(s / 60), 'minute') : plural(Math.round(s / 3600), 'hour'));
const jobLine = (j) => [el('b', {}, j.name), ' ', el('span', {}, j.state === 'waiting' ? 'waits its turn' : j.state === 'stopping' ? 'stopping' : j.text || ''),
  j.total ? ` ${j.done.toLocaleString()} of ${j.total.toLocaleString()}` : '', j.seconds_left ? `, about ${span(j.seconds_left)} left` : ''];
// A bar of how far a job is. Give it the job's status.
function progress(j) { const p = el('progress', { max: j.total || 1, 'aria-label': j.name }); if (j.total) p.value = Math.min(j.done, j.total); return p; }

// The jobs that run, each with its bar and Stop. The same nodes stay while a job goes on, so that a press on Stop, or the focus on it, is never lost.
function jobRows(cls, hint) {
  const node = el('div', {}), rows = new Map();
  return { node, set(jobs) {
    for (const id of [...rows.keys()]) if (!jobs.some((j) => j.id === id)) { rows.get(id).node.remove(); rows.delete(id); }
    for (const j of jobs) {
      let r = rows.get(j.id);
      if (!r) {
        r = { line: el('span', { class: 'grow' }), bar: progress(j), stop: button('Stop', async () => { await ask('jobs/stop', { id: j.id }); await live.look(); }, hint ? '' : 'small', { 'aria-label': `Stop: ${j.name}` }) };
        r.node = hint ? el('div', { class: cls }, el('p', {}, r.line), r.bar, el('div', { class: 'row' }, r.stop, el('span', { class: 'hint' }, hint))) : el('div', { class: cls }, r.line, r.bar, r.stop);
        rows.set(j.id, r); node.append(r.node);
      }
      r.line.replaceChildren(...jobLine(j).filter(Boolean)); if (j.total) { r.bar.max = j.total; r.bar.value = Math.min(j.done, j.total); } else r.bar.removeAttribute('value');
      r.stop.classList.toggle('waiting', j.state === 'stopping');
    }
  } };
}
const strip = { jobs: jobRows('jobline'), rest: el('div', {}), was: null };

function drawFrame() {
  const s = live.now, jobs = live.busy(), opening = s.state === 'opening', shut = s.state === 'failed', lost = s.missing || [], failed = (s.jobs || []).filter((j) => j.state === 'failed');
  show('strip', opening || shut || lost.length > 0 || jobs.length + failed.length > 0);
  if (!strip.jobs.node.parentNode) $('strip').replaceChildren(strip.jobs.node, strip.rest);
  strip.jobs.set(opening || shut ? [] : jobs);
  const now = JSON.stringify([opening && [s.text, s.count], shut && s.error, lost, failed.map((j) => j.id)]);
  if (now !== strip.was) {
    strip.was = now;
    strip.rest.replaceChildren(...(shut && !lost.length ? [el('div', { class: 'jobline' }, pill('bad', '\u2715', 'The archive can\u2019t be opened'), el('span', { class: 'grow' }, s.error), button('Try again', async () => { await ask('archive/open'); await live.look(); readRoute(true); }, 'strong'))]
      : opening ? [el('div', { class: 'jobline' }, el('b', {}, 'Opening the archive '), s.count ? `${s.text} ${s.count.toLocaleString()}` : 'The first time on a drive this takes about a minute.')] : []),
    ...(lost.length ? [el('div', { class: 'jobline' }, pill('warn', '!', 'Not complete'), el('span', { class: 'grow' }, `Not on this drive: ${lost.join(', ')}. ${shut ? 'The archive can\u2019t be opened without them.' : 'Until they are, KinFolio can\u2019t do everything.'}`), link('Get the parts', 'settings', ['parts'], null, 'go'))] : []),
    ...failed.map((j) => el('div', { class: 'jobline' }, pill('bad', '\u2715', "didn't work"), el('span', { class: 'grow' }, el('b', {}, j.name), ' ', j.error), button('Close', async () => { await ask('jobs/forget', { id: j.id }); await live.look(); }, 'quiet small'))));
  }
  const n = s.counts ? s.counts.review + s.counts.settle + (s.counts.alone || 0) : 0;
  $('toAnswer').textContent = n ? n.toLocaleString() : ''; $('toDate').textContent = s.counts && s.counts.to_date ? s.counts.to_date.toLocaleString() : '';
  $('me').replaceChildren(s.me ? face({ id: s.me.id, name: s.me.name, portrait: s.me.portrait }, 'tiny') : '', el('span', {}, s.by || 'Who are you?'));
}

// ---------------------------------------------------------------- pictures and people

const pic = {
  at: (...parts) => `/m/${live.now.media}/${parts.map((p) => encodeURIComponent(p)).join('/')}`,
  thumb: (i) => pic.at('thumb', i.sha, i.turn || 0), view: (i, n) => pic.at('view', i.sha, n || 1, i.turn || 0), original: (i) => pic.at('original', i.sha),
  face: (sha, id, turn) => pic.at('face', sha, id, turn || 0), portrait: (id) => pic.at('portrait', id), better: (sha, key) => pic.at('better', sha, key),
};
const initials = (name) => (name || '?').split(/\s+/).filter(Boolean).map((w) => [...w][0]).filter((c, i, all) => i === 0 || i === all.length - 1).join('').toUpperCase();
// A round picture of a person, or their initials. size: tiny, small, or nothing for the usual, big
const face = (p, size) => el('span', { class: `face ${size || ''}`, 'aria-hidden': 'true' }, p.portrait ? el('img', { src: pic.portrait(p.id), alt: '', loading: 'lazy' }) : initials(p.name));
// What somebody is to the one who is using KinFolio: "your mother", "you"
const yours = (p) => (!p.word ? '' : p.word === 'you' ? 'you' : p.word.includes(' of your ') ? p.word : `your ${p.word}`);
const personChip = (p) => el('a', { class: 'chip', href: address('person', [p.id]) }, face(p, 'tiny'), el('span', {}, p.name || 'No name'), p.word ? el('span', { class: 'muted small' }, yours(p)) : null);

// ---------------------------------------------------------------- how sure

// Next to every answer that a tool gave, or that people don't agree on. Nothing when a person or the file itself said it.
function mark(status) {
  if (status === 'probably') return pill('', '~', 'probably');
  if (status === 'suggested') return pill('', '?', 'a guess');
  if (status === 'to be settled') return pill('warn', '!', 'to be settled');
  return null;
}
const KIND = { photo: ['\u25A3', 'Photo'], video: ['\u25B6', 'Video'], sound: ['\u266A', 'Sound'], document: ['\u2630', 'Paper'] };
const many = (n, one, more) => `${n.toLocaleString()} ${n === 1 ? one : more || `${one}s`}`;
const day = (at) => (at ? new Date(/^\d{4}-\d\d-\d\d$/.test(at) ? `${at}T12:00` : at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '');
// Where an answer comes from: "Ruth said so on 3 May 2026", "from the folder name 1978-07"
const TOOL = { 'folder-name': 'from the folder name', 'file-name': 'from the file name', faces: 'looks like it', gedcom: 'from the family tree file', rootsmagic: 'from the family tree file', gps: 'from the position', exif: 'from the camera', describe: 'described by a tool' };
const source = (a) => (!a ? '' : a.by ? `${a.by} said so${a.at ? `, ${day(a.at)}` : ''}` : a.note && a.note !== 'draft' ? a.note : TOOL[a.tool] || TOOL[(a.tool || '').split('/')[0]] || (a.status === 'stated' ? 'from the file itself' : a.tool ? `from the tool ${a.tool}` : ''));
const percent = (sure) => (sure == null ? '' : `${Math.round(sure * 100)}% sure`);
const her = (p) => (p.me ? 'your' : p.sex === 'F' ? 'her' : p.sex === 'M' ? 'his' : 'their'), them = (p) => (p.me ? 'you' : p.sex === 'F' ? 'her' : p.sex === 'M' ? 'him' : 'them');
const first = (p) => (p.name || 'this person').split(' ')[0];
const nothing = (text, ...more) => el('div', { class: 'nothing' }, el('p', {}, text), more.length ? el('div', { class: 'row' }, more) : null);
const head = (title, text, ...more) => el('div', { class: 'head' }, el('div', { class: 't' }, el('h1', {}, title), text ? el('p', { class: 'muted' }, text) : null), ...more);
// The way up, above a page's title: Events › 1978.  up(link('Events', 'events'), link('1978', 'time', ['1978']))
const up = (...them) => el('nav', { class: 'up', 'aria-label': 'Up' }, them.filter(Boolean).map((a, i) => [i ? ' \u203A ' : '', a]));
// A row of views of one page. them: [[address, text, number or nothing, is it this one]]
const tabs = (label, them) => el('nav', { class: 'tabs', 'aria-label': label }, them.filter(Boolean).map(([href, text, n, on]) => el('a', { href, 'aria-current': on ? 'page' : null }, text, n ? el('span', { class: 'n' }, n.toLocaleString()) : null)));
// Choices side by side, of which one is on.  seg('How', [['birth', 'by birth'], ...], 'birth', (v) => ...)
let segs = 0;
const seg = (label, choices, now, onpick) => { const name = `seg${++segs}`; return el('span', { class: 'seg', role: 'radiogroup', 'aria-label': label }, choices.map(([v, t]) => el('label', {}, el('input', { type: 'radio', name, value: v, checked: v === now, onchange: () => onpick(v) }), t))); };
const field = (label, control, hint) => el(control.matches('input, textarea, select') ? 'label' : 'div', { class: 'field' }, el('span', {}, label), control, hint ? el('span', { class: 'hint' }, hint) : null);
const text = (label, value = '', more) => el('input', { type: 'text', 'aria-label': label, value, ...more });
const DATES = 'For example 1987, about 1987, June 1987, summer 1987, 14 June 1987';
// Keys for a whole page, not while somebody types, a dialog is open or the tour runs. Returns what takes them away: call it on leaving.
function keys(on) {
  const heard = (e) => {
    const t = e.target, box = t.matches && t.matches('input[type=checkbox]');
    if (e.defaultPrevented || tourAt >= 0 || e.ctrlKey || e.altKey || e.metaKey || document.querySelector('dialog[open]')) return;
    if (t.closest && (t.closest('textarea, select, video, audio') || (t.closest('input') && !box))) return;
    if ((e.key === ' ' || e.key === 'Enter') && t.closest && t.closest('button, a, input, summary')) return;
    on(e);
  };
  document.addEventListener('keydown', heard);
  return () => document.removeEventListener('keydown', heard);
}

// ---------------------------------------------------------------- what is being written

// Nothing that somebody typed is lost by looking elsewhere first. drafts.box('story/<item>', area, 'Your story') keeps what is in a text box that wasn't saved, in this window, and puts it back when
// the box is drawn again. It returns a line that says so. drafts.done(id) once it is saved, or thrown away.
const drafts = (() => {
  let all = {}; try { all = JSON.parse(sessionStorage.getItem('kinfolioDrafts') || '{}') || {}; } catch (e) { /* begin again */ }
  const store = () => { try { sessionStorage.setItem('kinfolioDrafts', JSON.stringify(all)); } catch (e) { /* it still stays while the page is open */ } };
  const done = (id) => { if (all[id]) { delete all[id]; store(); } };
  addEventListener('beforeunload', (e) => { if (!leaving && Object.keys(all).length) e.preventDefault(); });      // closing the window: Edge asks first
  return {
    done, get any() { return Object.values(all)[0] || null; },
    box(id, area, what) {
      const was = area.value, says = el('span', { class: 'hint', role: 'status' }), tell = () => { says.replaceChildren(all[id] ? pill('warn', '\u270E', 'not kept yet') : ''); };
      if (all[id]) { if (all[id].text === was) done(id); else area.value = all[id].text; }
      area.addEventListener('input', () => { if (area.value.trim() === was.trim()) done(id); else { all[id] = { text: area.value, what, hash: location.hash }; store(); } tell(); });
      tell(); return says;
    },
    // On another page: say what still waits, with the way back to it
    left(hash) {
      const d = Object.values(all).find((x) => x.hash === hash); if (!d || location.hash === hash) return;
      undoNotice(`${d.what} is not kept yet`); $('notice').firstChild.replaceWith(pill('warn', '\u270E', `${d.what} is not kept yet`)); $('notice').insertBefore(el('a', { class: 'small', href: hash }, 'Go back to it'), $('notice').lastChild);
    },
  };
})();

// ---------------------------------------------------------------- choosing someone or something

// A field that finds names while you type.  picker({ kinds: ['person'], label: 'Who is this?', onpick(it) {...}, make: true })
// it = { kind, id, name, ... }. With make, the last choice is a new one: it = { kind, id: null, name: 'what was typed' }. When nobody has that name, names that are almost the same come first.
// A new person is never made by Enter alone: newPerson() in many.js asks whether it is somebody who is there, and for their place in the family (it.place). make: 'later' leaves that to the page.
let pickers = 0, fresh = false;        // fresh: a dialog has just opened. Its first field doesn't cover the others with names before somebody types
function picker({ kinds, label, onpick, make, placeholder, clear = true }) {
  const id = `picker${++pickers}`, list = el('ul', { class: 'choices hidden', role: 'listbox', id: `${id}list`, 'aria-label': label });
  const input = el('input', { type: 'text', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': `${id}list`, 'aria-autocomplete': 'list', 'aria-label': label, placeholder: placeholder || label, autocomplete: 'off', spellcheck: 'false' });
  let found = [], at = -1, turn = 0, wait = 0, eager = false;        // eager: Enter came before the names did
  const open = (on) => { list.classList.toggle('hidden', !on); input.setAttribute('aria-expanded', String(on)); if (!on) { at = -1; input.removeAttribute('aria-activedescendant'); } };
  const aim = (n) => { at = found.length && n !== null ? (n + found.length) % found.length : -1; [...list.children].forEach((c, i) => c.setAttribute('aria-selected', String(i === at))); if (at < 0) input.removeAttribute('aria-activedescendant'); else { input.setAttribute('aria-activedescendant', `${id}-${at}`); list.children[at].scrollIntoView({ block: 'nearest' }); } };
  const choose = async (it) => {
    open(false);
    try { if (it.id === null && it.kind === 'person' && make === true && !(it = await newPerson(it.name))) { input.focus(); return; } input.value = clear ? '' : it.name; await onpick(it); } catch (e) { banner(e.message); }
  };
  async function look() {
    const mine = ++turn, words = input.value.trim();
    const got = (await ask('find/names', { words, kinds, near: !!make })).names;
    if (mine !== turn || document.activeElement !== input) return;
    found = got; if (make && words) found = [...found, ...kinds.map((k) => ({ kind: k, id: null, name: words }))];
    const word = { person: 'person', place: 'place', event: 'event', group: 'album' };
    list.replaceChildren(...found.map((it, i) => el('li', { role: 'option', id: `${id}-${i}`, class: it.near ? 'near' : '', 'aria-selected': 'false', onmousedown: (e) => { e.preventDefault(); choose(it); } },
      it.id === null ? [el('b', {}, `New ${word[it.kind]}: `), it.name] : [it.kind === 'person' ? face(it, 'tiny') : el('span', { class: 'muted small' }, word[it.kind]), el('span', { class: 'grow' }, it.near ? el('span', { class: 'muted small' }, 'Did you mean ') : null, it.name, it.near ? '?' : ''), el('span', { class: 'muted small' }, it.kind === 'person' ? [it.years, yours(it)].filter(Boolean).join(', ') : it.when || '')])));
    if (!found.length) list.replaceChildren(el('li', { class: 'muted', 'aria-disabled': 'true' }, 'Nobody and nothing by that name.'));
    const unsure = kinds.length > 1 && found.length && found[0].id === null;      // a new name: only somebody can say whether it is a person or a place
    const nearly = found.length && found[0].near, first = !words || unsure ? null : !nearly ? 0 : kinds.length === 1 && kinds[0] === 'person' ? found.length - 1 : null;      // a name that is only almost the same is never chosen by Enter alone
    open(true); aim(first);
    if (eager && at >= 0) choose(found[at]); eager = false;
  }
  const soon = () => { clearTimeout(wait); wait = setTimeout(() => look().catch((e) => banner(e.message)), 120); };
  input.addEventListener('input', () => { eager = false; found = []; at = -1; soon(); }); input.addEventListener('focus', () => { if (!fresh) soon(); }); input.addEventListener('mousedown', () => { if (list.classList.contains('hidden')) soon(); });
  input.addEventListener('blur', () => { clearTimeout(wait); turn++; open(false); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (list.classList.contains('hidden')) soon(); else aim(e.key === 'ArrowDown' ? at + 1 : Math.max(at, 0) - 1); }
    else if (e.key === 'Enter' && at >= 0) { e.preventDefault(); e.stopPropagation(); choose(found[at]); }
    else if (e.key === 'Enter' && input.value.trim() && !found.length) { e.preventDefault(); e.stopPropagation(); eager = true; soon(); }
    else if (e.key === 'Escape' && !list.classList.contains('hidden')) { e.preventDefault(); e.stopPropagation(); open(false); }
  });
  const node = el('div', { class: 'picker' }, input, list);
  return { node, input, focus: () => input.focus() };
}

// ---------------------------------------------------------------- dialogs

// const answer = await dialog('Title', (close) => [nodes..., el('div', { class: 'row' }, button('Save', () => close(value), 'change'))]).  Escape or Cancel: undefined.
function dialog(title, body, cls) {
  return new Promise((yes) => {
    let answer; const before = document.activeElement;
    const box = el('dialog', { class: `box ${cls || ''}`, 'aria-label': title }), close = (v) => { answer = v; box.close(); };
    box.append(el('div', { class: 'boxHead' }, el('h2', {}, title), el('button', { type: 'button', class: 'quiet', onclick: () => close() }, 'Close')), el('p', { class: 'error boxError', role: 'alert' }), ...[body(close)].flat(Infinity).filter((x) => x != null));
    box.addEventListener('close', () => { box.remove(); if (before && before.isConnected) before.focus(); yes(answer); });
    document.body.append(box); box.showModal();
    const first = box.querySelector('[autofocus], input, select, textarea'); if (first) { fresh = true; first.focus(); fresh = false; }
  });
}
// Yes or no. The yes button says what it does: if (await sure('Remove Ida?', 'Her photos stay.', 'Remove'))
const sure = (title, text, yes, cls = 'change') => dialog(title, (close) => [el('p', {}, text), el('div', { class: 'row' }, button(yes, () => close(true), cls), button('Cancel', () => close(false)))]);

// Choose a folder on this PC. Returns its path, or undefined.  folderDialog('Which folder?', { archive: true, make: true })
// archive: only a folder that holds a KinFolio can be chosen. make: a new folder can be made. trees: a family tree file is chosen instead.
function folderDialog(title, { archive, make, start, trees } = {}) {
  return dialog(title, (close) => {
    const path = el('input', { type: 'text', class: 'grow', 'aria-label': 'Folder', placeholder: trees ? 'E:\\My tree.rmtree' : make || archive ? 'E:\\KinFolio' : 'E:\\Photos' }), list = el('ul', { class: 'folders' }), say = el('p', { class: 'muted', role: 'status' }), choose = button('Choose this folder', async () => { if (path.value.trim() !== here) await open(path.value); if (fits) close(here); }, 'change');      // what was typed counts, also without Go
    let here = '', turn = 0, fits = false;
    async function open(where) {
      if (trees && /\.(ged|gedcom|rmtree)["\s]*$/i.test(where)) { close(where.replace(/"/g, '').trim()); return; }
      let f; const typed = path.value, mine = ++turn; choose.disabled = true; try { f = await ask('folders/list', { path: where, trees: !!trees }); } catch (e) { if (mine !== turn) return; say.textContent = e.message; here = ''; fits = false; return; }
      if (mine !== turn) return;      // a later question was asked: this answer is too late
      here = f.path; if (path.value === typed) path.value = f.path;      // somebody may be typing already
      const up = f.parent === null ? [] : [{ name: 'Up one folder', path: f.parent, up: true }];
      list.replaceChildren(...[...up, ...f.folders].map((d) => el('li', {}, el('button', { type: 'button', class: 'quiet', onclick: () => open(d.path) }, el('span', { 'aria-hidden': 'true' }, d.up ? '\u2191 ' : '\u25B8 '), d.name))), ...f.trees.map((t) => el('li', {}, el('button', { type: 'button', class: 'strong', onclick: () => close(t.path) }, t.name))));
      say.textContent = !f.path ? 'Open a drive or a folder.' : trees ? (f.trees.length ? 'Choose the family tree file.' : 'There is no family tree file in this folder.') : f.archive ? 'This is a KinFolio drive.' : archive ? 'There is no KinFolio archive in this folder.' : f.files ? plural(f.files, 'file') + ' in this folder itself.' : 'No files in this folder itself.';
      fits = !!f.path && !(archive && !f.archive); choose.disabled = !fits;
    }
    path.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); open(path.value); } });
    path.addEventListener('input', () => { choose.disabled = !path.value.trim(); });
    open(start || '');
    return [el('div', { class: 'row' }, path, button('Go', () => open(path.value))), list, say,
      el('div', { class: 'row' }, trees ? null : choose, make ? button('New folder here', async () => { const name = await dialog('New folder', (c) => { const n = el('input', { type: 'text', 'aria-label': 'Name' }); return [n, el('div', { class: 'row' }, button('Make it', () => c(n.value), 'change'))]; }); if (name) await open((await ask('folders/new', { path: here, name })).path); }) : null)];
  }, 'wideBox');
}

// ---------------------------------------------------------------- done, with undo

// undoNotice('12 photos tagged', batch, redraw): after every change of many. With an undo it stays until the next one, or until closed; without, it goes by itself.
let noticeEnds = 0, noticeSince = 0;
window.addEventListener('hashchange', () => { if (Date.now() - noticeSince > 8000) show('notice', false); });      // it doesn't follow people around for ever: Settings has the last changes, each with its undo
function undoNotice(text, batch, after) {
  const close = () => { show('notice', false); $('notice').replaceChildren(); }, back = [batch].flat().filter(Boolean).length > 0;
  clearTimeout(noticeEnds); if (!back) noticeEnds = setTimeout(() => { if (!$('notice').contains(document.activeElement)) close(); }, 8000);
  $('notice').replaceChildren(pill('ok', '\u2713', text), back ? button('Undo', async () => { for (const b of [batch].flat().reverse()) await undoBatch(b); close(); live.look(); if (after) await after(); else readRoute(true); }, 'undo small') : '', button('Close', close, 'quiet small'));
  noticeSince = Date.now(); show('notice', true);
}

$('goto').append(picker({ kinds: ['person', 'place', 'event', 'group'], label: 'Go to someone', placeholder: 'Go to someone or something', onpick(it) { if (it.kind === 'person') go('person', [it.id]); else go('thing', [it.id]); } }).node);
$('me').addEventListener('click', () => whoDialog());
