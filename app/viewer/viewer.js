// KinFolio Viewer.html: the family's archive to look at, on any computer, without KinFolio. It only reads. A page from a drive can't fetch files, so every data file
// is a script that calls KF.<name>(...). The form of the data is in docs/DESIGN.md, section 5.
'use strict';

// <layout>
// t = { focus, whole (everybody is in it, also cousins and in-laws), people: [{ id, level, sex, born }], parents: [{ child, parent, how }], partners: [{ a, b, kind, ended }], siblings: [{ a, b }] (those without a parent in the drawing) }
// -> { at: Map(id -> { x, y }) (the middle of the card's top), lines: [{ kind, d, how, x, y, pair }], route(a, b) (a path between parent and child, or partners), box: { l, t, r, b } }
function layoutTree(t, { W = 150, H = 170, gap = 18, wide = 34, rise = 66, neck = 34 } = {}) {
  const who = new Map(t.people.map((p) => [p.id, p])), at = new Map(), placed = new Set(), step = W + gap, row = (level) => level * (H + rise);
  const born = (id) => { const y = /-?\d{3}[\dX]/.exec((who.get(id) || {}).born || ''); return y ? Number(y[0].replace(/X/g, '5')) : 99999; };
  const byAge = (a, b) => born(a) - born(b) || (a < b ? -1 : 1);
  const up = new Map(), down = new Map(), mates = new Map(), put = (m, k, v) => { if (!m.has(k)) m.set(k, []); m.get(k).push(v); };
  for (const l of t.parents) if (who.has(l.child) && who.has(l.parent)) { put(up, l.child, l); put(down, l.parent, l); }
  for (const l of t.partners) if (who.has(l.a) && who.has(l.b)) { put(mates, l.a, { id: l.b, l }); put(mates, l.b, { id: l.a, l }); }
  const beside = new Map(); for (const l of t.siblings || []) if (who.has(l.a) && who.has(l.b)) { put(beside, l.a, l.b); put(beside, l.b, l.a); }
  const linked = (id) => { const all = [id]; for (const x of all) for (const y of beside.get(x) || []) if (!all.includes(y)) all.push(y); return all; };
  const level = (id) => who.get(id).level, free = (id, n) => !placed.has(id) && level(id) === n;

  // A block is a part of the tree with its own places: { spots: [[id, x, level]], edge: Map(level -> [left, right]) }. Two blocks are put side by side as close
  // as their rows allow, not as wide as their widest rows.
  const spot = (block, id, x) => { block.spots.push([id, x, level(id)]); stretch(block, level(id), x - W / 2, x + W / 2); };
  const stretch = (block, n, l, r) => { const e = block.edge.get(n); block.edge.set(n, e ? [Math.min(e[0], l), Math.max(e[1], r)] : [l, r]); };
  const empty = () => ({ spots: [], edge: new Map() });
  const shift = (block, dx) => { block.spots.forEach((s) => { s[1] += dx; }); block.edge.forEach((e) => { e[0] += dx; e[1] += dx; }); return block; };
  const room = (a, b, space) => { let dx = -Infinity; for (const [n, e] of b.edge) if (a.edge.has(n)) dx = Math.max(dx, a.edge.get(n)[1] + space - e[0]); return dx === -Infinity ? 0 : dx; };
  const join = (a, b) => { a.spots.push(...b.spots); for (const [n, e] of b.edge) stretch(a, n, e[0], e[1]); return a; };
  const xOf = (block, id) => block.spots.find((s) => s[0] === id)[1];

  // Somebody with partners, and everything below them. The children of each couple stay together, in the order of the partners.
  function below(id) {
    const n = level(id), mine = (mates.get(id) || []).map((m) => m.id).filter((m) => free(m, n)).sort(byAge), line = [id, ...mine];
    if (mine.length > 1) { line.splice(0, 1); line.splice(1, 0, id); }          // two or more partners: one on the left, the others on the right
    line.forEach((p) => placed.add(p));
    const block = empty(); let kids = null;
    const children = [...new Set(line.flatMap((p) => (down.get(p) || []).map((l) => l.child)))].filter((c) => free(c, n + 1));
    const other = (c) => { const q = (up.get(c) || []).map((l) => l.parent).filter((p) => p !== id && line.includes(p)); return q.length ? line.indexOf(q[0]) : line.indexOf(id); };
    children.sort((a, b) => other(a) - other(b) || byAge(a, b));
    for (const c of children) {
      if (placed.has(c)) continue;
      const one = below(c);
      kids = kids ? join(kids, shift(one, room(kids, one, gap))) : one;
    }
    line.forEach((p, i) => spot(block, p, i * step));
    if (kids) {
      const row = kids.edge.get(n + 1), mid = (row[0] + row[1]) / 2, middle = ((line.length - 1) * step) / 2;
      join(block, shift(kids, middle - mid));
    }
    return block;
  }

  // Somebody with their brothers and sisters, and everybody above them. side: where the brothers and sisters go, so that a couple stands together.
  function above(id, side, couple = []) {
    const n = level(id), block = empty(); placed.add(id);
    const parents = [...new Set((up.get(id) || []).map((l) => l.parent))].filter((p) => free(p, n - 1)).sort((a, b) => (who.get(a).sex === 'F') - (who.get(b).sex === 'F') || byAge(a, b));
    const all = new Set((up.get(id) || []).map((l) => l.parent)), near = linked(id), kin = t.people.map((p) => p.id).filter((p) => free(p, n) && (near.includes(p) || (up.get(p) || []).some((l) => all.has(l.parent)))).sort(byAge);
    kin.forEach((p) => placed.add(p));
    const withOwn = (them) => them.flatMap((p) => { const own = (mates.get(p) || []).map((m) => m.id).filter((m) => free(m, n) && !couple.includes(m)).sort(byAge); own.forEach((m) => placed.add(m)); return [p, ...own]; });      // partners who are no parent here stand next to their own one
    if (side === 'both') {      // the one in the middle: with partners and everybody below; the older ones to the left, the younger to the right
      join(block, below(id));
      let [l, r] = block.edge.get(n);
      for (const p of withOwn(kin.filter((q) => byAge(q, id) < 0).reverse())) { spot(block, p, l - gap - W / 2); l -= step; }
      for (const p of withOwn(kin.filter((q) => byAge(q, id) > 0))) { spot(block, p, r + gap + W / 2); r += step; }
    } else {
      const line = withOwn([id, ...(side === 'left' ? [...kin].reverse() : kin)]); if (side === 'left') line.reverse();
      line.forEach((p, i) => spot(block, p, i * step));
    }
    if (parents.length) {
      let over = null; const seen = [];
      parents.forEach((p, i) => { if (placed.has(p)) return; seen.push(p); const one = above(p, i === 0 && parents.length > 1 ? 'left' : 'right', parents); over = over ? join(over, shift(one, room(over, one, i ? wide : gap))) : one; });
      if (over) {
        const xs = seen.map((p) => xOf(over, p)), mid = (Math.min(...xs) + Math.max(...xs)) / 2, own = [id, ...kin].map((p) => xOf(block, p));
        join(block, shift(over, (Math.min(...own) + Math.max(...own)) / 2 - mid));
      }
    }
    return block;
  }

  // Everybody who is left after the first block: one block for each line of descent, from its oldest down. Each hangs on somebody who has a place already, and comes as near as there is room.
  function hang(begin) {
    const all = empty(), taken = new Map(), x = new Map(), line = [];
    const near = (id) => [...(up.get(id) || []).map((l) => l.parent), ...(mates.get(id) || []).map((m) => m.id), ...(beside.get(id) || []), ...(down.get(id) || []).map((l) => l.child)];
    const oldest = (id) => { for (;;) { const p = (up.get(id) || []).map((l) => l.parent).filter((q) => free(q, level(id) - 1)); if (!p.length) return id; id = p.find((q) => up.has(q)) || p[0]; } };
    const settle = (block, want) => {
      const no = []; let dx = want, end = -Infinity, begin = 0;
      for (const [n, e] of block.edge) for (const [l, r] of taken.get(n) || []) no.push([l - wide - e[1], r + wide - e[0]]);
      no.sort((a, b) => a[0] - b[0]); no.push([Infinity, Infinity]);
      for (const [l, r] of no) { if (l >= end) { if (want > begin && want < end) dx = want - begin < end - want ? begin : end; begin = l; end = r; } else end = Math.max(end, r); }
      shift(block, dx); for (const [n, e] of block.edge) put(taken, n, e); for (const s of block.spots) { x.set(s[0], s[1]); line.push(s[0]); all.spots.push(s); }
    };
    settle(begin(oldest), 0);
    for (const id of line) for (const r of near(id)) if (!placed.has(r)) {
      let block = below(oldest(r));
      if ((up.get(r) || []).some((l) => l.parent === id)) for (const c of (down.get(id) || []).map((l) => l.child).filter((c) => free(c, level(r))).sort(byAge)) if (!placed.has(c)) { const one = below(c); block = join(block, shift(one, room(block, one, gap))); }      // the children of one parent stay together
      const those = new Set(near(id)), xs = block.spots.filter((s) => those.has(s[0])).map((s) => s[1]);
      settle(block, x.get(id) - (xs.length ? xs.reduce((a, b) => a + b) / xs.length : 0));
    }
    for (const s of all.spots) stretch(all, s[2], s[1] - W / 2, s[1] + W / 2);
    return all;
  }

  const whole = !who.has(t.focus) ? empty() : hang((oldest) => (t.whole ? below(oldest(t.focus)) : above(t.focus, 'both')));
  // Whoever is left (somebody who is reached in another way) stands at the end of their row
  for (const p of t.people) if (!placed.has(p.id)) { const one = empty(); placed.add(p.id); spot(one, p.id, 0); join(whole, shift(one, room(whole, one, wide))); }
  // One person in two rows can't be; two cards on one spot can't be either: push apart what still touches
  const rows = new Map(); whole.spots.forEach((s) => put(rows, s[2], s));
  for (const line of rows.values()) { line.sort((a, b) => a[1] - b[1]); for (let i = 1; i < line.length; i++) line[i][1] = Math.max(line[i][1], line[i - 1][1] + W + 8); }
  const zero = whole.spots.length ? (whole.spots.find((s) => s[0] === t.focus) || whole.spots[0])[1] : 0;
  for (const [id, x, n] of whole.spots) at.set(id, { x: Math.round(x - zero), y: row(n) });

  // The lines. A family is the parents of a child by birth (or the one adopting parent, and so on); its children hang from one bar.
  const lines = [], families = new Map(), key = (...ids) => [...ids].sort().join(' ');
  for (const [child, links] of up) for (const birth of [true, false]) {
    const those = links.filter((l) => (l.how === 'birth') === birth); if (!those.length) continue;
    const parents = birth ? [those.map((l) => l.parent)] : [...new Set(those.map((l) => l.how))].map((h) => those.filter((l) => l.how === h).map((l) => l.parent));
    parents.forEach((ps) => { const how = birth ? 'birth' : those.find((l) => ps.includes(l.parent)).how, k = key(...ps) + how; if (!families.has(k)) families.set(k, { parents: ps, how, children: [] }); families.get(k).children.push(child); });
  }
  const neighbours = (a, b) => { const l = Math.min(at.get(a).x, at.get(b).x), r = Math.max(at.get(a).x, at.get(b).x), y = at.get(a).y; return y === at.get(b).y && ![...at.values()].some((p) => p.y === y && p.x > l && p.x < r); };
  const bus = [], couples = new Map(), roads = new Map(), joined = new Set();
  const lane = (y, l, r) => { let n = 0; while (bus.some((b) => b.y === y && b.n === n && b.l < r + 6 && b.r > l - 6)) n++; bus.push({ y, l, r, n }); return n; };
  const couple = (a, b) => {
    const k = key(a, b); if (couples.has(k)) return couples.get(k);
    const p = at.get(a), q = at.get(b), y = p.y + neck; let made;
    if (p.y !== q.y) made = { x: (p.x + q.x) / 2, y: Math.max(p.y, q.y) + H, d: `M${p.x} ${p.y + H}V${Math.max(p.y, q.y) + H + 8}H${q.x}V${q.y + H}` };
    else if (neighbours(a, b)) made = { x: (p.x + q.x) / 2, y, d: `M${Math.min(p.x, q.x) + neck} ${y}H${Math.max(p.x, q.x) - neck}` };
    else { const low = p.y + H + 9; made = { x: (p.x + q.x) / 2, y: low, d: `M${p.x} ${p.y + H}V${low}H${q.x}V${q.y + H}` }; }
    couples.set(k, made); return made;
  };
  for (const l of t.partners) if (at.has(l.a) && at.has(l.b)) { const c = couple(l.a, l.b); lines.push({ kind: 'partner', d: c.d, ended: !!(l.ended || l.kind === 'divorced'), x: c.x, y: c.y, pair: [l.a, l.b] }); roads.set(key(l.a, l.b), c.d); joined.add(key(l.a, l.b)); }
  for (const f of [...families.values()].sort((a, b) => a.children.length - b.children.length)) {
    const [a, b] = f.parents; let from;
    if (f.parents.length > 1) { from = couple(a, b); if (!joined.has(key(a, b))) { joined.add(key(a, b)); lines.push({ kind: 'partner', d: from.d, only: true, x: from.x, y: from.y, pair: [a, b] }); } } else from = { x: at.get(a).x, y: at.get(a).y + H };
    const xs = [from.x, ...f.children.map((c) => at.get(c).x)], top = Math.min(...f.children.map((c) => at.get(c).y)), l = Math.min(...xs), r = Math.max(...xs), dx = f.how === 'birth' ? 0 : 14;
    const y = top - rise / 2 + 6 + lane(top, l, r) * 9 - 9 * (f.how !== 'birth');
    lines.push({ kind: 'family', how: f.how, d: `M${from.x} ${from.y}V${y}` + (r > l ? `M${l} ${y}H${r + (at.get(f.children[0]).x === r ? dx : 0)}` : '') + f.children.map((c) => `M${at.get(c).x + dx} ${y}V${at.get(c).y}`).join(''), pair: [...f.parents, ...f.children],
      words: f.how === 'birth' ? [] : f.children.map((c) => ({ x: at.get(c).x + dx + 6, y: at.get(c).y - 7, text: f.how })) });
    for (const c of f.children) for (const p of f.parents) {
      const start = f.parents.length > 1 && from.y === at.get(p).y + neck ? `M${at.get(p).x} ${from.y}H${from.x}` : f.parents.length > 1 ? `M${at.get(p).x} ${at.get(p).y + H}V${from.y}H${from.x}` : `M${from.x} ${from.y}`;
      roads.set(key(p, c), `${start}V${y}H${at.get(c).x + dx}V${at.get(c).y}`);
    }
  }
  const deep = Math.min(24, bus.reduce((n, b) => Math.max(n, b.n), 0));       // many bars between two rows: more room between the rows
  if (t.whole && rise < 2 * (deep * 9 + 15)) return layoutTree(t, { W, H, gap, wide, neck, rise: 2 * (deep * 9 + 15) });
  for (const l of t.siblings || []) if (at.has(l.a) && at.has(l.b) && !(up.get(l.a) || []).some((x) => (up.get(l.b) || []).some((y) => y.parent === x.parent))) {      // brothers and sisters without a parent to hang from: a bar over both
    const p = at.get(l.a), q = at.get(l.b), y = Math.min(p.y, q.y) - 12, d = `M${p.x} ${p.y}V${y}H${q.x}V${q.y}`;
    lines.push({ kind: 'sibling', how: 'birth', d, x: (p.x + q.x) / 2, y, pair: [l.a, l.b] }); roads.set(key(l.a, l.b), d);
  }
  const all = [...at.values()], box = all.length ? { l: Math.min(...all.map((p) => p.x)) - W / 2, r: Math.max(...all.map((p) => p.x)) + W / 2, t: Math.min(...all.map((p) => p.y)), b: Math.max(...all.map((p) => p.y)) + H } : { l: 0, r: 0, t: 0, b: 0 };
  return { at, lines, box, W, H, neck, route: (a, b) => roads.get(key(a, b)) || null };
}
// </layout>

