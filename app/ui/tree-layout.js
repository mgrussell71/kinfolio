// Where everybody goes in the drawn tree. No page in here: it gets the answer of tree/around and gives back places and lines, so it can be tested by itself.
// app/viewer/viewer.js has the same function, because START HERE.html is one page on its own; tests/test_ui_layout.py checks that they stay the same.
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
