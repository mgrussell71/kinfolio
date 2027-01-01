// The ruler of years, along the bottom of the pages with `ruler: true`. Each year is a bar; in a narrow window each decade.
//   ruler.at('1978-07')                 where the page is
//   ruler.filter({ people: [id] })      counts only these items, and what is pressed opens the chronicle of only these; null: all
//   ruler.shade([{ first, last, soft, words }])   a stretch behind the bars, days as numbers: an event, or what the clues leave open
//   ruler.choose((at, last) => ..., { from: 1967, quiet })   the page takes a stretch: '1964' and '1967'. null gives it back.
//                                       from: where the keyboard begins. quiet: a press only, nothing is marked as chosen
//   ruler.narrow((first, last) => ...)   a year that is pressed, or years that are dragged over, narrow this page: called once, with numbers. null: the chronicle opens
//   ruler.press('1978', '1979')         chooses that, as a hand would
//   ruler.fresh()                       asks again: something changed
//   ruler.plain()                       all items, nothing marked. The frame does this at each new page, before it is drawn
'use strict';
const ruler = (() => {
  const box = $('ruler'), NS = 'http://www.w3.org/2000/svg', whole = '{}';
  let data = null, has = null, filters = null, here = '', shades = [], picking = null, narrowing = null, hand = null, early = null, from = 0, to = 0, unit = 1, asked = 0, drag = null;
  const svg = (tag, a, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(a || {})) e.setAttribute(k, v); e.append(...kids.filter((k) => k != null)); return e; };
  const X = (year) => 20 + ((year - from) / (to - from)) * Math.max(1, box.clientWidth - 40), four = (y) => String(y).padStart(4, '0');
  const yearAt = (x) => { const y = Math.max(from, Math.min(to - 1, Math.floor(from + ((x - 20) / Math.max(1, box.clientWidth - 40)) * (to - from)))); return y - (y % unit); };
  const span = () => (/^\d{3}X/.test(here) ? [+here.slice(0, 3) * 10, 10] : /^\d{4}/.test(here) ? [+here.slice(0, 4), 1] : null);
  // The bars: [year or first year of a decade, sure, about, guess]
  function bars() {
    if (unit === 1) return data.years;
    const by = new Map();
    for (const [y, ...n] of data.years) { const d = y - (y % 10), b = by.get(d) || [d, 0, 0, 0]; n.forEach((v, i) => { b[i + 1] += v; }); by.set(d, b); }
    return [...by.values()];
  }
  function says(year) {
    const b = bars().find((r) => r[0] === year), name = unit === 10 ? `The ${year}s` : `${year}`, loose = unit === 10 ? (data.decades.find((d) => d[0] === year) || [0, 0])[1] : 0;
    if (!b && !loose) return `${name}: nothing yet`;
    const [, sure, about, guess] = b || [0, 0, 0, 0], all = sure + about + guess + loose, parts = [about + loose ? `${about + loose} about then` : '', guess ? `${guess} by a guess` : ''].filter(Boolean);
    return `${name}: ${many(all, 'item')}${parts.length ? ` (${parts.join(', ')})` : ''}`;
  }
  // A small label above the strip, so that it never covers a bar: at x, or at the right end
  const label = el('div', { id: 'rulerSays', class: 'hidden' });
  function tell(what, x = null) {
    label.replaceChildren(...[what].flat().filter((k) => k != null)); label.classList.toggle('hidden', !what);
    if (x === null) { label.style.left = 'auto'; label.style.right = '12px'; } else { label.style.right = 'auto'; label.style.left = `${Math.max(4, Math.min(x - label.offsetWidth / 2, box.clientWidth - label.offsetWidth - 4))}px`; }
  }
  const chosen = () => (picking && picking.last ? (picking.from === picking.last ? `${picking.from}` : `${picking.from} to ${picking.last}`) : '');
  function rest() { tell(picking && !picking.quiet ? [chosen() ? `Chosen: ${chosen()} ` : 'Press a year, or drag over several ', el('button', { type: 'button', id: 'rulerEarlier', class: 'small', onclick: () => { early = from - 20; draw(); } }, 'Show earlier years')] : null); }
  function draw() {
    const w = box.clientWidth, H = box.clientHeight;
    if (!data || !w || !H) return;
    const now = new Date().getFullYear(), base = H - 24, years = shades.flatMap((s) => [s.first > 0 ? Math.floor(s.first / 10000) : null, s.last && s.last < 99990000 ? Math.floor(s.last / 10000) : null]).filter((y) => y);
    unit = w < 700 ? 10 : 1;
    from = Math.floor(Math.min(data.first ?? now - 60, ...years, picking && picking.last ? picking.from : 9999) / 10) * 10;
    if (picking && !picking.quiet) from = Math.min(from, Math.max(1830, Math.floor((data.born ?? now - 100) / 10) * 10), early ?? 9999);      // older photos than any so far
    to = Math.min(now + 1, (Math.floor(Math.max(data.last ?? now, ...years, (picking && picking.last) || 0) / 10) + 1) * 10);
    if (unit === 10) to = Math.ceil(to / 10) * 10; if (to - from < 20) from = to - 20;
    from = Math.floor(from / 10) * 10;
    const rows = bars(), loose = new Map(data.decades), most = Math.max(1, ...rows.map((b) => b[1] + b[2] + b[3] + (unit === 10 ? loose.get(b[0]) || 0 : 0))), high = (n) => (n ? Math.max(3, Math.sqrt(n / most) * (base - 16)) : 0), wide = Math.max(2, X(from + unit) - X(from) - (unit === 10 ? 6 : 2));
    const parts = [], words = [], at = span();
    for (const s of shades) {
      const a = X(Math.max(from, s.first > 0 ? s.first / 10000 : from)), b = X(Math.min(to, s.last && s.last < 99990000 ? Math.floor(s.last / 10000) + 1 : to));
      parts.push(svg('rect', { class: `shade ${s.soft ? 'soft' : ''}`, x: a, y: 0, width: Math.max(2, b - a), height: base }));
      if (s.words) words.push(svg('text', { class: 'said', x: Math.max(6, Math.min(a + 6, w - 8 * s.words.length - 6)), y: 15 }, s.words));
    }
    if (at) parts.push(svg('rect', { class: 'here', x: X(at[0]) - 1, y: 0, width: X(at[0] + at[1]) - X(at[0]) + 1, height: base }));
    if (picking && picking.last && !picking.quiet) parts.push(svg('rect', { class: 'picked', x: X(picking.from), y: 2, width: Math.max(4, X(picking.last + 1) - X(picking.from)), height: base - 3 }));
    const each = w / ((to - from) / 10) < 44 ? 20 : 10;
    for (let d = from; d < to; d += 10) {
      parts.push(svg('line', { class: 'tick', x1: X(d), x2: X(d), y1: 0, y2: H }));
      if (d % each === 0) parts.push(svg('text', { x: X(d) + 4, y: H - 7, class: at && at[0] >= d && at[0] < d + 10 ? 'now' : '' }, `${d}`));
    }
    if (unit === 1) for (const [d, n] of data.decades) parts.push(svg('line', { class: 'loose', x1: X(d) + 2, x2: X(Math.min(to, d + 10)) - 2, y1: base - high(n), y2: base - high(n) }));
    for (const [year, sure, about, guess] of unit === 1 ? rows : [...new Set([...rows.map((r) => r[0]), ...loose.keys()])].map((d) => rows.find((r) => r[0] === d) || [d, 0, 0, 0])) {
      const more = unit === 10 ? loose.get(year) || 0 : 0, all = sure + about + more + guess, h = high(all); let y = base;
      for (const [cls, n] of [['sure', sure], ['about', about + more], ['guess', guess]]) if (n) { const part = (h * n) / all; y -= part; parts.push(svg('rect', { class: cls, x: X(year) + (unit === 10 ? 3 : 1), y, width: wide, height: Math.max(1, part) })); }
    }
    parts.push(svg('line', { class: 'axis', x1: 0, x2: w, y1: base, y2: base }), ...words);
    hand = Math.max(from, Math.min(to - unit, hand ?? (at ? at[0] : data.last ?? now))); hand -= hand % unit;
    const focused = document.activeElement && document.activeElement.id === 'rulerHand', grip = el('div', { id: 'rulerHand', role: 'slider', tabindex: '0', 'aria-label': narrowing ? 'Years. Enter shows only that one' : !picking || picking.quiet ? 'Years. Enter goes there' : 'Choose years. Shift and an arrow makes it longer',
      'aria-valuemin': from, 'aria-valuemax': to - 1, 'aria-valuenow': hand, 'aria-valuetext': chosen() && !picking.quiet ? chosen() : says(hand), onkeydown: keyed });
    grip.style.left = `${X(hand + unit / 2)}px`;
    box.replaceChildren(svg('svg', { 'aria-hidden': 'true', viewBox: `0 0 ${w} ${H}` }, ...parts), grip, label);
    rest(); box.classList.toggle('choosing', !!picking && !picking.quiet);
    if (focused) $('rulerHand').focus();
  }
  function pick(a, b) {
    const first = Math.min(a, b), last = Math.max(a, b) + unit - 1; hand = b; picking.a = a;
    if (!picking.quiet) { picking.from = first; picking.last = last; }
    draw(); picking.fn(four(first), four(last));
  }
  const open = (year) => (narrowing ? narrowing(year, year + unit - 1) : go('time', [unit === 10 ? `${four(year).slice(0, 3)}X` : four(year)], filters ? { f: JSON.stringify(filters) } : null));
  function keyed(e) {
    const step = { ArrowLeft: -unit, ArrowRight: unit, ArrowDown: -unit, ArrowUp: unit, PageUp: -10, PageDown: 10, Home: from - hand, End: to - unit - hand }[e.key], choosing = picking && !picking.quiet;
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (step !== undefined) {
      e.preventDefault(); e.stopPropagation();
      if (choosing && hand + step < from && e.key !== 'Home') { early = from - 10; draw(); }
      const next = Math.max(from, Math.min(to - unit, hand + step));
      if (choosing) pick(e.shiftKey && picking.a != null ? picking.a : next, next); else { hand = next; draw(); tell(says(hand), X(hand + unit / 2)); }
    } else if (e.key === 'Enter' || (e.key === ' ' && choosing)) { e.preventDefault(); e.stopPropagation(); if (picking) pick(hand, hand); else open(hand); }
  }
  const at = (e) => yearAt(e.clientX - box.getBoundingClientRect().left);
  box.addEventListener('pointerdown', (e) => { if (!data || e.button || e.target.closest('button')) return; drag = { year: at(e) }; drag.end = drag.year; box.setPointerCapture(e.pointerId); if (picking && !picking.quiet) pick(drag.year, drag.year); });
  box.addEventListener('pointermove', (e) => {
    if (!data) return;
    const year = at(e), choosing = picking && !picking.quiet;
    if (drag && year !== drag.end) {
      drag.end = year;
      if (choosing) pick(drag.year, year); else if (!picking) tell(`${Math.min(drag.year, year)} to ${Math.max(drag.year, year) + unit - 1}`, X(year + unit / 2));
    } else if (!drag && !choosing && !e.target.closest('#rulerSays')) tell(says(year), X(year + unit / 2));
  });
  box.addEventListener('pointerup', () => {
    if (!drag) return;
    const { year, end } = drag, a = Math.min(year, end), b = Math.max(year, end) + unit - 1; drag = null;
    if (picking) { if (picking.quiet) pick(end, end); } else if (year === end) { hand = year; open(year); } else if (narrowing) narrowing(a, b); else go('find', [], { f: JSON.stringify({ ...(filters || {}), years: [a, b] }) });
  });
  box.addEventListener('pointercancel', () => { drag = null; });
  box.addEventListener('pointerleave', () => { if (!drag && data) rest(); });
  new ResizeObserver(() => draw()).observe(box);
  const wants = () => `${live.now.version ?? 0} ${filters ? JSON.stringify(filters) : whole}`;
  async function look(again) {      // only while it is seen, and when what it shows is not what the page is about
    if (live.now.state !== 'ready' || box.classList.contains('hidden') || (!again && has === wants())) return;
    const number = ++asked, want = wants(); has = want;
    try { const found = await ask('time/ruler', { filters: filters || {} }); if (number === asked) { data = found; draw(); } } catch (e) { if (has === want) has = null; }
  }
  let said = '';
  live.on(() => { const v = `${live.now.state} ${live.now.version}`; if (v !== said) { said = v; look(); } });
  return {
    at(address_) { here = address_ || ''; hand = null; draw(); },
    filter(f) { filters = f && Object.keys(f).length ? f : null; return look(); },
    shade(list) { shades = list || []; draw(); },
    choose(fn, { from: begin = null, quiet = false } = {}) { picking = fn ? { fn, quiet, from: 0, last: 0, a: null } : null; hand = fn ? begin : null; early = null; draw(); },
    narrow(fn) { narrowing = fn; draw(); },
    press(first, last) { if (picking) { unit = 1; const a = +first.replace('X', '0').slice(0, 4), b = last ? +last.slice(0, 4) : /X/.test(first) ? a + 9 : a; pick(a, b); } },
    fresh: () => look(true),
    plain() { here = ''; shades = []; picking = null; narrowing = null; hand = null; filters = null; early = null; drag = null; tell(null); setTimeout(() => { look(); draw(); }); },
  };
})();