(() => {
  const main = document.getElementById('main'), DATA = 'viewer/data/', got = {}, chunks = new Map(), texts = new Map(), links = new Map(), waiting = new Map();
  window.KF = { about(v) { got.about = v; }, people(v) { got.people = v; }, family(v) { got.family = v; }, things(v) { got.things = v; }, items(n, v) { chunks.set(n, v); }, text(n, v) { texts.set(n, v); }, of(id, v) { links.set(id, v); } };

  // ---- small helpers
  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v == null || v === false) continue; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? '' : v);
    e.append(...kids.flat(3).filter((k) => k != null && k !== false && k !== '')); return e;
  }
  const NS = 'http://www.w3.org/2000/svg', svg = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v); e.append(...kids); return e; };
  const many = (n, one, more) => `${n.toLocaleString()} ${n === 1 ? one : more || `${one}s`}`, plain = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(), year = (d) => { const m = /\d{3}[\dX]/.exec(d || ''); return m ? Number(m[0].replace(/X/g, '0')) : null; };
  const initials = (n) => String(n || '?').split(/\s+/).filter(Boolean).map((w) => w[0]).filter((c, i, all) => i === 0 || i === all.length - 1).join('').toUpperCase() || '?';
  const face = (p) => el('span', { class: 'face', 'aria-hidden': 'true' }, p.face ? el('img', { src: p.face, alt: '', loading: 'lazy' }) : initials(p.name));
  const KIND = { photo: 'photo', video: 'video', sound: 'sound', document: 'paper' }, when = (i) => (i.when ? (i.guess ? `perhaps ${i.when}` : i.probably ? `probably ${i.when}` : i.when) : 'date not known'), titleOf = (i) => i.title || i.name || 'Not here any more';

  // ---- the data files, each loaded when it is needed
  function load(name, there) {
    if (there()) return Promise.resolve();
    if (!waiting.has(name)) {
      waiting.set(name, new Promise((done, fail) => {
        const s = document.createElement('script'), over = () => { waiting.delete(name); s.remove(); };
        s.src = DATA + name; s.onload = () => { over(); if (there()) done(); else fail(new Error(`${DATA + name} can\u2019t be read`)); }; s.onerror = () => { over(); fail(new Error(`${DATA + name} is missing or can\u2019t be read`)); };
        document.head.append(s);
      }));
    }
    return waiting.get(name);
  }
  const four = (n) => String(n).padStart(4, '0'), chunkOf = (n) => Math.floor(n / got.about.chunk);
  const loadChunk = (c) => load(`items-${four(c)}.js`, () => chunks.has(c)), loadText = (c) => load(`text-${four(c)}.js`, () => texts.has(c));
  async function item(n) { await loadChunk(chunkOf(n)); return chunks.get(chunkOf(n))[n % got.about.chunk]; }
  async function itemsOf(numbers) { await Promise.all([...new Set(numbers.map(chunkOf))].map(loadChunk)); return Promise.all(numbers.map(item)); }
  async function of(id) { await load(`of/${id}.js`, () => links.has(id)); return links.get(id); }
  // The year of an item by its number, without loading it: about.years says where each year begins
  function yearOf(n) { const y = got.about.years; let a = 0, b = y.length - 1; while (a <= b) { const m = (a + b) >> 1; if (n < y[m][1]) b = m - 1; else if (n >= y[m][1] + y[m][2]) a = m + 1; else return y[m][0]; } return null; }

  // ---- a list of items as pictures. numbers: which; it loads them in parts, when they come into view
  const trail = { list: null, title: '' };
  const range = (from, count) => ({ length: count, slice: (a, b) => Array.from({ length: Math.max(0, Math.min(b, count) - a) }, (_, i) => from + a + i), indexOf: (n) => (n >= from && n < from + count ? n - from : -1), at: (i) => (i >= 0 && i < count ? from + i : undefined) });
  function tile(i, list, title) {
    return el('li', { class: 'tile' }, el('a', { href: `#item/${i.n}`, onclick: () => { trail.list = list; trail.title = title; } }, i.small ? el('img', { src: i.small, alt: '', loading: 'lazy' }) : el('span', { class: 'blank' }, KIND[i.type] || ''), i.type !== 'photo' ? el('span', { class: 'kind' }, KIND[i.type]) : null, el('span', { class: 'cap' }, el('span', {}, i.title || (i.type === 'photo' ? '' : i.name)), el('span', { class: 'muted' }, when(i)))));
  }
  function tiles(list, title, size = 48) {
    const grid = el('ul', { class: 'tiles' }), rest = el('div', { class: 'theRest', role: 'status' }), node = el('div', {}, grid, rest); let n = 0;
    const more = async () => {
      rest.textContent = 'Loading'; const part = list.slice(n, n + size);
      try { const found = await itemsOf(part); n += part.length; grid.append(...found.map((i) => tile(i, list, title))); rest.replaceChildren(...(n < list.length ? [el('button', { type: 'button', onclick: more }, `Show more of ${list.length.toLocaleString()}`)] : [])); } catch (e) { rest.replaceChildren(problem(e), el('button', { type: 'button', onclick: more }, 'Try again')); }
    };
    if ('IntersectionObserver' in window) { const seen = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { seen.disconnect(); more(); } }, { rootMargin: '400px' }); seen.observe(node); rest.textContent = 'Loading'; } else more();
    return node;
  }
  const problem = (e) => el('div', { class: 'note', role: 'alert' }, el('p', {}, el('b', {}, 'This part can\u2019t be shown.'), ` ${e.message}.`), el('p', {}, 'The photos themselves are in the folder archive, then originals, beside this page. Another copy of the drive may still have the missing part.'));

  // ---- the family
  const people = new Map(), things = new Map(), up = new Map(), down = new Map(), mates = new Map(), sibs = new Map(), put = (m, k, v) => { if (!m.has(k)) m.set(k, []); m.get(k).push(v); };
  function prepare() {
    for (const p of got.people) people.set(p.id, p);
    for (const kind of ['place', 'event', 'group']) for (const t of got.things[kind] || []) things.set(t.id, { ...t, kind });
    for (const [child, parent, how] of got.family.parents) { put(up, child, { child, parent, how }); put(down, parent, { child, parent, how }); }
    for (const [a, b] of got.family.siblings || []) { put(sibs, a, b); put(sibs, b, a); }        // brothers and sisters whose parents nobody has named
    for (const [a, b, l] of got.family.partners) { const link = { ...(l || {}), a, b }; if (link.to) link.ended = true; put(mates, a, { id: b, link }); put(mates, b, { id: a, link }); }
  }
  const byAge = (a, b) => (year((people.get(a) || {}).born) || 9999) - (year((people.get(b) || {}).born) || 9999), unique = (l) => [...new Set(l)].filter((i) => people.has(i)), parentsOf = (id) => unique((up.get(id) || []).map((l) => l.parent)), childrenOf = (id) => unique((down.get(id) || []).map((l) => l.child)).sort(byAge), partnersOf = (id) => unique((mates.get(id) || []).map((m) => m.id)), siblingsOf = (id) => { const all = [id]; for (const x of all) for (const y of sibs.get(x) || []) if (!all.includes(y)) all.push(y); return unique([...parentsOf(id).flatMap(childrenOf), ...all]).filter((x) => x !== id).sort(byAge); };
  const word = (p, m, f, x) => (p.sex === 'M' ? m : p.sex === 'F' ? f : x);
  function around(focus) {
    const t = { focus, people: [], parents: [], partners: [], siblings: [] }, here = new Map();
    const add = (id, level, relation) => { if (here.has(id) || here.size > 160) return false; const p = people.get(id); here.set(id, level); t.people.push({ ...p, level, relation }); return true; };
    const rise = (id, n) => { for (const q of parentsOf(id)) { const p = people.get(q); if (add(q, -n, n === 1 ? word(p, 'father', 'mother', 'parent') : word(p, 'grandfather', 'grandmother', 'grandparent')) && n < 2) rise(q, n + 1); } };
    const fall = (id, n) => { if (n > 0) for (const m of partnersOf(id)) add(m, n - 1, n === 1 ? word(people.get(m), 'husband', 'wife', 'partner').replace(/husband|wife/, (w) => ((mates.get(id) || []).some((x) => x.id === m && x.link.kind === 'married' && !x.link.ended) ? w : 'partner')) : ''); if (n > 2) return; for (const c of childrenOf(id)) if (add(c, n, n === 1 ? word(people.get(c), 'son', 'daughter', 'child') : word(people.get(c), 'grandson', 'granddaughter', 'grandchild'))) fall(c, n + 1); };
    add(focus, 0, ''); rise(focus, 1); fall(focus, 1); siblingsOf(focus).forEach((s) => add(s, 0, word(people.get(s), 'brother', 'sister', 'brother or sister')));
    for (const id of here.keys()) { for (const l of up.get(id) || []) if (here.has(l.parent)) t.parents.push(l); for (const m of mates.get(id) || []) if (here.has(m.id) && id === m.link.a) t.partners.push(m.link); for (const s of sibs.get(id) || []) if (here.has(s) && id < s) t.siblings.push({ a: id, b: s }); }
    for (const p of t.people) p.hidden = unique([...parentsOf(p.id), ...childrenOf(p.id), ...partnersOf(p.id)]).filter((x) => !here.has(x)).length;
    return t;
  }

  // ---- the pages: each gives the nodes of its page back
  const P = {};
  P.tree = async (id) => {
    if (!people.size) return [heading('The family'), el('p', { class: 'empty' }, 'Nobody is in the family tree of this archive yet.'), el('p', {}, el('a', { class: 'go', href: '#years' }, 'Look at the photos by year'))];
    const focus = people.has(id) ? id : got.about.start || got.people[0].id, t = around(focus), plan = layoutTree(t), world = el('div', { class: 'world' }), view = el('div', { class: 'treeView', role: 'group' }, world), now = { x: 0, y: 0, k: 1 }, p = people.get(focus);
    view.setAttribute('aria-label', `The family of ${p.name}. Arrow keys go to parents, children and whoever stands beside.`);
    world.append(svg('svg', { class: 'ink', 'aria-hidden': 'true' }, ...plan.lines.flatMap((l) => [svg('path', { d: l.d, class: l.kind === 'partner' ? (l.ended ? 'ended' : '') : l.how === 'birth' ? '' : 'other' }), ...(l.words || []).map((w) => svg('text', { x: w.x, y: w.y }, w.text))])));
    const cards = new Map(), place = () => { world.style.transform = `translate(${now.x}px, ${now.y}px) scale(${now.k})`; view.classList.toggle('far', now.k < .87); }; let dragged = false;
    for (const q of t.people) {
      const { x, y } = plan.at.get(q.id), a = el('a', { class: 'kinCard', href: q.id === focus ? `#person/${q.id}` : `#tree/${q.id}`, tabindex: q.id === focus ? null : -1, draggable: 'false', 'aria-label': [q.name, q.relation, q.years].filter(Boolean).join(', '), onclick: (e) => { if (dragged) e.preventDefault(); } }, face(q), el('span', { class: 'name' }, q.name), q.relation ? el('span', { class: 'word' }, q.relation) : null, el('span', { class: 'when' }, q.years));
      const spot = el('div', { class: `kinSpot ${q.id === focus ? 'focus' : ''}` }, a, q.hidden ? el('button', { type: 'button', class: 'more', tabindex: -1, 'aria-label': `${q.hidden} more around ${q.name}`, title: `${q.hidden} more around ${q.name}`, onclick: () => { location.hash = `#tree/${q.id}`; } }, `+${q.hidden}`) : null);
      spot.style.transform = `translate(${x - plan.W / 2}px, ${y}px)`; a.querySelectorAll('img').forEach((i) => { i.draggable = false; }); cards.set(q.id, a); world.append(spot);
    }
    const fit = (all) => { const w = view.clientWidth, h = view.clientHeight, b = plan.box, whole = Math.min((w - 36) / (b.r - b.l), (h - 60) / (b.b - b.t)); now.k = Math.min(1, Math.max(all ? .2 : w < 600 ? .62 : .72, whole)); now.x = (b.r - b.l) * now.k <= w ? w / 2 - ((b.l + b.r) / 2) * now.k : w / 2; now.y = (b.b - b.t) * now.k <= h - 40 ? h / 2 - ((b.t + b.b) / 2) * now.k + 12 : h / 2 - 75 * now.k; place(); };
    const zoom = (by, cx = view.clientWidth / 2, cy = view.clientHeight / 2) => { const k = Math.min(1.6, Math.max(.2, now.k * by)); now.x = cx - ((cx - now.x) * k) / now.k; now.y = cy - ((cy - now.y) * k) / now.k; now.k = k; place(); };
    const fingers = new Map(); let start = null;
    view.addEventListener('pointerdown', (e) => { if (e.button) return; fingers.set(e.pointerId, { x: e.clientX, y: e.clientY }); start = { x: e.clientX, y: e.clientY }; dragged = false; });
    view.addEventListener('pointermove', (e) => { const f = fingers.get(e.pointerId); if (!f || (!dragged && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6)) return; if (!dragged) { dragged = true; view.setPointerCapture(e.pointerId); view.classList.add('grabbed'); } const o = [...fingers].filter(([i]) => i !== e.pointerId).map(([, v]) => v)[0], r = view.getBoundingClientRect(); if (o) { const was = Math.hypot(f.x - o.x, f.y - o.y); if (was) zoom(Math.hypot(e.clientX - o.x, e.clientY - o.y) / was, (e.clientX + o.x) / 2 - r.left, (e.clientY + o.y) / 2 - r.top); } else { now.x += e.clientX - f.x; now.y += e.clientY - f.y; place(); } f.x = e.clientX; f.y = e.clientY; });
    for (const end of ['pointerup', 'pointercancel']) view.addEventListener(end, (e) => { fingers.delete(e.pointerId); view.classList.remove('grabbed'); setTimeout(() => { dragged = false; }, 0); });
    view.addEventListener('wheel', (e) => { e.preventDefault(); const r = view.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0014)), e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    view.addEventListener('keydown', (e) => {
      const a = [...cards].find(([, c]) => c === document.activeElement); if (!a || e.ctrlKey || e.altKey || e.metaKey) return; const me = plan.at.get(a[0]), near = (ids) => ids.filter((i) => plan.at.has(i)).sort((x, y) => Math.abs(plan.at.get(x).x - me.x) - Math.abs(plan.at.get(y).x - me.x))[0], row = (dir) => [...plan.at.keys()].filter((i) => plan.at.get(i).y === me.y && (plan.at.get(i).x - me.x) * dir > 0);
      const to = { ArrowUp: () => near(parentsOf(a[0])), ArrowDown: () => near(childrenOf(a[0])), ArrowLeft: () => near(row(-1)), ArrowRight: () => near(row(1)) }[e.key];
      if (to) { e.preventDefault(); const next = to(); if (!next) return; cards.forEach((c, i) => { c.tabIndex = i === next ? 0 : -1; }); cards.get(next).focus({ preventScroll: true }); const q = plan.at.get(next), x = now.x + q.x * now.k, y = now.y + q.y * now.k; if (x < 80) now.x += 80 - x; if (x > view.clientWidth - 80) now.x -= x - view.clientWidth + 80; if (y < 10) now.y += 10 - y; if (y + 150 * now.k > view.clientHeight - 10) now.y -= y + 150 * now.k - view.clientHeight + 10; place(); } else if (e.key === '+' || e.key === '=') zoom(1.2); else if (e.key === '-') zoom(1 / 1.2); else if (e.key === '0') fit(true);
    });
    const shelf = p.count ? el('div', {}) : el('p', { class: 'muted' }, 'There are no photos with this name.');
    if (p.count) of(focus).then((l) => { const all = unique2([...l.in, ...l.wrote, ...l.about]); shelf.append(tiles(all.slice(0, 6), p.name, 6)); }).catch(() => {});
    main.classList.add('whole'); requestAnimationFrame(() => { fit(); cards.get(focus).focus({ preventScroll: true }); });
    leave = () => { main.classList.remove('whole'); removeEventListener('resize', refit); }; const refit = () => fit(); addEventListener('resize', refit);
    return [el('div', { class: 'stage' }, el('div', { class: 'canvas' }, view, el('p', { class: 'treeHint' }, 'Press somebody to see the family around them. Drag to look around.'), el('div', { class: 'zoom' }, el('button', { type: 'button', 'aria-label': 'Smaller', onclick: () => zoom(.8) }, '\u2212'), el('button', { type: 'button', 'aria-label': 'Larger', onclick: () => zoom(1.25) }, '+'), el('button', { type: 'button', onclick: () => fit(true) }, 'All of it'))), el('aside', { class: 'sheet', 'aria-label': 'Who this is' }, face(p), heading(p.name), el('p', { class: 'muted' }, p.years), el('a', { class: 'go', href: `#person/${p.id}` }, 'See this life'), shelf))];
  };
  const unique2 = (l) => [...new Set(l)].sort((a, b) => a - b);
  const heading = (t) => el('h1', { tabindex: -1 }, t);
  const chip = (p, extra) => el('a', { class: 'chip', href: `#person/${p.id}` }, face(p), el('span', {}, el('span', { class: 'name' }, p.name), extra ? el('span', { class: 'muted small' }, ` ${extra}`) : null)), thingChip = (id) => { const t = things.get(id); return t ? el('a', { class: 'chip plain', href: `#thing/${id}` }, t.name) : null; };

  // What the author wrote. More than one text as long as the family hasn't settled which it is
  P.welcome = async () => { const w = got.about.welcome || []; return [heading('Welcome'), w.length > 1 ? el('p', { class: 'muted' }, 'More than one person wrote something here. All of it is kept.') : null, ...w.map(([by, t]) => el('section', { class: 'words' }, el('div', { class: 'prose' }, t), by ? el('p', { class: 'muted' }, by) : null)),
    el('div', { class: 'row' }, people.size ? el('a', { class: 'go', href: '#tree' }, 'The family tree') : null, el('a', { class: 'go', href: '#years' }, 'Year by year'), things.size ? el('a', { class: 'go', href: '#events' }, 'What happened') : null)]; };

  P.people = async () => [heading('Everybody'), el('p', { class: 'muted' }, many(people.size, 'person', 'people')), el('div', { class: 'who' }, got.people.map((p) => el('a', { href: `#person/${p.id}` }, face(p), el('div', {}, el('span', { class: 'name' }, p.name), el('span', { class: 'muted small' }, [p.years, p.count ? many(p.count, 'item') : ''].filter(Boolean).join(', '))))))];

  P.person = async (id) => {
    const p = people.get(id); if (!p) return missing('That person');
    const l = await of(id), all = unique2([...l.in, ...l.wrote, ...l.about]), born = year(p.born), parts = new Map(), wrote = new Set(l.wrote), NAMES = { 2: 'Twenties', 3: 'Thirties', 4: 'Forties', 5: 'Fifties', 6: 'Sixties', 7: 'Seventies', 8: 'Eighties', 9: 'Nineties' };
    for (const n of all) {
      const y = yearOf(n), age = y == null || born == null ? null : y - born, died = year(p.died), decade = age == null ? null : Math.floor(age / 10);
      const name = y == null ? 'No date' : died && y > died ? 'After' : born == null ? `The ${Math.floor(y / 10) * 10}s` : age < 0 ? 'Before' : age < 13 ? 'Childhood' : age < 20 ? 'Growing up' : NAMES[decade] || `${decade * 10} and older`; put(parts, name, n);
    }
    const kin = [['Parents', parentsOf(id)], [partnersOf(id).length === 1 ? 'Partner' : 'Partners', partnersOf(id)], ['Brothers and sisters', siblingsOf(id)], ['Children', childrenOf(id)]].filter(([, x]) => x.length), where = (what, d, w) => (d || w ? `${what} ${[d, w && `in ${w}`].filter(Boolean).join(' ')}` : '');
    return [el('div', { class: 'lifeTop' }, face(p), el('div', {}, heading(p.name), el('p', { class: 'muted' }, [p.years, p.also.length ? `also ${p.also.join(', ')}` : ''].filter(Boolean).join(' \u00B7 ')), p.born_place || p.died_place ? el('p', {}, [p.born_place && where('Born', null, p.born_place), p.died_place && where('Died', null, p.died_place)].filter(Boolean).join('. ')) : null, p.note ? el('p', { class: 'prose' }, p.note) : null, el('p', {}, [l.in.length ? `In ${many(l.in.length, 'photo or video', 'photos and videos')}` : '', wrote.size ? `wrote ${many(wrote.size, 'paper')}` : '', l.about.length ? `${many(l.about.length, 'paper')} about ${word(p, 'him', 'her', 'them')}` : ''].filter(Boolean).join(', ')), el('div', { class: 'row' }, el('a', { class: 'go', href: `#tree/${id}` }, 'In the family tree')))),
      kin.length ? el('div', { class: 'kin' }, kin.map(([t, ids]) => el('section', {}, el('h2', {}, t), el('div', { class: 'chips' }, ids.map((i) => chip(people.get(i), people.get(i).years)))))) : null, wrote.size && l.in.length ? el('section', {}, el('h2', {}, `Written by ${p.name}`), tiles(unique2(l.wrote), `Written by ${p.name}`, 12)) : null,
      ...[...parts].map(([name, those]) => { const ys = those.map(yearOf).filter((y) => y != null), a = ys[0], b = ys.at(-1); return el('section', { class: 'chapter' }, el('div', {}, el('h2', {}, name), el('p', { class: 'muted small' }, [a ? (a === b ? a : `${a} to ${b}`) : '', many(those.length, 'item')].filter(Boolean).join(', '))), tiles(those, p.name, 24)); }), all.length ? null : el('p', { class: 'empty' }, `Nobody has tagged ${p.name} in a photo or paper yet.`)];
  };

  P.item = async (id) => {
    const n = Number(id); if (!(n >= 0 && n < got.about.items)) return missing('That photo or paper');
    const i = await item(n), list = trail.list && trail.list.indexOf(n) >= 0 ? trail.list : range(0, got.about.items), k = list.indexOf(n), step = (d, t) => { const to = d + k < 0 ? undefined : list.at(k + d); return el('a', { class: `go ${to === undefined ? 'off' : ''}`, href: to === undefined ? null : `#item/${to}`, 'data-step': d }, t); };
    if (!i || !i.sha) return missing('That photo or paper');
    const text = i.text ? (await loadText(chunkOf(n)), texts.get(chunkOf(n))[n]) : null, open = i.file ? el('a', { class: 'go', href: i.file, target: '_blank', rel: 'noopener' }, 'Open the original file') : null, picture = (src) => { const img = el('img', { src, alt: `${titleOf(i)}${i.describe ? `: ${i.describe}` : ''}` }); img.onerror = () => img.replaceWith(el('p', { class: 'note' }, 'This browser can\u2019t show it, or the file is missing. Try "Open the original file".')); return img; };
    const show = i.type === 'video' ? el('video', { controls: true, preload: 'metadata', poster: i.small, src: i.view || i.file }) : i.type === 'sound' ? el('audio', { controls: true, src: i.view || i.file }) : i.type === 'document' && /\.pdf$/i.test(i.view || '') ? el('iframe', { class: 'pages', src: `${i.view}#view=FitH&navpanes=0`, title: titleOf(i) }) : i.type === 'document' && !/\.jpe?g$/i.test(i.view || '') && text ? null : i.views ? i.views.filter(Boolean).map(picture) : i.view || (i.type === 'photo' && i.file) || i.small ? picture(i.view || (i.type === 'photo' ? i.file : i.small)) : el('p', { class: 'muted' }, 'There is no picture of it.');
    const those = i.people.filter(([p]) => people.has(p)), group = (role, t) => { const x = those.filter(([, r]) => r === role); return x.length ? [el('h2', {}, t), el('div', { class: 'chips' }, x.map(([p, , maybe]) => chip(people.get(p), maybe ? 'probably' : '')))] : null; }, folder = decodeURIComponent(i.file || '').split('/').slice(0, -1).join(' \u203A ');
    const tags = (t, ids) => (ids.length ? [el('h2', {}, t), el('div', { class: 'chips' }, ids.map(thingChip))] : null);
    leave = () => removeEventListener('keydown', keys); const keys = (e) => { if (e.target.matches('input, video, audio') || e.ctrlKey || e.altKey || e.metaKey) return; const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key], a = d && document.querySelector(`[data-step="${d}"]`); if (a && a.hasAttribute('href')) location.hash = a.getAttribute('href'); }; addEventListener('keydown', keys);
    return [el('div', { class: 'row stepper' }, step(-1, '\u2190 Previous'), el('span', { class: 'muted' }, `${(k + 1).toLocaleString()} of ${list.length.toLocaleString()}${list === trail.list && trail.title ? `, ${trail.title}` : ''}`), step(1, 'Next \u2192')), el('div', { class: 'item' }, el('div', {}, show ? el('div', { class: 'picture' }, show) : null, text ? [el('h2', {}, i.draft ? 'What it says (a draft, read by a computer)' : 'What it says'), el('div', { class: 'prose' }, text)] : null),
      el('div', {}, heading(titleOf(i)), el('p', { class: 'muted' }, [when(i), KIND[i.type], i.pages > 1 ? many(i.pages, 'page') : ''].filter(Boolean).join(' \u00B7 ')), i.note ? el('p', { class: 'prose' }, i.note) : null, i.describe ? el('p', {}, i.describe) : null, group('in', 'Who is in it'), group('wrote', 'Who wrote it'), group('about', 'Who it is about'), i.stories.length ? [el('h2', {}, i.stories.length === 1 ? 'A story' : 'Stories'), i.stories.map(([by, s]) => el('div', { class: 'story' }, el('p', { class: 'prose' }, s), by ? el('p', { class: 'muted small' }, `Told by ${by}`) : null))] : null, tags('Where', i.places), tags('What was going on', i.events), tags('Albums', i.groups), el('h2', {}, 'The file'), el('p', {}, open), el('p', { class: 'path' }, folder), el('p', { class: 'path' }, i.name)))];
  };

  const undated = () => { const y = got.about.years.at(-1), from = y ? y[1] + y[2] : 0; return range(from, got.about.items - from); };
  const loose = ([y, , c, d], short) => (d === c ? short || `Some time in the ${Math.floor(y / 10) * 10}s` : String(y)), howMany = ([y, , c, d]) => `${many(c, 'item')}${d && d < c ? `, ${d.toLocaleString()} from some time in the ${Math.floor(y / 10) * 10}s` : ''}`;
  P.years = async () => { const decades = new Map(); for (const y of got.about.years) put(decades, Math.floor(y[0] / 10) * 10, y); const u = undated(); return [heading('Years'), el('p', { class: 'muted' }, many(got.about.items, 'photo, video or paper', 'photos, videos and papers')), ...[...decades].map(([d, ys]) => el('section', { class: 'decade' }, el('h2', {}, `The ${d}s`), el('div', { class: 'years' }, ys.map((x) => el('a', { href: `#year/${x[0]}` }, el('b', {}, loose(x, 'Some year')), el('span', { class: 'muted small' }, howMany(x))))))), u.length ? el('section', { class: 'decade' }, el('h2', {}, 'Without a date'), el('div', { class: 'years' }, el('a', { href: '#undated' }, el('b', {}, 'No date'), el('span', { class: 'muted small' }, many(u.length, 'item'))))) : null]; };
  P.year = async (y) => { const at = got.about.years.findIndex((x) => x[0] === Number(y)); if (at < 0) return missing('Anything from that year'); const [, from, c] = got.about.years[at], other = (d, t) => { const o = got.about.years[at + d]; return o ? el('a', { class: 'go', href: `#year/${o[0]}` }, t(o[0])) : null; }; return [heading(loose(got.about.years[at])), el('p', { class: 'muted' }, howMany(got.about.years[at])), el('div', { class: 'row' }, other(-1, (o) => `\u2190 ${o}`), other(1, (o) => `${o} \u2192`)), el('div', { class: 'theRest' }, tiles(range(from, c), y))]; };
  P.undated = async () => [heading('Without a date'), el('p', { class: 'muted' }, 'Nobody knows yet when these are from.'), el('div', { class: 'theRest' }, tiles(undated(), 'Without a date'))];
  const listing = (kind, title, none) => async () => { const those = got.things[kind] || []; return [heading(title), those.length ? el('div', { class: 'who' }, those.map((t) => el('a', { href: `#thing/${t.id}` }, el('div', {}, el('span', { class: 'name' }, t.name), el('span', { class: 'muted small' }, [t.when, many(t.count, 'item')].filter(Boolean).join(', '))))))  : el('p', { class: 'empty' }, none)]; };
  P.places = listing('place', 'Places', 'No places have been named yet.'); P.events = listing('event', 'Events', 'No events have been named yet.'); P.albums = listing('group', 'Albums', 'There are no albums yet.');
  P.thing = async (id) => { const t = things.get(id); if (!t) return missing('That place or event'); const l = await of(id), at = t.kind === 'place' ? (got.things.event || []).filter((e) => e.place === id) : []; return [heading(t.name), el('p', { class: 'muted' }, [t.when, t.also.length ? `also ${t.also.join(', ')}` : '', many(l.items.length, 'item')].filter(Boolean).join(' \u00B7 ')), t.address ? el('p', {}, t.address) : null, t.note ? el('p', { class: 'prose' }, t.note) : null, t.place && things.has(t.place) ? el('div', { class: 'chips' }, thingChip(t.place)) : null, at.length ? [el('h2', {}, 'What happened here'), el('div', { class: 'chips' }, at.map((e) => thingChip(e.id)))] : null, l.items.length ? el('div', { class: 'theRest' }, tiles(unique2(l.items), t.name)) : el('p', { class: 'empty' }, 'Nothing is tagged with it yet.')]; };

  // Searching: names at once, then every item file, one after the other, with progress and Stop
  P.find = async (...parts) => {
    const said = parts.join('/'), words = plain(said).split(/\s+/).filter(Boolean); document.getElementById('words').value = said; if (!words.length) return [heading('Search'), el('p', { class: 'empty' }, 'Type a name or a word at the top.')];
    const has = (t) => { const s = plain(t); return words.every((w) => s.includes(w)); }, who = got.people.filter((p) => has([p.name, ...p.also].join(' '))), what = [...things.values()].filter((t) => has([t.name, ...t.also, t.address || ''].join(' '))), found = [], grid = el('ul', { class: 'tiles' }), bar = el('progress', { max: got.about.chunks, value: 0, 'aria-label': 'Searching' }), line = el('p', { role: 'status' }), more = el('div', { class: 'theRest' }); let stopped = false, shown = 0;
    const stop = el('button', { type: 'button', onclick: () => { stopped = true; } }, 'Stop'), box = el('div', { class: 'searching' }, line, bar, stop), here = location.hash;
    leave = () => { stopped = true; };
    const draw = (all) => { const until = all ? shown + 96 : Math.max(shown, 96), part = found.slice(shown, until); grid.append(...part.map((i) => tile(i, numbers, `found with "${said}"`))); shown += part.length; more.replaceChildren(...(found.length > shown ? [el('button', { type: 'button', onclick: () => draw(true) }, `Show more of ${found.length.toLocaleString()}`)] : [])); }, numbers = [];
    (async () => {
      for (let c = 0; c < got.about.chunks && !stopped; c++) {
        const kept = chunks.has(c), kept2 = texts.has(c); await loadChunk(c); const list = chunks.get(c), read = list.some((i) => i.text); if (read) await loadText(c); if (here !== location.hash) return;
        for (const i of list) if (i.sha && has([i.title, i.name, decodeURIComponent(i.file || '').split('/').slice(3, -1).join(' '), i.note, i.describe, i.when, ...i.stories.map((s) => s[1]), ...i.people.map(([p]) => (people.get(p) || {}).name), ...[...i.places, ...i.events, ...i.groups].map((t) => (things.get(t) || {}).name), read ? texts.get(c)[i.n] : ''].join(' '))) { found.push(i); numbers.push(i.n); }
        if (!kept && got.about.chunks > 12) chunks.delete(c); if (!kept2) texts.delete(c);       // an old computer doesn't have the room for all of them
        bar.value = c + 1; line.textContent = `Searching. ${many(found.length, 'item')} so far`; draw(false);
      }
      bar.remove(); stop.remove(); line.textContent = `${stopped ? 'Stopped. ' : ''}${found.length ? `${many(found.length, 'photo, video or paper', 'photos, videos and papers')} with "${said}"` : `No photo, video or paper with "${said}".`}`;
    })().catch((e) => box.replaceChildren(problem(e)));
    return [heading(`Search: ${said}`), who.length || what.length ? el('div', { class: 'chips' }, who.slice(0, 40).map((p) => chip(p, p.years)), what.slice(0, 40).map((t) => thingChip(t.id))) : null, box, grid, more];
  };
  const missing = (what) => [heading('Not found'), el('p', { class: 'empty' }, `${what} isn\u2019t in this copy.`), el('p', {}, el('a', { class: 'go', href: '#tree' }, 'To the family tree'))];

  // ---- going from page to page
  let leave = () => {}, turn = 0; const NAV = [['tree', 'Family Tree', ['tree']], ['people', 'Everybody', ['people', 'person']], ['years', 'Years', ['years', 'year', 'undated']], ['places', 'Places', ['places']], ['events', 'Events', ['events']], ['albums', 'Albums', ['albums']]];
  async function show() {
    const mine = ++turn, [name, ...parts] = location.hash.slice(1).split('/').map((x) => { try { return decodeURIComponent(x); } catch { return x; } }), page = Object.hasOwn(P, name) ? name : (got.about.welcome || []).length ? 'welcome' : 'tree'; if (name === 'main') return;
    const kind = page === 'thing' && things.get(parts[0]) ? { place: 'places', event: 'events', group: 'albums' }[things.get(parts[0]).kind] : page;
    leave(); leave = () => {}; let nodes; try { nodes = await P[page](...parts); } catch (e) { nodes = [heading('Something is missing'), problem(e)]; } if (mine !== turn) return;
    document.querySelectorAll('#places a').forEach((a, i) => { if (NAV[i][2].includes(kind)) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    main.replaceChildren(...nodes.flat(3).filter(Boolean)); main.scrollTop = 0; const h = main.querySelector('h1'); document.title = `${h ? h.textContent : 'KinFolio'} - KinFolio`; if (h && page !== 'tree') h.focus({ preventScroll: true });
  }
  async function begin() {
    document.getElementById('wait').textContent = 'Opening the archive';
    try { await Promise.all([load('about.js', () => got.about), load('people.js', () => got.people), load('family.js', () => got.family), load('things.js', () => got.things)]); prepare(); } catch (e) { main.replaceChildren(heading('This archive can\u2019t be shown'), problem(e)); return; }
    if ((got.about.welcome || []).length) { NAV.unshift(['welcome', 'Welcome', ['welcome']]); document.querySelector('.brand').href = '#welcome'; }
    document.getElementById('places').append(...NAV.map(([n, t]) => el('a', { href: `#${n}` }, t)));
    const a = got.about; document.getElementById('foot').append(...[a.copy && el('span', {}, a.copy), el('span', {}, `As it was on ${new Date(a.written).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}`), a.return_to && el('span', {}, `If found, please return to: ${a.return_to.replace(/\s*\n\s*/g, ', ')}`), el('a', { href: 'START%20HERE.html' }, 'Start page')].filter(Boolean));
    document.getElementById('search').addEventListener('submit', (e) => { e.preventDefault(); location.hash = `#find/${encodeURIComponent(document.getElementById('words').value.trim())}`; });
    addEventListener('hashchange', show); await show();
  }
  begin();
})();
