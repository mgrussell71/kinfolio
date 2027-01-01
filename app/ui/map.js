// Places on a map. dotMap() is the plain one, also for a person's Places.
'use strict';

// Places by their position, without a map from the internet: dots, as far apart as they are, with a line that says how many kilometres. dots: [{ id, name, lat, lon, count, href, go }]
function dotMap(dots, { height = 340 } = {}) {
  const those = dots.filter((d) => d.lat != null && d.lon != null); if (!those.length) return null;
  const NS = 'http://www.w3.org/2000/svg', make = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v); e.append(...kids); return e; };
  const small = innerWidth < 700, W = small ? 440 : 1000, H = small ? 300 : height, pad = small ? 48 : 70, mid = (those.reduce((s, d) => s + d.lat, 0) / those.length) * (Math.PI / 180), x = (d) => d.lon * 111.32 * Math.cos(mid), y = (d) => -d.lat * 110.57;
  const [l, r, t, b] = [Math.min(...those.map(x)), Math.max(...those.map(x)), Math.min(...those.map(y)), Math.max(...those.map(y))], k = Math.min((W - pad * 2) / Math.max(r - l, .4), (H - pad * 2) / Math.max(b - t, .4));
  const px = (d) => W / 2 + (x(d) - (l + r) / 2) * k, py = (d) => H / 2 + (y(d) - (t + b) / 2) * k, most = Math.max(1, ...those.map((d) => d.count || 0));
  const km = [.1, .2, .5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].filter((n) => n * k <= W / 4).at(-1) || .1, words = [];
  const lines = []; for (let n = 1; n * 100 < W; n++) lines.push(make('path', { d: `M${n * 100} 0V${H}` })); for (let n = 1; n * 100 < H; n++) lines.push(make('path', { d: `M0 ${n * 100}H${W}` }));
  const nodes = [...those].sort((p, q) => (q.count || 0) - (p.count || 0)).map((d) => {
    const cx = px(d), cy = py(d), size = 8 + 16 * Math.sqrt((d.count || 0) / most), w = d.name.length * 8.4 + 10, right = cx + size + w < W, bx = right ? cx + size + 6 : cx - size - 6 - w, box = [bx, cy - 11, bx + w, cy + 11];
    const free = !words.some((o) => o[0] < box[2] && o[2] > box[0] && o[1] < box[3] && o[3] > box[1]); if (free) words.push(box);
    const a = make('a', { href: d.href, 'aria-label': `${d.name}, ${many(d.count || 0, 'item')}`, class: d.open ? 'open' : '' }, make('title', {}, `${d.name}, ${many(d.count || 0, 'item')}`), make('circle', { cx, cy, r: size }), free ? make('text', { x: right ? bx : bx + w, y: cy + 5, 'text-anchor': right ? 'start' : 'end' }, d.name) : '');
    if (d.go) { a.setAttribute('tabindex', '0'); a.setAttribute('role', 'button'); a.addEventListener('click', d.go); a.addEventListener('keydown', (e) => { if (e.key === 'Enter') d.go(); }); }
    return a;
  });
  return el('div', { class: 'dotMap' }, make('svg', { viewBox: `0 0 ${W} ${H}`, role: 'group', 'aria-label': 'Places by their position' }, make('g', { class: 'raster', 'aria-hidden': 'true' }, ...lines), ...nodes,
    make('g', { class: 'scale', 'aria-hidden': 'true' }, make('path', { d: `M24 ${H - 26}v8h${km * k}v-8` }), make('text', { x: 24, y: H - 32 }, km < 1 ? `${km * 1000} m` : `${km} km`))));
}

