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
  const now = { t: null, plan: null, x: 0, y: 0, k: 1, zoomed: false, least: .2, up: 2, down: 2, of: null, aim: null, closed: null, relations: new Map(), version: -1 };
  ink.append(lines, light); world.append(ink);

  const say = (p) => [p.name || 'No name', yours(p), p.years, p.count ? many(p.count, 'item') : ''].filter(Boolean).join(', ');
  const place = () => { world.style.transform = `translate(${now.x}px, ${now.y}px) scale(${now.k})`; view.classList.toggle('far', now.k < .87); view.classList.toggle('tiny', now.k < .3); ink.style.strokeWidth = Math.max(2, 1.3 / now.k); light.style.setProperty('--lit', Math.max(4, 3 / now.k)); };
  const glide = (on) => { view.classList.toggle('gliding', on && !calm()); };

  function zoom(by, cx = view.clientWidth / 2, cy = view.clientHeight / 2, smooth = true) {
    const k = Math.min(1.6, Math.max(now.least, now.k * by));
    glide(smooth); now.x = cx - ((cx - now.x) * k) / now.k; now.y = cy - ((cy - now.y) * k) / now.k; now.k = k; now.zoomed = true; place();
  }
  // Everybody in the window when that is readable; else the one in the middle, in the middle. all: also when it becomes small.
  function fit(all) {
    const { box, at, H } = now.plan, w = view.clientWidth, bar = 58, h = view.clientHeight - bar, pad = 18, focus = at.get(now.t.focus) || { x: 0, y: 0 };
    const whole = Math.min((w - pad * 2) / (box.r - box.l), (h - pad * 2) / (box.b - box.t));
    now.least = now.t.whole ? Math.min(.2, whole) : .2; all = all || (now.t.whole && !now.zoomed);
    if (!now.zoomed || all) now.k = Math.min(1, Math.max(all ? now.least : w < 600 ? .62 : .74, whole));
    const wide = (box.r - box.l) * now.k <= w - 20, tall = (box.b - box.t) * now.k <= h - 20;
    now.x = wide ? w / 2 - ((box.l + box.r) / 2) * now.k : w / 2 - focus.x * now.k;
    now.y = tall ? h / 2 - ((box.t + box.b) / 2) * now.k : Math.min(pad - box.t * now.k, Math.max(h - pad - box.b * now.k, h * .5 - (focus.y + H / 2) * now.k));
    now.y += bar - 8; place();         // below the row of choices
  }
  function closer(id) {     // in the whole family: this person, large enough to read
    const p = now.plan.at.get(id); glide(true); now.k = Math.max(now.k, .9); now.zoomed = true;
    now.x = view.clientWidth / 2 - p.x * now.k; now.y = view.clientHeight / 2 - (p.y + now.plan.H / 2) * now.k; place(); aim(id);
  }
  function into(id) {      // a card that is reached with the keyboard comes into view
    const p = now.plan.at.get(id), { W, H } = now.plan, l = now.x + (p.x - W / 2) * now.k, t = now.y + p.y * now.k, r = l + W * now.k, b = t + H * now.k;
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

  const visit = (id) => { now.closed = null; now.wanted = id; if (id === route.parts[0] && !route.query.whole) readRoute(true); else go('tree', [id]); };
  function more(p) {
    const b = [], add = (n, text, cls, fn) => { if (n) b.push(el('button', { type: 'button', class: `more ${cls}`, tabindex: -1, title: text, 'aria-label': `${text} of ${p.name}`, onclick: (e) => { e.stopPropagation(); fn(); } }, cls === 'up' ? '\u2191 ' : cls === 'down' ? '\u2193 ' : '+', n)); };
    const m = { parents: 0, children: 0, siblings: 0, partners: 0, ...p.more }, up = p.level === -now.up && now.up < 8, down = p.level === now.down && now.down < 8;
    add(m.parents, many(m.parents, 'more parent'), 'up', () => { if (up) { now.up++; redraw(); } else visit(p.id); });
    add(m.children, m.children === 1 ? '1 more child' : `${m.children} more children`, 'down', () => { if (down) { now.down++; redraw(); } else visit(p.id); });
    const beside = (m.siblings || 0) + (m.partners || 0);
    add(beside, [m.siblings && many(m.siblings, 'brother or sister', 'brothers and sisters'), m.partners && many(m.partners, 'partner')].filter(Boolean).join(' and '), 'beside', () => visit(p.id));
    return b;
  }
  const filled = (p) => (p.ghost ? [el('span', { class: 'face plus', 'aria-hidden': 'true' }, '+'), el('span', { class: 'name' }, p.name)]
    : [face(p), el('span', { class: 'name' }, p.name || 'No name'), p.word ? el('span', { class: 'word' }, yours(p)) : null, el('span', { class: 'when' }, p.years)].filter(Boolean));
  function card(p) {
    let c = cards.get(p.id); const fresh = !c;
    if (fresh) {
      const link = el('a', { class: 'kinCard' }), node = el('div', { class: 'kinSpot' }, link);
      link.addEventListener('click', (e) => { if (e.ctrlKey || e.shiftKey) return; e.preventDefault(); if (dragged) return; const q = c.p; if (q.ghost) q.ghost(); else if (q.id === now.t.focus && document.querySelector('.sheet:not(.hidden)')) go('person', [q.id]); else visit(q.id); });
      link.addEventListener('keydown', (e) => key(e, c.p));
      link.addEventListener('focus', () => { aim(c.p.id, false); shine(c.p.id); }); link.addEventListener('blur', () => shine(null));
      node.addEventListener('pointerenter', () => { clearTimeout(now.wait); now.wait = setTimeout(() => shine(c.p.id), 120); }); node.addEventListener('pointerleave', () => { clearTimeout(now.wait); shine(null); });
      link.draggable = false; c = { node, link }; cards.set(p.id, c); world.append(node);
    }
    c.p = p; c.link.href = address(p.ghost ? 'tree' : 'person', p.ghost ? [] : [p.id]); c.link.setAttribute('aria-label', say(p)); c.link.setAttribute('aria-describedby', 'treeKeys');
    c.link.replaceChildren(...filled(p)); c.node.className = `kinSpot ${p.id === now.t.focus ? 'focus' : ''} ${p.ghost ? 'ghost' : ''} ${p.me ? 'me' : ''}`; c.node.replaceChildren(c.link, ...(now.t.whole ? [] : more(p)));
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
    glide(!!from); fit();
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
    else if (e.key === ' ') { e.preventDefault(); if (p.ghost) p.ghost(); else visit(p.id); }
    else if (e.key === 'Home') { e.preventDefault(); if (live.now.me) visit(live.now.me.id); }
    else if (e.key === '+' || e.key === '=') zoom(1.2); else if (e.key === '-') zoom(1 / 1.2); else if (e.key === '0') { glide(true); fit(true); }
  }

  // Dragging and zooming, with a mouse or with fingers
  let dragged = false; const fingers = new Map();
  view.addEventListener('pointerdown', (e) => { if (e.button || e.target.closest('.more')) return; fingers.set(e.pointerId, { x: e.clientX, y: e.clientY }); dragged = false; now.start = { x: e.clientX, y: e.clientY }; });
  view.addEventListener('pointermove', (e) => {
    const f = fingers.get(e.pointerId); if (!f) return;
    if (!dragged && Math.hypot(e.clientX - now.start.x, e.clientY - now.start.y) < 6) return;
    if (!dragged) { dragged = true; glide(false); view.setPointerCapture(e.pointerId); view.classList.add('grabbed'); }
    const others = [...fingers].filter(([id]) => id !== e.pointerId).map(([, o]) => o);
    if (others.length) { const o = others[0], r = view.getBoundingClientRect(), was = Math.hypot(f.x - o.x, f.y - o.y); if (was) zoom(Math.hypot(e.clientX - o.x, e.clientY - o.y) / was, (e.clientX + o.x) / 2 - r.left, (e.clientY + o.y) / 2 - r.top, false); } else { now.x += e.clientX - f.x; now.y += e.clientY - f.y; place(); }
    f.x = e.clientX; f.y = e.clientY;
  });
  for (const end of ['pointerup', 'pointercancel']) view.addEventListener(end, (e) => { fingers.delete(e.pointerId); view.classList.remove('grabbed'); if (dragged) setTimeout(() => { dragged = false; }, 0); });
  view.addEventListener('wheel', (e) => { e.preventDefault(); const r = view.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0014)), e.clientX - r.left, e.clientY - r.top, false); }, { passive: false });

  let redraw = () => {};

  // ---- beside the tree: who this is
  async function sheet(host, id, mine) {
    const close = () => { now.closed = id; host.replaceChildren(); host.classList.add('hidden'); if (cards.has(id)) aim(id); glide(true); fit(); };
    const life = await ask('person/life', { person: id }), p = life.person;
    if (mine.gone) return;
    const pictures = p.count ? await ask('find/items', { filters: { people: [id], pairs: false }, sort: 'newest', limit: 6, count: false }).catch(() => ({ items: [] })) : { items: [] };
    if (mine.gone) return;
    const line = lifeLine(life, { small: true }), after = async (as) => { if (await relativeDialog(p, as)) { now.wanted = id; readRoute(true); } };
    host.classList.remove('hidden');
    host.replaceChildren(...[el('button', { type: 'button', class: 'quiet small sheetClose', onclick: close }, 'Close'), face(p, 'big'), el('h2', {}, p.name || 'No name'), el('p', { class: 'sentence' }, life.sentence && !p.me ? life.sentence : p.me ? 'This is you' : ''), el('p', { class: 'muted' }, p.years),
      el('div', { class: 'row centre' }, link(p.me ? 'See your life' : `See ${her(p)} life`, 'person', [id], null, 'go')), line,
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
        way('2', 'Bring in a family tree', 'A GEDCOM file (.ged) from another program or website. Add the folder it is in.', link('Bring in a family tree', 'add', [], null, 'go')),
        way('3', c.items ? 'Name the faces' : 'Add photos', c.items ? 'Give a face a name, and that person is in the family from then on.' : 'Pick a folder. KinFolio copies the photos, videos and papers, and finds the faces.', c.items ? link('Name the faces', 'faces', [], null, 'go') : link('Add photos', 'add', [], null, 'go')))));
  }

  page('tree', {
    title: 'Family tree',
    async draw(host, mine) {
      await live.ready();
      if (now.t && !mine.parts[0] && now.wanted === undefined) now.wanted = null;
      const drawn = prefs.get('treeAs', 'drawing') === 'drawing', wide = !!prefs.get('treeWide'), whole = drawn && !!mine.query.whole;
      if (drawn && now.t && now.t.focus) host.append(view);      // the old drawing, until the new one is there
      const id = mine.parts[0] || null;
      if (id !== now.of) { now.up = 2; now.down = 2; now.of = id; }
      let t;
      try { t = await ask('tree/around', { person: id || undefined, up: now.up, down: now.down, wide, whole }); } catch (e) { view.remove(); throw e; }
      if (mine.gone) return undefined;
      view.remove();
      if (!t.focus) { now.t = null; await begin(host); return undefined; }
      const middle = t.people.find((p) => p.id === t.focus);
      if (now.version !== live.now.version) { now.relations.clear(); now.version = live.now.version; }
      if (!drawn && !mine.query.again) host.classList.add('asList');
      const bar = el('div', { class: 'treeBar' }, seg('Show the family', [['drawing', 'Tree'], ['list', 'List']], drawn ? 'drawing' : 'list', (v) => { prefs.set('treeAs', v); readRoute(true); }),
        whole ? button('Only the nearest', () => go('tree', mine.parts), 'small') : drawn && t.people.length < t.total ? button('The whole family', () => go('tree', mine.parts, { whole: 1 }), 'small') : null,
        whole ? null : el('label', { class: 'row' }, el('input', { type: 'checkbox', checked: wide, onchange: (e) => { prefs.set('treeWide', e.target.checked ? 1 : 0); readRoute(true); } }), 'Aunts and uncles'),
        live.now.me && !middle.me ? button('Back to you', () => go('tree', []), 'small') : null);
      const notes = [live.now.me ? null : el('p', {}, 'Who are you? Then everybody gets a word. ', button('Say who you are', () => whoDialog(), 'small')), t.cut ? el('p', {}, `This is a large family: ${t.people.length} of ${t.total.toLocaleString()} are drawn.`) : null,
        whole && !t.cut && t.people.length < t.total ? el('p', {}, `${t.people.length.toLocaleString()} people. ${many(t.total - t.people.length, 'other person isn\u2019t', 'others aren\u2019t')} linked to them.`) : null].filter(Boolean);
      host.append(el('h1', { class: 'skip' }, `The family of ${middle.name || 'somebody without a name'}`), bar);
      if (notes.length) bar.append(el('div', { class: 'treeNotes' }, notes));
      if (!drawn) { asList(host, t); return undefined; }

      if (!whole && !t.parents.some((l) => l.child === t.focus) && !middle.more.parents) {        // an empty place above: the tree asks to grow
        t.people.push({ id: '+parent', level: -1, name: 'Add a parent', years: '', ghost: async () => { if (await relativeDialog(middle, 'parent')) readRoute(true); } });
        t.parents.push({ child: t.focus, parent: '+parent', how: 'birth' });
      }
      const old = now.plan && now.t ? now.plan : null, side = el('aside', { class: 'sheet hidden', 'aria-label': 'Who this is' });
      if (!!(now.t && now.t.whole) !== whole) now.zoomed = false;
      now.t = t; now.plan = layoutTree(t); view.classList.toggle('many', t.people.length > 500);
      view.setAttribute('aria-label', `The family of ${middle.name}, as a drawing`);
      host.append(el('div', { class: 'stage' }, el('div', { class: 'canvas' }, view, el('div', { class: 'zoom' }, button('\u2212', () => zoom(1 / 1.25), '', { 'aria-label': 'Smaller' }), button('+', () => zoom(1.25), '', { 'aria-label': 'Larger' }), whole ? button(middle.me ? 'Find me' : `Find ${first(middle)}`, () => closer(t.focus)) : null, button('Everybody', () => { glide(true); fit(true); })), el('p', { id: 'treeKeys', class: 'skip' }, 'Arrow keys go to parents, children and whoever stands beside. Enter opens their life, Space moves the tree to them, Home goes back to you.')), side));
      redraw = () => readRoute(true);
      const open = !whole && (id || t.total < 3) && now.closed !== t.focus;
      if (open) { side.classList.remove('hidden'); side.append(face(middle, 'big'), el('h2', {}, middle.name)); }
      draw(t, old && [...old.at.keys()].some((k) => k === t.focus) ? old : null);
      if (!old) requestAnimationFrame(() => { if (!mine.gone) { glide(false); fit(); } });
      if (open) sheet(side, t.focus, mine).catch((e) => { if (!mine.gone) banner(e.message); });
      let begun = false;
      const size = new ResizeObserver(() => { if (begun && !mine.gone) { glide(false); fit(); } begun = true; }); size.observe(view);
      return () => { size.disconnect(); lit++; };
    },
  });
})();
