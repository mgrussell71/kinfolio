// Many items: the grid with tick boxes, one tile, a shelf, and the list that previous and next walk through. After parts.js, before many.js.
'use strict';

// A grid that loads more as you scroll.  const g = grid({ load: (offset, limit) => ({ items, total }), filters, pick: true, onpick(g) {...} })
// g.node goes in the page. With pick, every tile has a tick box, and Shift ticks everything in between. g.all() ticks all that fit the filters, also those that
// were never loaded; g.none() clears. g.count is how many, g.choice() what the calls of many.py want: { items } or { filters, without }.
// title and filters: for previous and next on the item's page. heads: a line above the first item of a new year, for example.
// shapes: true shows pictures in their own shape, in even rows.
// g.go(5000) shows the list from there, without loading what comes before; g.end() its end. g.at is the item in focus. onload(items): after each part. onat(sha): another one is in focus.
// Keys: the arrows go from picture to picture, Home and End to the first and the last one, Space ticks, with Shift everything in between, Enter opens.
function grid({ load, href, filters, sort, pick, onpick, caption, size = 60, empty = 'Nothing here yet.', title, heads, more: extra, onload, onat, shapes, start: first = 0 }) {
  const list = el('ul', { class: shapes ? 'grid shapes' : 'grid' }), end = el('div', { class: 'gridEnd' }), top = el('div', { class: 'gridEnd' }), node = el('div', {}, top, list, end), loaded = [];
  let start = first, offset = first, total = null, busy = false, every = false, last = null, head, chosen = new Set(), turn = 0, stale = false, moved = new Set();       // with `every`, chosen are the ones that are not ticked
  const isOn = (sha) => chosen.has(sha) !== every, set = (sha, on) => { if (on === every) chosen.delete(sha); else chosen.add(sha); };
  const g = {
    node, loaded, more, at: null,
    all() { if (filters) { every = true; chosen = new Set(); } else loaded.forEach((i) => set(i.sha, true)); changed(); },
    none() { every = false; chosen = new Set(); changed(); },
    get count() { return every ? total - chosen.size : chosen.size; }, get total() { return total; }, get start() { return start; },
    choice: () => (every ? { filters, without: [...chosen] } : { items: [...chosen] }),
    // The same choice as a list of items, so that it stays the same when a tag takes them out of what the filters find
    async fixed() { if (every && total <= 30000) { const off = new Set(chosen), all = (await ask('find/all', { filters })).items.filter((s) => !off.has(s)); if (every) { every = false; chosen = new Set(all); changed(); } } return g.choice(); },
    async again(shas) {      // what the tiles say, after a change; the ticks stay
      const there = new Set(loaded.map((i) => i.sha)), those = shas ? shas.filter((s) => there.has(s)) : [...there], got = [];
      for (let n = 0; n < those.length; n += 500) got.push(...(await ask('find/items', { filters: { items: those.slice(n, n + 500) }, limit: 500, count: false })).items);
      for (const i of got) { const old = tileOf(i.sha), known = loaded.find((x) => x.sha === i.sha); if (!known) continue; Object.assign(known, i); if (old) old.querySelector('.cap').replaceWith(tile(i, { href, caption }).querySelector('.cap')); }
    },
    drop(shas) { for (const t of [...list.children]) if (shas.includes(t.dataset.sha)) t.remove(); },
    // Tags may have taken items out of the list, or a date put them elsewhere: the tiles stay, and what comes next is looked up again. now: the new total. those: the IDs; none: all of them
    tagged(now, those) { stale = true; if (!those) moved = null; else if (moved) those.forEach((s) => moved.add(s)); if (now != null) total = now; if (onpick) onpick(g); },
    async go(n) { turn++; busy = false; start = offset = Math.max(0, Math.min(n, total === null ? n : Math.max(0, total - 1))); loaded.length = 0; head = undefined; last = null; stale = false; moved = new Set(); list.replaceChildren(); await more(); },
    async end() { await g.go(Math.max(0, total - size)); while (offset < total && node.isConnected) await more(); await g.focus(loaded.length - 1); },
    async focus(n) { const i = typeof n === 'string' ? loaded.find((x) => x.sha === n) : loaded[n], t = i && tileOf(i.sha); if (t) { t.querySelector('a').focus({ preventScroll: true }); t.scrollIntoView({ block: 'nearest' }); } return !!t; },
  };
  const tileOf = (sha) => list.querySelector(`[data-sha="${sha}"]`);
  function changed() { for (const t of list.children) if (t.dataset.sha) { const on = isOn(t.dataset.sha); t.classList.toggle('on', on); const c = t.querySelector('.tick input'); if (c) c.checked = on; } if (onpick) onpick(g); }
  const ticked = (i, on, e) => {
    const at = loaded.indexOf(i), from = last ? loaded.indexOf(last) : -1;
    if (e.shiftKey && from >= 0) for (let n = Math.min(at, from); n <= Math.max(at, from); n++) set(loaded[n].sha, on); else set(i.sha, on);
    last = i; changed();
  };
  const visit = () => trail.keep({ title, shas: loaded.map((i) => i.sha), filters, sort, grow: !!filters && offset < total, start });
  const make = (items, was) => {      // the tiles of a part, with the lines between them
    const out = [];
    for (const i of items) {
      const h = heads && heads(i);
      if (h && h !== was) { was = h; if (shapes) out.push(el('li', { class: 'gridFill', role: 'presentation' })); out.push(el('li', { class: 'gridHead' }, h)); }      // the last row of a year stays as high as the others
      const t = tile(i, { href, caption, visit, extra, pick: pick && ((on, e) => ticked(i, on, e)), on: isOn(i.sha) }); out.push(shapes ? shaped(t, i) : t);
    }
    return [out, was];
  };
  const drawTop = () => top.replaceChildren(start > 0 && loaded.length ? el('div', { class: 'row centre' }, button(`Show the ${Math.min(size, start)} before`, earlier, 'quiet'), button('From the beginning', () => g.go(0), 'quiet')) : '');
  async function more() {
    if (busy || (total !== null && offset >= total && !stale)) return;
    busy = true; const mine = turn;
    try {
      if (stale && filters && loaded.length) {      // some of what is shown may not fit any more, or be at another date: go on after the last one that nobody touched. What comes twice is skipped
        stale = false; let to = start; const calm = moved ? loaded.filter((i) => !moved.has(i.sha)) : []; moved = new Set();
        for (let n = calm.length - 1, tries = 0; n >= 0 && tries < 5; n--, tries++) { const { position } = await ask('find/position', { sha: calm[n].sha, filters, sort }); if (mine !== turn) return; if (position !== null) { to = Math.max(start, position + 1); break; } }
        offset = to;
      }
      const got = await load(offset, size); if (mine !== turn) return;
      if (got.total != null) total = got.total;
      offset += got.items.length; if (!got.items.length) total = Math.min(total ?? offset, offset);
      const there = new Set(loaded.map((i) => i.sha)), fresh_ = got.items.filter((i) => !there.has(i.sha)), [tiles, was] = make(fresh_, head);
      head = was; loaded.push(...fresh_); list.append(...tiles);
      end.replaceChildren(total === 0 && !loaded.length ? (typeof empty === 'string' ? el('p', { class: 'empty' }, empty) : empty) : offset < total ? button('Show more', more, 'quiet') : ''); drawTop();
      if (onpick) onpick(g); if (onload && fresh_.length) onload(fresh_);
    } finally { if (mine === turn) busy = false; }
    // still in view: go on, until the window is full
    if (offset < total && node.isConnected && node.getClientRects().length && end.getBoundingClientRect().top < innerHeight + 400) await more();
  }
  async function earlier() {
    if (busy || start <= 0) return; busy = true; const mine = turn;
    try {
      const n = Math.min(size, start), got = await load(start - n, n); if (mine !== turn) return;
      const there = new Set(loaded.map((i) => i.sha)), items = got.items.filter((i) => !there.has(i.sha)), [tiles, was] = make(items), next = [...list.children].slice(0, 2).find((x) => x.matches('.gridHead')), high = list.offsetHeight, box = $('detail');
      if (next && next.textContent === String(was)) { if (next.previousElementSibling) next.previousElementSibling.remove(); next.remove(); }
      loaded.unshift(...items); start -= n; list.prepend(...tiles); drawTop(); if (getComputedStyle(box).overflowAnchor === 'none' || box.scrollTop < 5) box.scrollTop += list.offsetHeight - high;
      if (onload) onload(items);
    } finally { if (mine === turn) busy = false; }
  }
  // ---- from picture to picture
  list.addEventListener('focusin', (e) => { const t = e.target.closest('.tile'); if (!t || t.dataset.sha === g.at) return; const old = list.querySelector('.tile.at'); if (old) old.classList.remove('at'); t.classList.add('at'); g.at = t.dataset.sha; if (onat) onat(g.at); });
  list.addEventListener('keydown', (e) => {
    const t = e.target.closest('.tile'); if (!t || e.ctrlKey || e.altKey || e.metaKey || !e.target.matches('a, .tick input')) return;
    const tiles = [...list.querySelectorAll('.tile')], at = tiles.indexOf(t), aim = async (n) => { if (n >= tiles.length && (offset < total || stale)) await more(); else if (n < 0 && start > 0) { const had = tiles.length; await earlier(); n += list.querySelectorAll('.tile').length - had; } const to = [...list.querySelectorAll('.tile')][n]; if (to) { to.querySelector('a').focus({ preventScroll: true }); to.scrollIntoView({ block: 'nearest' }); } };
    const line = (by) => { let n = at; while (tiles[n] && tiles[n].offsetTop === t.offsetTop) n += by; if (!tiles[n]) return aim(by > 0 ? tiles.length : -1); const high = tiles[n].offsetTop; let best = n; while (tiles[n] && tiles[n].offsetTop === high) { if (Math.abs(tiles[n].offsetLeft - t.offsetLeft) < Math.abs(tiles[best].offsetLeft - t.offsetLeft)) best = n; n += by; } return aim(best); };
    const what = { ArrowRight: () => aim(at + 1), ArrowLeft: () => aim(at - 1), ArrowDown: () => line(1), ArrowUp: () => line(-1), End: () => (filters && offset < total ? g.end() : aim(tiles.length - 1)), Home: () => (start > 0 ? g.go(0).then(() => g.focus(0)) : aim(0)) }[e.key];
    if (what) { e.preventDefault(); e.stopPropagation(); what().catch((x) => banner(x.message)); }
    else if (e.key === ' ' && pick && e.target.matches('a')) { e.preventDefault(); e.stopPropagation(); const i = loaded.find((x) => x.sha === t.dataset.sha); if (i) ticked(i, e.shiftKey && last ? isOn(last.sha) : !isOn(i.sha), e); }
  });
  const watch = new IntersectionObserver((e) => { if (e[0].isIntersecting) more().catch((x) => banner(x.message)); }, { rootMargin: '400px' });
  watch.observe(end);
  return g;
}
// The list that the item's page walks through with previous and next: where it is, the IDs that were loaded, and the filters to load more of it.
// at and left: the item that was looked at last, and when its page was left, so that the list opens there again.
const trail = {
  keep(what) { try { sessionStorage.setItem('kinfolioTrail', JSON.stringify({ ...what, back: location.hash })); } catch (e) { /* full: the page works without */ } },
  note(what) { const now = trail.now; if (now) try { sessionStorage.setItem('kinfolioTrail', JSON.stringify({ ...now, ...what })); } catch (e) { /* as above */ } },
  get now() { try { return JSON.parse(sessionStorage.getItem('kinfolioTrail')) || null; } catch (e) { return null; } },
};
// A few items in one line that can be scrolled sideways
function shelf(rows, { title, caption } = {}) {
  const visit = () => trail.keep({ title, shas: rows.map((i) => i.sha) });
  return el('ul', { class: 'shelf' }, rows.map((i) => tile(i, { caption, visit })));
}
// A passage with the found words between the characters 2 and 3
const marked = (passage) => passage.split(/(\x02[^\x03]*\x03)/).map((t) => (t[0] === '\x02' ? el('mark', {}, t.slice(1, -1)) : t));
// One item in a grid. Its text says what it is, for a screen reader too.
function tile(i, { href, pick, on, caption, visit, extra } = {}) {
  const [glyph, kind] = KIND[i.type] || KIND.document, title = i.title || i.name;
  return el('li', { class: `tile ${on ? 'on' : ''}`, 'data-sha': i.sha },
    el('a', { href: href ? href(i) : address('item', [i.sha]), onclick: visit, 'aria-label': `${kind}: ${title}${i.when ? `, ${whenText(i)}` : ''}` }, el('img', { src: pic.thumb(i), alt: '', loading: 'lazy' }),
      i.type !== 'photo' ? el('span', { class: 'kind', 'aria-hidden': 'true' }, i.seconds ? `${glyph} ${clockText(i.seconds)}` : glyph) : null,
      el('span', { class: 'cap' }, caption ? caption(i) : [el('span', {}, i.title || (i.type !== 'photo' ? i.name : '')), el('span', { class: 'muted' }, whenText(i))])),
    i.snippet ? el('p', { class: 'snippet' }, marked(i.snippet)) : null, extra ? extra(i) : null,
    pick ? el('label', { class: 'tick' }, el('input', { type: 'checkbox', checked: on, 'aria-label': `Choose ${title}`, onclick: (e) => pick(e.target.checked, e) })) : null);
}
// A tile as wide as its picture asks for, so that a row of them is one height. high: about how high
function shaped(t, i, high = 180) {
  const paper = i.type === 'document' || i.type === 'sound', ratio = i.width && i.height ? Math.min(2.6, Math.max(.55, i.turn % 180 ? i.height / i.width : i.width / i.height)) : paper ? .75 : 1.33;
  t.style.flex = `${ratio} 1 calc(var(--t-small, 1) * ${Math.round(ratio * high)}px)`; t.style.maxWidth = `calc(var(--t-small, 1) * ${Math.round(ratio * high * 1.45)}px)`; t.querySelector('img').style.aspectRatio = ratio;
  return t;
}
// "June 1959", "perhaps June 1959", "no date". core words for an unknown date are "Date not known".
const whenText = (i) => (!i.when || i.when === 'Date not known' ? 'no date' : `${i.date_status === 'suggested' ? 'perhaps ' : ''}${i.when}`);
// The line above the items of a year. "The 1960s" is no year: 196X
const decade = (i) => (/^\d{3}X$/.test(i.date || '') ? `The ${i.date.slice(0, 3)}0s` : i.year || 'No date');
const clockText = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
