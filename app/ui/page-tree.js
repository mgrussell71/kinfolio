// The home page: the family, drawn around one person. #tree, or #tree/<person>
'use strict';
(() => {
  const NS = 'http://www.w3.org/2000/svg', svg = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v); e.append(...kids); return e; };
  const GENERATION = { '-3': 'Great-grandparents', '-2': 'Grandparents', '-1': 'Parents', 0: 'The same generation', 1: 'Children', 2: 'Grandchildren', 3: 'Great-grandchildren' };
  const generation = (n) => GENERATION[n] || (n < 0 ? `${-n - 2}x great-grandparents` : `${n - 2}x great-grandchildren`);
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  // The drawing stays when the tree moves to somebody else (and when the page is left), so that the cards can glide to their new places.
  const world = el('div', { class: 'world' }), ink = svg('svg', { class: 'ink', 'aria-hidden': 'true' }), light = svg('g', { class: 'light' }), lines = svg('g', {}), cards = new Map();
  const view = el('div', { class: 'treeView', role: 'group' }, world);
  const now = { t: null, plan: null, x: 0, y: 0, k: 1, zoomed: false, least: .2, aim: null, frame: null, hold: null, turn: 0, relations: new Map(), version: -1 };
  // What somebody was looking at, for every step that Back can return to: { x, y, k, zoomed, w, h } (x and y: where the one in the middle stands), own (moved by hand: not put in the middle again),
  // open (relatives asked for one by one), closed (the panel), picked (who the panel is about, in the whole family), anchor (the card that stays where it is, next time), show (cards to bring into view, next time)
  const spots = new Map(), spotOf = () => { const k = visits.key() || location.hash; if (!spots.has(k)) spots.set(k, { open: [], own: false, closed: false, picked: null }); return spots.get(k); };
  const READABLE = .62;        // someone new is never drawn smaller than this
  let spot = { open: [] };
  ink.append(lines, light); world.append(ink);

  const say = (p) => [p.name || 'No name', yours(p), p.years, p.count ? many(p.count, 'item') : ''].filter(Boolean).join(', ');
  const place = () => { world.style.transform = `translate(${now.x}px, ${now.y}px) scale(${now.k})`; view.classList.toggle('far', now.k < .87); view.classList.toggle('tiny', now.k < .3); ink.style.strokeWidth = Math.max(2, 1.3 / now.k); light.style.setProperty('--lit', Math.max(4, 3 / now.k)); };
  const glide = (on) => { view.classList.toggle('gliding', on && !calm()); };

  function zoom(by, cx = view.clientWidth / 2, cy = view.clientHeight / 2, smooth = true) {
    const k = Math.min(1.6, Math.max(now.least, now.k * by));
    glide(smooth); now.x = cx - ((cx - now.x) * k) / now.k; now.y = cy - ((cy - now.y) * k) / now.k; now.k = k; now.zoomed = spot.own = true; hold(); place();
  }
  // At least one card stays in the window, however far the drawing is dragged
  function hold() {
    if (!now.plan) return;
    const { at, H } = now.plan, w = view.clientWidth, h = view.clientHeight, mx = Math.min(90, w / 4), my = Math.min(90, h / 4); let best = null;
    for (const p of at.values()) {
      const x = now.x + p.x * now.k, y = now.y + (p.y + H / 2) * now.k, dx = Math.max(mx - x, 0) + Math.min(w - mx - x, 0), dy = Math.max(my - y, 0) + Math.min(h - my - y, 0), far = Math.hypot(dx, dy);
      if (!far) return;
      if (!best || far < best.far) best = { dx, dy, far };
    }
    if (best) { now.x += best.dx; now.y += best.dy; }
  }
  // How small the drawing may become: all of a large family has to fit
  const PAD = 18, whole = () => { const { box } = now.plan; return Math.min((view.clientWidth - PAD * 2) / (box.r - box.l), (view.clientHeight - PAD * 2) / (box.b - box.t)); };
  const least = () => { now.least = now.t.whole ? Math.min(.2, whole()) : .2; };
  // Everybody in the window when that is readable; else the one in the middle, in the middle. all: also when it becomes small.
  function fit(all) {
    const { box, at, H } = now.plan, w = view.clientWidth, h = view.clientHeight, pad = PAD, focus = at.get(now.t.focus) || { x: 0, y: 0 };
    least(); if (all) spot.own = true; all = all || (now.t.whole && !now.zoomed);
    if (!now.zoomed || all) now.k = Math.min(1, Math.max(all ? now.least : w < 600 ? .62 : .74, whole()));
    const wide = (box.r - box.l) * now.k <= w - 20, tall = (box.b - box.t) * now.k <= h - 20;
    now.x = wide ? w / 2 - ((box.l + box.r) / 2) * now.k : w / 2 - focus.x * now.k;
    now.y = tall ? h / 2 - ((box.t + box.b) / 2) * now.k : Math.min(pad - box.t * now.k, Math.max(h - pad - box.b * now.k, h * .5 - (focus.y + H / 2) * now.k));
    place();
  }
  function closer(id) {     // in the whole family: this person, large enough to read
    const p = now.plan.at.get(id); glide(true); now.k = Math.max(now.k, .9); now.zoomed = spot.own = true;
    now.x = view.clientWidth / 2 - p.x * now.k; now.y = view.clientHeight / 2 - (p.y + now.plan.H / 2) * now.k; place(); aim(id);
  }
  function into(...ids) {      // these cards come into view: all of them, or else the first one
    const { at, W, H } = now.plan, them = ids.map((id) => at.get(id)).filter(Boolean); if (!them.length) return;
    const xs = them.map((p) => p.x), ys = them.map((p) => p.y), l = now.x + (Math.min(...xs) - W / 2) * now.k, t = now.y + Math.min(...ys) * now.k, r = now.x + (Math.max(...xs) + W / 2) * now.k, b = now.y + (Math.max(...ys) + H) * now.k;
    if (them.length > 1 && (r - l > view.clientWidth - 24 || b - t > view.clientHeight - 24)) { into(ids[0]); return; }
    glide(true);
    if (l < 12) now.x += 12 - l; else if (r > view.clientWidth - 12) now.x -= r - view.clientWidth + 12;
    if (t < 12) now.y += 12 - t; else if (b > view.clientHeight - 12) now.y -= b - view.clientHeight + 12;
    place();
  }
  function aim(id, move = true) {
    for (const [other, c] of cards) c.link.tabIndex = other === id ? 0 : -1;
    now.aim = id;
    if (move && cards.has(id)) { cards.get(id).link.focus({ preventScroll: true }); into(id); }
  }

  // Everybody on the way from you to this person is lit
  let lit = 0;
  async function shine(id) {
    const mine = ++lit; let path = [];
    if (id && live.now.me && id !== live.now.me.id && !id.startsWith('+')) {
      if (!now.relations.has(id)) now.relations.set(id, await ask('tree/relation', { person: id }).then((r) => r.path || [], () => []));
      path = now.relations.get(id);
    }
    if (mine !== lit || !now.plan) return;
    const on = new Set(path.map((p) => p.id));
    view.classList.toggle('lit', on.size > 1);
    for (const [other, c] of cards) c.node.classList.toggle('on', on.has(other));
    light.replaceChildren(...path.slice(1).map((p, i) => now.plan.route(path[i].id, p.id)).filter(Boolean).map((d) => svg('path', { d })));
  }

  // Going to somebody is a step that Back undoes. You are at #tree, everybody else at #tree/<person>.
  const visit = (id) => { now.wanted = id; if (id === now.t.focus && !now.t.whole) { spot.closed = false; readRoute(true); } else go('tree', live.now.me && id === live.now.me.id ? [] : [id]); };
  const panel = () => document.querySelector('.sheet:not(.hidden)');
  // A press on a card: who that is. Once more: their life. In the whole family the drawing stays as it is.
  const press = (id) => { if (panel() && id === (now.t.whole ? spot.picked : now.t.focus)) go('person', [id]); else if (now.t.whole) now.pick(id); else visit(id); };
  // Drawn again after a change: who is new comes into view, together with this person
  const again = (id) => { const here = new Set(now.plan.at.keys()); spot.show = (t) => [id, ...t.people.map((q) => q.id).filter((q) => !here.has(q) && !q.startsWith('+'))]; readRoute(true); };
  // The small buttons: the relatives of this one person who aren't drawn yet. The card stays where it is.
  function open(p, what) {
    const at = now.plan.at.get(p.id);
    spot.open.push([p.id, what]); spot.own = true; spot.anchor = { id: p.id, x: now.x + at.x * now.k, y: now.y + at.y * now.k };
    again(p.id);
  }
  function more(p) {
    const b = [], add = (n, text, cls, fn) => { if (n) b.push(el('button', { type: 'button', class: `more ${cls}`, tabindex: -1, title: text, 'aria-label': `${text} of ${p.name}`, onclick: (e) => { e.stopPropagation(); fn(); } }, cls === 'up' ? '\u2191 ' : cls === 'down' ? '\u2193 ' : '+', n)); };
    const m = { parents: 0, children: 0, siblings: 0, partners: 0, ...p.more };
    add(m.parents, many(m.parents, 'more parent'), 'up', () => open(p, 'up'));
    add(m.children, m.children === 1 ? '1 more child' : `${m.children} more children`, 'down', () => open(p, 'down'));
    const beside = (m.siblings || 0) + (m.partners || 0);
    add(beside, [m.siblings && many(m.siblings, 'brother or sister', 'brothers and sisters'), m.partners && many(m.partners, 'partner')].filter(Boolean).join(' and '), 'beside', () => open(p, 'beside'));
    return b;
  }
  const filled = (p) => (p.ghost ? [el('span', { class: 'face plus', 'aria-hidden': 'true' }, '+'), el('span', { class: 'name' }, p.name)]
    : [face(p), el('span', { class: 'name' }, p.name || 'No name'), p.word ? el('span', { class: 'word' }, yours(p)) : null, el('span', { class: 'when' }, p.years)].filter(Boolean));
  function card(p) {
    let c = cards.get(p.id); const fresh = !c;
    if (fresh) {
      const link = el('a', { class: 'kinCard' }), node = el('div', { class: 'kinSpot' }, link);
      link.addEventListener('click', (e) => { if (e.ctrlKey || e.shiftKey) return; e.preventDefault(); if (dragged) return; const q = c.p; if (q.ghost) q.ghost(); else press(q.id); });
      link.addEventListener('keydown', (e) => key(e, c.p));
      link.addEventListener('focus', () => { aim(c.p.id, false); shine(c.p.id); if (link.matches(':focus-visible') && now.plan.at.has(c.p.id)) into(c.p.id); }); link.addEventListener('blur', () => shine(null));
      node.addEventListener('pointerenter', () => { clearTimeout(now.wait); now.wait = setTimeout(() => shine(c.p.id), 120); }); node.addEventListener('pointerleave', () => { clearTimeout(now.wait); shine(null); });
      link.draggable = false; c = { node, link }; cards.set(p.id, c); world.append(node);
    }
    c.p = p; c.link.href = address(p.ghost ? 'tree' : 'person', p.ghost ? [] : [p.id]); c.link.setAttribute('aria-label', say(p)); c.link.setAttribute('aria-describedby', 'treeKeys');
    c.link.replaceChildren(...filled(p)); c.node.className = `kinSpot ${p.id === now.t.focus ? 'focus' : ''} ${p.ghost ? 'ghost' : ''} ${p.me ? 'me' : ''} ${now.t.whole && p.id === spot.picked ? 'picked' : ''}`; c.node.replaceChildren(c.link, ...(now.t.whole ? [] : more(p)));
    c.link.querySelectorAll('img').forEach((i) => { i.draggable = false; });
    return [c, fresh];
  }

  function draw(t, old) {
    const { at, lines: those, H, W } = now.plan, from = old && old.at.get(t.focus);
    // The new places are counted from the one in the middle; start where that card is on the screen now
    if (from) { glide(false); now.x += (from.x - at.get(t.focus).x) * now.k; now.y += (from.y - at.get(t.focus).y) * now.k; place(); }
    const gone = new Set(cards.keys());
    for (const p of t.people) {
      gone.delete(p.id);
      const [c, fresh] = card(p), to = at.get(p.id), was = old && old.at.get(p.id);
      const put = (x, y) => { c.node.style.transform = `translate(${x - W / 2}px, ${y}px)`; };
      c.node.classList.toggle('fresh', fresh);
      if (was && from) { c.node.classList.add('still'); put(was.x - from.x + at.get(t.focus).x, was.y - from.y + at.get(t.focus).y); c.node.getBoundingClientRect(); c.node.classList.remove('still'); }
      put(to.x, to.y);
    }
    for (const id of gone) { cards.get(id).node.remove(); cards.delete(id); }
    ink.classList.remove('drawn'); ink.getBoundingClientRect();
    lines.replaceChildren(...those.flatMap((l) => [svg('path', { d: l.d, class: l.kind === 'partner' ? `pair ${l.ended ? 'ended' : ''}` : l.how === 'birth' ? '' : 'other' }),
      l.kind === 'partner' && l.ended ? svg('path', { class: 'cut', d: `M${l.x - 7} ${l.y + 7}l6 -14m3 14l6 -14` }) : null, ...(l.words || []).map((w) => svg('text', { x: w.x, y: w.y }, w.text))].filter(Boolean)));
    light.replaceChildren(); ink.classList.add('drawn');
    glide(!!from);
    const w = view.clientWidth, h = view.clientHeight, a = spot.anchor && at.get(spot.anchor.id);
    if (spot.k) { now.k = spot.k; now.zoomed = spot.zoomed; } else if (!t.whole && now.zoomed) now.k = Math.max(now.k, READABLE);
    if (spot.k && (spot.own || (spot.w === w && spot.h === h))) {        // somebody was here before: as they left it
      now.x = a ? spot.anchor.x - a.x * now.k : spot.x; now.y = a ? spot.anchor.y - a.y * now.k : spot.y; least();
      hold(); place(); if (spot.show) into(...spot.show(t));
    } else fit();
    spot.anchor = spot.show = null;
    aim(cards.has(now.wanted) ? now.wanted : t.focus, !!now.wanted); now.wanted = null;
    return H;
  }

  // Arrow up: a parent. Down: a child. Left and right: whoever stands beside. Enter: their life. Space: move the tree. Home: you.
  function key(e, p) {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const { at } = now.plan, me = at.get(p.id), near = (ids) => ids.filter((id) => at.has(id)).sort((a, b) => Math.abs(at.get(a).x - me.x) - Math.abs(at.get(b).x - me.x))[0];
    const row = (dir) => [...at.keys()].filter((id) => at.get(id).y === me.y && (at.get(id).x - me.x) * dir > 0);
    const to = { ArrowUp: () => near(now.t.parents.filter((l) => l.child === p.id).map((l) => l.parent)), ArrowDown: () => near(now.t.parents.filter((l) => l.parent === p.id).map((l) => l.child)), ArrowLeft: () => near(row(-1)), ArrowRight: () => near(row(1)) }[e.key];
    if (to) { e.preventDefault(); const id = to(); if (id) aim(id); }
    else if (e.key === 'Enter' && !p.ghost) { e.preventDefault(); go('person', [p.id]); }
    else if (e.key === ' ') { e.preventDefault(); if (p.ghost) p.ghost(); else if (now.t.whole) now.pick(p.id); else visit(p.id); }
    else if (e.key === 'Home') { e.preventDefault(); const me = live.now.me && live.now.me.id; if (me && now.t.whole && at.has(me)) closer(me); else if (me) visit(me); }
    else if (e.key === '+' || e.key === '=') zoom(1.2); else if (e.key === '-') zoom(1 / 1.2); else if (e.key === '0') { glide(true); fit(true); }
  }

  // Dragging and zooming, with a mouse or with fingers
  let dragged = false; const fingers = new Map();
  // The second half of a double-click would land on whoever has come under the mouse by then
  let last = null;
  view.addEventListener('click', (e) => {
    if (!e.detail || dragged) return;
    const twice = last && e.timeStamp - last.at < 500 && Math.hypot(e.clientX - last.x, e.clientY - last.y) < 8; last = { at: e.timeStamp, x: e.clientX, y: e.clientY };
    if (twice) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  const letGo = (e) => { if (!fingers.delete(e.pointerId)) return; view.classList.remove('grabbed'); if (dragged) setTimeout(() => { dragged = false; }, 0); };
  view.addEventListener('pointerdown', (e) => { if (e.button || e.target.closest('.more')) return; fingers.set(e.pointerId, { x: e.clientX, y: e.clientY }); dragged = false; now.start = { x: e.clientX, y: e.clientY }; });
  view.addEventListener('pointermove', (e) => {
    const f = fingers.get(e.pointerId); if (!f) return;
    if (!e.buttons) { letGo(e); return; }       // it was let go outside the window
    if (!dragged && Math.hypot(e.clientX - now.start.x, e.clientY - now.start.y) < 6) return;
    if (!dragged) { dragged = true; glide(false); view.setPointerCapture(e.pointerId); view.classList.add('grabbed'); }
    const others = [...fingers].filter(([id]) => id !== e.pointerId).map(([, o]) => o);
    if (others.length) { const o = others[0], r = view.getBoundingClientRect(), was = Math.hypot(f.x - o.x, f.y - o.y); if (was) zoom(Math.hypot(e.clientX - o.x, e.clientY - o.y) / was, (e.clientX + o.x) / 2 - r.left, (e.clientY + o.y) / 2 - r.top, false); } else { now.x += e.clientX - f.x; now.y += e.clientY - f.y; spot.own = true; hold(); place(); }
    f.x = e.clientX; f.y = e.clientY;
  });
  for (const end of ['pointerup', 'pointercancel']) window.addEventListener(end, letGo);        // also when that is beside the drawing
  view.addEventListener('wheel', (e) => { e.preventDefault(); const r = view.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0014)), e.clientX - r.left, e.clientY - r.top, false); }, { passive: false });

  const mark = () => { for (const [id, c] of cards) c.node.classList.toggle('picked', !!now.t.whole && id === spot.picked); };

  // ---- beside the tree: who this is
  async function sheet(host, id, mine) {
    const turn = ++now.turn, whole = now.t.whole, late = () => mine.gone || turn !== now.turn;
    const close = () => { now.turn++; spot.own = true; if (whole) { spot.picked = null; mark(); } else spot.closed = true; host.replaceChildren(); host.classList.add('hidden'); if (cards.has(id)) aim(id); };
    const life = await ask('person/life', { person: id }), p = life.person;
    if (late()) return;
    const pictures = p.count ? await ask('find/items', { filters: { people: [id], pairs: false }, sort: 'newest', limit: 6, count: false }).catch(() => ({ items: [] })) : { items: [] };
    if (late()) return;
    const line = lifeLine(life, { small: true }), after = async (as) => { if (await relativeDialog(p, as)) again(id); };
    host.classList.remove('hidden');
    host.replaceChildren(...[el('button', { type: 'button', class: 'quiet small sheetClose', onclick: close }, 'Close'), face(p, 'big'), el('h2', {}, p.name || 'No name'), el('p', { class: 'sentence' }, life.sentence && !p.me ? life.sentence : p.me ? 'This is you' : ''), el('p', { class: 'muted' }, p.years),
      el('div', { class: 'row centre' }, link(p.me ? 'See your life' : `See ${her(p)} life`, 'person', [id], null, 'go'), whole ? link(p.me ? 'The tree around you' : `The tree around ${them(p)}`, 'tree', p.me ? [] : [id], null, 'small') : null), line,
      pictures.items.length ? shelf(pictures.items, { title: p.name, caption: (i) => [el('span', { class: 'muted' }, whenText(i))] }) : el('p', { class: 'muted small' }, `No photos of ${first(p)} yet. Name ${her(p)} face in a photo, and ${her(p)} life fills up.`),
      el('h3', {}, 'Add a relative'), el('div', { class: 'row centre' }, Object.entries(RELATIVE).map(([as, word]) => button(word, () => after(as), 'small')))].filter(Boolean));
  }

  // ---- the same people as a list, and everybody by name
  function asList(host, t) {
    const line = (p) => el('li', {}, el('a', { class: 'who', href: address('person', [p.id]) }, face(p, 'small'), el('span', { class: 'grow' }, el('b', { class: 'name' }, p.name || 'No name'), el('span', { class: 'muted' }, [yours(p), p.years].filter(Boolean).join(', '))), p.count ? el('span', { class: 'muted small count' }, many(p.count, 'item')) : null), link('Around them', 'tree', [p.id], null, 'small'));
    const around = [...new Set(t.people.map((p) => p.level))].sort((a, b) => a - b), middle = t.people.find((p) => p.id === t.focus);
    const all = el('ul', { class: 'wholist' }), end = el('div', {}), words = text('Find a name', '', { placeholder: 'Find a name', type: 'search' }); let sort = 'name', offset = 0, turn = 0, wait = 0;
    async function fill(again) {
      const mine = again ? ++turn : turn; if (again) offset = 0;
      const got = await ask('tree/list', { words: words.value.trim(), sort, limit: 60, offset });
      if (mine !== turn) return;
      if (again) all.replaceChildren(); all.append(...got.people.map(line)); offset += got.people.length;
      end.replaceChildren(offset < got.total ? button(`Show more of ${got.total.toLocaleString()}`, () => fill(), 'quiet') : got.total ? '' : el('p', { class: 'empty' }, 'Nobody by that name.'));
    }
    words.addEventListener('input', () => { clearTimeout(wait); wait = setTimeout(() => fill(true).catch((e) => banner(e.message)), 180); });
    fill(true).catch((e) => banner(e.message));
    host.append(el('div', { class: 'cols lists' }, el('section', { class: 'plain' }, el('h2', {}, `Around ${middle.me ? 'you' : middle.name}`), around.map((n) => [el('h3', {}, n === 0 ? (middle.me ? 'You, and beside you' : `${first(middle)}, and beside ${them(middle)}`) : generation(n)), el('ul', { class: 'wholist' }, t.people.filter((p) => p.level === n).map(line))])),
      el('section', { class: 'plain' }, el('h2', {}, `Everybody, ${t.total.toLocaleString()} in all`), el('div', { class: 'row' }, words, seg('Order', [['name', 'By name'], ['count', 'Most photos']], sort, (v) => { sort = v; fill(true); })), all, end)));
  }

  // ---- nobody yet
  async function begin(host) {
    const c = live.now.counts || {}, faces = c.items ? await ask('faces/state').catch(() => null) : null;
    const way = (glyph, title, words, act) => el('div', { class: 'way' }, el('span', { class: 'face', 'aria-hidden': 'true' }, glyph), el('h2', {}, title), el('p', {}, words), act);
    host.append(el('div', { class: 'welcome' }, el('h1', {}, 'Your family starts here'), el('p', { class: 'lead' }, c.items ? `There are ${many(c.items, 'photo or paper', 'photos and papers')} on this drive already${faces && faces.unnamed ? `, with ${many(faces.unnamed, 'face')} waiting for a name` : ''}.` : 'Three ways to begin. The order doesn\u2019t matter: each one makes the others easier.'),
      el('div', { class: 'ways' }, way('1', 'Start with me', 'Say who you are, then add your parents right on the tree.', button('Start with me', () => whoDialog(true), 'change')),
        way('2', 'Bring in a family tree', 'A file from RootsMagic (.rmtree), with its pictures, or a GEDCOM file (.ged) from another program or website.', link('Bring in a family tree', 'add', [], null, 'go')),
        way('3', c.items ? 'Name the faces' : 'Add photos', c.items ? 'Give a face a name, and that person is in the family from then on.' : 'Pick a folder. KinFolio copies the photos, videos and papers, and finds the faces.', c.items ? link('Name the faces', 'faces', [], null, 'go') : link('Add photos', 'add', [], null, 'go')))));
  }

  page('tree', {
    title: 'Family Tree',
    async draw(host, mine) {
      await live.ready();
      if (now.t && !mine.parts[0] && now.wanted === undefined) now.wanted = null;
      const drawn = prefs.get('treeAs', 'drawing') === 'drawing', wide = !!prefs.get('treeWide'), whole = drawn && !!mine.query.whole;
      if (drawn && now.t && now.t.focus && now.frame) { now.frame.querySelectorAll('.treeBar, .sheet').forEach((e) => { e.inert = true; }); host.append(now.frame); }      // the old drawing, until the new one is there
      const id = mine.parts[0] || null, here = spotOf(), leave = () => { if (now.frame) now.frame.remove(); };
      let t;
      try { t = await ask('tree/around', { person: id || undefined, wide, whole, open: whole ? [] : here.open }); } catch (e) {
        leave(); if (!id || mine.gone) throw e;
        host.append(el('div', { class: 'welcome' }, el('h1', {}, 'The tree can\u2019t be drawn'), el('p', { class: 'lead' }, e.message), link('Go to the family tree', 'tree', [], null, 'go'))); return undefined;
      }
      if (mine.gone) return undefined;
      leave();
      if (!t.focus) { now.t = null; await begin(host); return undefined; }
      const middle = t.people.find((p) => p.id === t.focus);
      if (whole) heading('The whole family', 'the whole family'); else if (middle.me) heading('Your family tree', 'your family tree'); else if (middle.name) heading(`${middle.name}\u2019s family tree`);
      if (now.version !== live.now.version) { now.relations.clear(); now.version = live.now.version; }
      if (!drawn && !mine.query.again) host.classList.add('asList');
      const bar = el('div', { class: 'treeBar' }, seg('Show the family', [['drawing', 'Tree'], ['list', 'List']], drawn ? 'drawing' : 'list', (v) => { prefs.set('treeAs', v); now.hold = 'input[type=radio]:checked'; readRoute(true); }),
        whole ? button('Only the nearest', () => go('tree', mine.parts), 'small') : drawn && t.people.length < t.total ? button('The whole family', () => go('tree', mine.parts, { whole: 1 }), 'small') : null,
        !whole && here.open.length ? button('Only the nearest', () => { here.open = []; readRoute(true); }, 'small') : null,
        whole ? null : el('label', { class: 'row' }, el('input', { type: 'checkbox', checked: wide, onchange: (e) => { prefs.set('treeWide', e.target.checked ? 1 : 0); now.hold = 'input[type=checkbox]'; readRoute(true); } }), 'Aunts and uncles'),
        live.now.me && !middle.me ? button('Back to you', () => go('tree', []), 'small') : null);
      const notes = [live.now.me ? null : el('p', {}, 'Who are you? Then everybody gets a word. ', button('Say who you are', () => whoDialog(), 'small')), t.cut ? el('p', {}, `This is a large family: ${t.people.length} of ${t.total.toLocaleString()} are drawn.`) : null,
        whole && !t.cut && t.people.length < t.total ? el('p', {}, `${t.people.length.toLocaleString()} people. ${many(t.total - t.people.length, 'other person isn\u2019t', 'others aren\u2019t')} linked to them.`) : null].filter(Boolean);
      host.append(el('h1', { class: 'skip' }, `The family of ${middle.name || 'somebody without a name'}`));
      if (notes.length) bar.append(el('div', { class: 'treeNotes' }, notes));
      const held = () => { if (now.hold) bar.querySelector(now.hold)?.focus({ preventScroll: true }); now.hold = null; };      // the choice that was just made keeps the keyboard
      if (!drawn) { host.append(bar); asList(host, t); held(); return undefined; }
      spot = here;

      if (!whole && !t.parents.some((l) => l.child === t.focus) && !middle.more.parents) {        // an empty place above: the tree asks to grow
        t.people.push({ id: '+parent', level: -1, name: 'Add a parent', years: '', ghost: async () => { if (await relativeDialog(middle, 'parent')) again(middle.id); } });
        t.parents.push({ child: t.focus, parent: '+parent', how: 'birth' });
      }
      const old = now.plan && now.t ? now.plan : null, side = el('aside', { class: 'sheet hidden', 'aria-label': 'Who this is' });
      if (!!(now.t && now.t.whole) !== whole) now.zoomed = false;
      now.t = t; now.plan = layoutTree(t); view.classList.toggle('many', t.people.length > 500);
      view.setAttribute('aria-label', `The family of ${middle.name}, as a drawing`);
      now.frame = el('div', { class: 'treeFrame' }, bar, el('div', { class: 'stage' }, el('div', { class: 'canvas' }, view, el('div', { class: 'zoom' }, button('\u2212', () => zoom(1 / 1.25), '', { 'aria-label': 'Smaller' }), button('+', () => zoom(1.25), '', { 'aria-label': 'Larger' }), whole ? button(middle.me ? 'Find me' : `Find ${first(middle)}`, () => closer(t.focus)) : null, button('Everybody', () => { glide(true); fit(true); })), el('p', { id: 'treeKeys', class: 'skip' }, 'Arrow keys go to parents, children and whoever stands beside. Enter opens their life, ' + (whole ? 'Space shows who they are, Home finds you.' : 'Space moves the tree to them, Home goes back to you.'))), side));
      host.append(now.frame);
      if (whole && !t.people.some((p) => p.id === here.picked)) here.picked = null;
      const about = whole ? t.people.find((p) => p.id === here.picked) : here.closed ? null : middle;
      const tell = (p) => { side.classList.remove('hidden'); side.replaceChildren(face(p, 'big'), el('h2', {}, p.name || 'No name')); sheet(side, p.id, mine).catch((e) => { if (!mine.gone) banner(e.message); }); };
      now.pick = (who) => { here.picked = who; here.own = true; mark(); tell(t.people.find((p) => p.id === who)); into(who); };
      if (about) tell(about);
      draw(t, old && [...old.at.keys()].some((k) => k === t.focus) ? old : null);
      held();
      if (!old && !here.own) requestAnimationFrame(() => { if (!mine.gone && !here.own) { glide(false); fit(); } });
      let begun = false;
      const size = new ResizeObserver(() => { if (begun && !mine.gone) { if (!here.own) { glide(false); fit(); } else { hold(); place(); if (here.picked) into(here.picked); } } begun = true; }); size.observe(view);
      return () => { size.disconnect(); lit++; Object.assign(here, { k: now.k, zoomed: now.zoomed, w: view.clientWidth, h: view.clientHeight }, here.anchor ? {} : { x: now.x, y: now.y }); };
    },
  });
})();