// The map: places as dots, spots without a name, and behind them the outlines of coasts, countries and states when they are on this drive, else a plain grid of degrees.
//   const m = placeMap({ places, spots, outlines }); host.append(m.node);        what places/map answers
//   chosen: ID of the place it is about, with its radius. onspot(spot): somebody pressed a spot. onaim(lat, lon): the middle of the map is being chosen, with radius: metres. wheel: false only zooms with Ctrl.
//   m.all() shows everything, m.light(id, true) lights a dot, m.only(ids or null) shows the others faintly, m.see(lat, lon, metres) goes there, m.reach(metres) another radius while aiming.
// The drawing is a picture: whoever uses it puts the same places in a list beside it.
const placeMap = (() => {
  const NS = 'http://www.w3.org/2000/svg', make = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v); e.append(...kids); return e; };
  const RAD = Math.PI / 180, ROUND = 40075016.7, MOST = 8e7, levels = new Map();       // the world is 1 wide and 1 high (Mercator, as on every map on the internet); k: points on the screen for all of it
  const X = (lon) => (lon + 180) / 360, Y = (lat) => .5 - Math.log(Math.tan(Math.PI / 4 + Math.max(-85, Math.min(85, lat)) * RAD / 2)) / (2 * Math.PI), LAT = (y) => (Math.atan(Math.exp((.5 - y) * 2 * Math.PI)) - Math.PI / 4) * 2 / RAD, LON = (x) => ((((x % 1) + 1) % 1) * 360) - 180;
  const metre = (lat) => 1 / (ROUND * Math.cos(lat * RAD));      // how wide a metre is there

  // One level of the outlines, read once: each line as numbers of the world, and the box around it
  function level(name, version) {
    const key = `${name} ${version}`;
    if (!levels.has(key)) levels.set(key, fetch(pic.at('outlines', name, version || '0')).then((r) => { if (!r.ok) throw new Error(); return r.json(); }).then((d) => ({ fill: !!d.fill, lines: d.lines.map((l) => {
      const at = new Float64Array(l.length); let a = 9, b = 9, c = -9, e = -9; for (let i = 0; i < l.length; i += 2) { const x = at[i] = X(l[i] / 1000), y = at[i + 1] = Y(l[i + 1] / 1000); if (x < a) a = x; if (x > c) c = x; if (y < b) b = y; if (y > e) e = y; }
      return { at, box: [a, b, c, e] }; }) })).catch(() => { levels.delete(key); return null; }));
    return levels.get(key);
  }

  return function placeMap({ places = [], spots = [], outlines = null, chosen = null, onspot, onaim, radius = 300, wheel = true, label = 'Map' }) {
    const canvas = el('canvas', { 'aria-hidden': 'true' }), svg = make('svg', { role: 'img', 'aria-label': `${label}. All that is on it is also in the list.` }), scale = el('span', { class: 'f-scale' }, el('i', {}), el('span', {})), inks = Object.fromEntries(['sea', 'land', 'coast', 'border', 'state', 'line', 'word'].map((n) => [n, el('i', { class: `f-ink ${n}` })]));
    const tool = (says, sign, fn) => el('button', { type: 'button', class: 'small', 'aria-label': says, title: says, onclick: fn }, sign), node = el('div', { class: `f-map ${onaim ? 'aiming' : ''}`, tabindex: 0, role: 'group', 'aria-label': `${label}. The arrows move it, plus and minus zoom, 0 shows everything.` }, canvas, svg, el('span', { hidden: true }, Object.values(inks)),
      el('div', { class: 'f-zoom' }, tool('Closer', '+', () => closer(2)), tool('Further away', '\u2212', () => zoom(.5)), tool('Show everything', 'All', () => all())), scale, outlines ? el('span', { class: 'f-credit' }, `Outlines: ${outlines.credit}`) : null);
    const at = { x: .5, y: .4, k: 0 }, ready = {}, big = Math.max(1, ...places.map((p) => p.count || 0), ...spots.map((s) => s.count)), dots = []; let W = 0, H = 0, few = null, due = 0, touched = false, aimAt = radius, dragged = false;
    const near = (x) => { let d = x - at.x; d -= Math.round(d); return d; };       // the shorter way round the world
    const put = () => { at.k = Math.max(Math.min(W, H), 200, Math.min(MOST, at.k)); at.x = ((at.x % 1) + 1) % 1; const half = Math.min(.5, H / 2 / at.k); at.y = Math.max(half, Math.min(1 - half, at.y)); soon(); };
    const soon = () => { if (!due) due = requestAnimationFrame(() => { due = 0; draw(); }); };
    function zoom(by, px = W / 2, py = H / 2) { touched = true; const x = at.x + (px - W / 2) / at.k, y = at.y + (py - H / 2) / at.k; at.k = Math.max(Math.min(W, H), 200, Math.min(MOST, at.k * by)); at.x = x - (px - W / 2) / at.k; at.y = y - (py - H / 2) / at.k; put(); }
    // Closer, with the button or the key: to the middle, or when that would leave no dot in sight, to the nearest one
    function closer(by) {
      const k = Math.min(MOST, at.k * by), inside = (d) => Math.abs(near(d.x)) * k < W / 2 - 20 && Math.abs(d.y - at.y) * k < H / 2 - 20, far = (d) => Math.hypot(near(d.x), d.y - at.y);
      if (!onaim && dots.length && !dots.some(inside)) { const d = dots.reduce((a, b) => (far(b) < far(a) ? b : a)); if (far(d) * at.k < Math.hypot(W, H) / 2) { at.x = d.x; at.y = d.y; } }
      zoom(by);
    }
    const move = (dx, dy) => { touched = true; at.x += dx / at.k; at.y += dy / at.k; put(); };
    function see(lat, lon, metres) { at.x = X(lon); at.y = Y(lat); at.k = Math.min(H, W) / 2 / (metres * metre(lat)); put(); }
    function all() {
      const those = [...places, ...spots].filter((p) => p.lat != null); touched = false; if (!W) return;
      if (!those.length) { at.x = .5; at.y = .42; at.k = Math.min(W, H * 1.4); put(); return; }
      const xs = those.map((p) => X(p.lon)).sort((a, b) => a - b), ys = those.map((p) => Y(p.lat)); let gap = 1 - xs.at(-1) + xs[0], from = xs[0];      // the smallest stretch that holds them, also across the date line
      for (let i = 1; i < xs.length; i++) if (xs[i] - xs[i - 1] > gap) { gap = xs[i] - xs[i - 1]; from = xs[i]; }
      const wide = 1 - gap, low = Math.min(...ys), high = Math.max(...ys); at.x = from + wide / 2; at.y = (low + high) / 2;
      at.k = Math.min((W - Math.min(160, W * .3)) / Math.max(wide, .004), (H - Math.min(110, H * .3)) / Math.max(high - low, .003)); put();
    }
    const home = () => { const p = chosen && places.find((q) => q.id === chosen); if (p) { see(p.lat, p.lon, Math.max(p.radius * 3, outlines ? 20000 : 2000)); touched = false; } else all(); };

    // ---- the outlines
    const want = () => (outlines ? [['land', 0], ['borders', 0], ['states', 1800]].filter(([n, k]) => outlines.levels.includes(n) && at.k >= k).map(([n]) => n) : []);
    function strokes(c, l, x0, closed) {      // one line; points that fall together on the screen are skipped
      const p = l.at; let lx = 1e9, ly = 1e9;
      for (let i = 0; i < p.length; i += 2) { const x = W / 2 + (p[i] + x0) * at.k, y = H / 2 + (p[i + 1] - at.y) * at.k; if (!i) c.moveTo(x, y); else if (Math.abs(x - lx) + Math.abs(y - ly) < 1.2 && i < p.length - 2) continue; else c.lineTo(x, y); lx = x; ly = y; }
      if (closed) c.closePath();
    }
    function coast(c, l, x0) {      // the shore, without the cuts at the date line and the South Pole, which are none
      const p = l.at; let pen = false, lx = 0, ly = 0;
      for (let i = 0; i < p.length; i += 2) {
        const x = W / 2 + (p[i] + x0) * at.k, y = H / 2 + (p[i + 1] - at.y) * at.k, cut = i && ((p[i] < 1e-5 && p[i - 2] < 1e-5) || (p[i] > 1 - 1e-5 && p[i - 2] > 1 - 1e-5) || (p[i + 1] > .9958 && p[i - 1] > .9958));
        if (!pen || cut) { c.moveTo(x, y); pen = true; } else if (Math.abs(x - lx) + Math.abs(y - ly) < 1.2 && i < p.length - 2) continue; else c.lineTo(x, y); lx = x; ly = y;
      }
    }
    function drawBack() {
      const dense = devicePixelRatio || 1, c = canvas.getContext('2d'), ink = Object.fromEntries(Object.entries(inks).map(([n, e]) => [n, getComputedStyle(e).color]));
      if (canvas.width !== Math.round(W * dense) || canvas.height !== Math.round(H * dense)) { canvas.width = Math.round(W * dense); canvas.height = Math.round(H * dense); }
      c.setTransform(dense, 0, 0, dense, 0, 0); const land = ready.land, filled = land && land.fill; c.fillStyle = filled ? ink.sea : ink.land; c.fillRect(0, 0, W, H);
      const left = at.x - W / 2 / at.k, right = at.x + W / 2 / at.k, low = at.y - H / 2 / at.k, high = at.y + H / 2 / at.k;
      const seen = function* (l) { for (let n = Math.floor(left) - 1; n <= Math.ceil(right); n++) for (const one of l.lines) if (one.box[0] + n < right && one.box[2] + n > left && one.box[1] < high && one.box[3] > low) yield [one, n - at.x]; };
      if (filled) { c.beginPath(); for (const [one, x0] of seen(land)) strokes(c, one, x0, true); c.fillStyle = ink.land; c.fill('evenodd'); }
      // degrees
      const step = [90, 60, 30, 20, 10, 5, 2, 1, .5, .2, .1, .05, .02, .01, .005, .002, .001, .0005].find((s) => s / 360 * at.k < 190) || .0005, digits = Math.max(0, Math.ceil(-Math.log10(step) - 1e-9)); c.lineWidth = 1; c.strokeStyle = ink.line; c.fillStyle = ink.word; c.font = getComputedStyle(node).font; c.beginPath(); const words = [];
      for (let v = Math.ceil((left * 360 - 180) / step) * step; X(v) < right; v += step) { const x = Math.round(W / 2 + (X(v) - at.x) * at.k) + .5, d = LON(X(v)); c.moveTo(x, 0); c.lineTo(x, H); words.push([`${Math.abs(d).toFixed(digits)}\u00B0${Math.abs(d) < 1e-9 || Math.abs(d) > 180 - 1e-9 ? '' : d < 0 ? ' W' : ' E'}`, x + 4, 14]); }
      for (let v = Math.ceil(LAT(Math.min(1, high)) / step) * step; v < 85 && Y(v) > low; v += step) { const y = Math.round(H / 2 + (Y(v) - at.y) * at.k) + .5; c.moveTo(0, y); c.lineTo(W, y); words.push([`${Math.abs(v).toFixed(digits)}\u00B0${Math.abs(v) < 1e-9 ? '' : v < 0 ? ' S' : ' N'}`, 4, y - 4]); }
      c.stroke();
      for (const [name, colour, width] of [['states', 'state', 1], ['borders', 'border', 1.3], ['land', 'coast', 1.2]]) if (ready[name] && want().includes(name)) { c.beginPath(); for (const [one, x0] of seen(ready[name])) if (name === 'land') coast(c, one, x0); else strokes(c, one, x0); c.strokeStyle = ink[colour]; c.lineWidth = width; c.setLineDash(name === 'states' ? [4, 4] : []); c.stroke(); c.setLineDash([]); }
      if (!ready.land) for (const [t, x, y] of words) if (y > 12 && y < H - 40 || y === 14) c.fillText(t, x, y);
    }

    // ---- the dots
    const extra = make('g', {}), front = make('g', {}); svg.append(extra, front);
    for (const p of [...spots.map((s) => ({ ...s, spot: s })), ...places.filter((q) => q.lat != null)].sort((a, b) => (b.count || 0) - (a.count || 0))) {
      const size = 6 + 14 * Math.sqrt((p.count || 0) / big), says = p.spot ? `A spot without a name, ${many(p.count, 'item')}` : `${p.name}, ${many(p.count || 0, 'item')}`, words = make('text', { y: 5 });
      const a = make('a', { class: `f-dot ${p.spot ? 'open' : ''} ${p.id && p.id === chosen ? 'now' : ''}`, tabindex: -1, href: p.spot || onaim ? null : address('place', [p.id]) }, make('title', {}, says), make('circle', { class: 'hit', r: Math.max(13, size + 3) }), make('circle', { r: size }), p.spot ? make('text', { class: 'q', y: 5, 'text-anchor': 'middle' }, '?') : '', words);
      if (p.spot && onspot) a.addEventListener('click', () => { if (!dragged) onspot(p.spot); });
      front.append(a); dots.push({ p, a, size, words, x: X(p.lon), y: Y(p.lat) });
    }
    function drawDots() {
      const taken = [], inside = [];
      for (const d of dots) { const x = W / 2 + near(d.x) * at.k, y = H / 2 + (d.y - at.y) * at.k, here = x > -30 && x < W + 30 && y > -30 && y < H + 30; d.a.classList.toggle('hidden', !here); if (here) { d.a.setAttribute('transform', `translate(${x.toFixed(1)} ${y.toFixed(1)})`); inside.push([d, x, y]); taken.push([x - d.size, y - d.size, x + d.size, y + d.size, d]); } }
      let left = 60; const first_ = inside.sort((a, b) => (b[0].p.id === chosen) - (a[0].p.id === chosen));
      for (const [d, x, y] of first_) {
        if (d.p.spot) continue; const wide = d.p.name.length * 8.2 + 6; let side = 0;
        if (left > 0 && !(few && !few.has(d.p.id))) side = [1, -1].find((s) => { const b = s > 0 ? [x + d.size + 4, y - 11, x + d.size + 4 + wide, y + 11] : [x - d.size - 4 - wide, y - 11, x - d.size - 4, y + 11]; if (b[0] < 0 || b[2] > W || taken.some((t) => t[4] !== d && t[0] < b[2] && t[2] > b[0] && t[1] < b[3] && t[3] > b[1])) return false; taken.push(b); return true; }) || 0;
        const say = side ? d.p.name : ''; if (d.words.textContent !== say) d.words.textContent = say; if (side) { left--; d.words.setAttribute('x', side * (d.size + 6)); d.words.setAttribute('text-anchor', side > 0 ? 'start' : 'end'); }
      }
      extra.replaceChildren(); const ring = (lat, x, y, metres) => extra.append(make('circle', { class: 'f-reach', cx: x, cy: y, r: Math.max(2, metres * metre(lat) * at.k) }));
      const now = dots.find((d) => d.p.id && d.p.id === chosen); if (now && !onaim) ring(now.p.lat, W / 2 + near(now.x) * at.k, H / 2 + (now.y - at.y) * at.k, now.p.radius);
      if (onaim) { ring(LAT(at.y), W / 2, H / 2, aimAt); extra.append(make('path', { class: 'f-cross', d: `M${W / 2 - 14} ${H / 2}h28M${W / 2} ${H / 2 - 14}v28` })); onaim(LAT(at.y), LON(at.x)); }
    }
    function draw() {
      if (!node.isConnected) { off(); return; } if (!W || !H) return;
      drawBack(); drawDots();
      const one = metre(LAT(at.y)) * at.k, length = [.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1e3, 2e3, 5e3, 1e4, 2e4, 5e4, 1e5, 2e5, 5e5, 1e6, 2e6, 5e6].filter((m) => m * one < Math.min(170, W / 3)).at(-1) || .5; scale.firstChild.style.width = `${length * one}px`; scale.lastChild.textContent = length < 1000 ? `${length} m` : `${(length / 1000).toLocaleString()} km`;
      for (const name of want()) if (!(name in ready)) { ready[name] = null; level(name, outlines.version).then((l) => { ready[name] = l; soon(); }); }
    }

    // ---- moving it
    const fingers = new Map(); let far = 0;
    node.addEventListener('pointerdown', (e) => { if (e.button || e.target.closest('button')) return; fingers.set(e.pointerId, [e.clientX, e.clientY]); if (fingers.size === 1) { dragged = false; far = 0; } });
    const moved = (e) => {
      const was = fingers.get(e.pointerId); if (!was) return; const spread = () => { const [a, b] = [...fingers.values()]; return b ? Math.hypot(a[0] - b[0], a[1] - b[1]) : 0; }, before = spread();
      far += Math.hypot(e.clientX - was[0], e.clientY - was[1]); fingers.set(e.pointerId, [e.clientX, e.clientY]); if (far < 5) return;
      dragged = true; node.classList.add('grabbed'); move(-(e.clientX - was[0]) / fingers.size, -(e.clientY - was[1]) / fingers.size); if (before) { const r = node.getBoundingClientRect(), [a, b] = [...fingers.values()]; zoom(spread() / before, (a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top); }
    }, let_ = (e) => { fingers.delete(e.pointerId); if (!fingers.size) node.classList.remove('grabbed'); };
    addEventListener('pointermove', moved); addEventListener('pointerup', let_); addEventListener('pointercancel', let_);
    node.addEventListener('dragstart', (e) => e.preventDefault()); node.addEventListener('click', (e) => { if (dragged) { e.preventDefault(); e.stopPropagation(); } }, true);
    node.addEventListener('dblclick', (e) => { if (e.target.closest('button')) return; const r = node.getBoundingClientRect(); zoom(2.5, e.clientX - r.left, e.clientY - r.top); });
    node.addEventListener('wheel', (e) => { if (!wheel && !e.ctrlKey && !node.contains(document.activeElement)) return; e.preventDefault(); const r = node.getBoundingClientRect(); zoom(Math.exp(-Math.max(-120, Math.min(120, e.deltaMode ? e.deltaY * 30 : e.deltaY)) / 240), e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    node.addEventListener('keydown', (e) => {
      if (e.ctrlKey || e.altKey || e.metaKey) return; const far_ = e.shiftKey ? 20 : W / 6;
      const what = { ArrowLeft: () => move(-far_, 0), ArrowRight: () => move(far_, 0), ArrowUp: () => move(0, -far_), ArrowDown: () => move(0, far_), '+': () => closer(1.6), '=': () => closer(1.6), '-': () => zoom(1 / 1.6), _: () => zoom(1 / 1.6), 0: home, Home: home }[e.key];
      if (what) { e.preventDefault(); e.stopPropagation(); what(); }
    });
    const size = new ResizeObserver(() => { const w = node.clientWidth, h = node.clientHeight; if (!w || !h || (w === W && h === H)) return; const first_ = !W; W = w; H = h; svg.setAttribute('viewBox', `0 0 ${W} ${H}`); if (first_ && at.k) put(); else if (first_ || !touched) home(); else put(); }), theme = new MutationObserver(soon), dark = matchMedia('(prefers-color-scheme: dark)');
    size.observe(node); theme.observe(document.documentElement, { attributes: true }); dark.addEventListener('change', soon);
    const off = () => { size.disconnect(); theme.disconnect(); dark.removeEventListener('change', soon); removeEventListener('pointermove', moved); removeEventListener('pointerup', let_); removeEventListener('pointercancel', let_); };
    return { node, all, see(lat, lon, metres) { touched = true; if (W) see(lat, lon, metres); else { W = 600; H = 400; see(lat, lon, metres); W = H = 0; } }, off, get where() { return { lat: LAT(at.y), lon: LON(at.x), k: at.k }; }, reach(m) { aimAt = m; soon(); },
      light(id, on) { const d = dots.find((x) => x.p.id === id); if (d) { d.a.classList.toggle('lit', on); if (on) front.append(d.a); } }, only(ids) { few = ids && new Set(ids); for (const d of dots) d.a.classList.toggle('faint', !!few && !few.has(d.p.id)); soon(); } };
  };
})();
