// Everything, narrowed by any filters together. #find?f=<the filters as JSON>&sort=date. #photos is the same to browse in: without the words, and with the albums beside it
'use strict';

const PORTRAITS = new Set(), NAMES = new Map();      // names of people, places, events and albums, as pages come across them
const nameOf = async (id) => {
  if (!NAMES.has(id)) NAMES.set(id, await (id.startsWith('p-') ? ask('person/life', { person: id }).then((l) => { if (l.person.portrait) PORTRAITS.add(id); return l.person.name; }) : ask('thing/get', { id }).then((t) => t.name)).catch(() => 'not in this archive any more'));
  return NAMES.get(id);
};
const MISSING = [['people', 'nobody named'], ['date', 'no date'], ['exact date', 'no exact date'], ['place', 'no place'], ['event', 'no event'], ['group', 'in no album'], ['title', 'no title'], ['story', 'no story'], ['text', 'no text']];
const TYPES = [['photo', 'Photos'], ['video', 'Videos'], ['document', 'Papers'], ['sound', 'Sound']];
// A place in time of the chronicle: 1978, 1978-07, 197X, "=1978" only what says no more than that, "?1978" what could be from then
const homeWords = (h) => { if (h === 'undated') return 'no date'; if (h === 'wide') return 'from a stretch of many years'; if (h.startsWith('span:')) return `${h.slice(5, 9)} to ${h.split('-')[1].slice(0, 4)}`; const at = h.replace(/^[=?]/, ''), says = /X$/.test(at) ? `the ${at.slice(0, 3)}0s` : at.length > 4 ? new Date(`${at.length > 7 ? at : `${at}-01`}T12:00`).toLocaleDateString('en-GB', { day: at.length > 7 ? 'numeric' : undefined, month: 'long', year: 'numeric' }) : at; return h[0] === '=' ? `${says}, no nearer date` : h[0] === '?' ? `perhaps ${says}` : says; };
// Each filter as [what it is called, the filters without it]
async function filterChips(f) {
  const out = [], but = (key, value) => { const g = { ...f }; if (value === undefined) delete g[key]; else g[key] = value; return g; };
  for (const [key, word] of [['people', ''], ['places', 'at '], ['events', ''], ['groups', 'album ']]) for (const id of f[key] || []) { const left = f[key].filter((x) => x !== id), g = but(key, left.length ? left : undefined); if (key === 'people' && !left.length) { delete g.role; delete g.any_person; } out.push([word + await nameOf(id), g, id]); }
  if (f.years !== undefined) { const [a, b] = Array.isArray(f.years) ? f.years : [f.years, f.years]; out.push([a === b ? String(a) : `${a} to ${b}`, but('years')]); }
  if (f.from || f.to) { const g = but('from'); delete g.to; out.push([f.from && f.to ? `${f.from} to ${f.to}` : f.from ? `from ${f.from}` : `until ${f.to}`, g]); }
  for (const t of f.types || []) { const left = f.types.filter((x) => x !== t); out.push([(TYPES.find((x) => x[0] === t) || [t, t])[1].toLowerCase(), but('types', left.length ? left : undefined)]); }
  if (f.words) out.push([`\u201C${f.words}\u201D`, but('words')]);
  for (const m of f.missing || []) { const left = f.missing.filter((x) => x !== m); out.push([(MISSING.find((x) => x[0] === m) || [m, `no ${m}`])[1], but('missing', left.length ? left : undefined)]); }
  if (f.dated === false) out.push(['no date', but('dated')]);
  if (f.home) out.push([homeWords(f.home), but('home')]);
  if (f.folder) out.push([`folder ${f.folder}`, but('folder')]);
  if (f.import) out.push(['one import', but('import')]); if (f.near) out.push(['around one spot', but('near')]); if (f.alike) out.push(['look-alikes', but('alike')]); if (f.items) out.push([many(f.items.length, 'chosen item'), but('items')]);
  if (f.status) out.push([f.status === 'to review' ? 'with something to answer' : f.status, but('status')]);
  if (f.sure) out.push([f.sure === 'confirmed' ? 'only what is confirmed' : 'with guesses too', but('sure')]);
  return out;
}

const findTabs = (on) => tabs('Photos and Papers', [[address('photos'), 'Everything', 0, on === 'photos'], [address('albums'), 'Albums', 0, on === 'albums']]);

(() => {
  let keep = {}, held = null, before = '';       // what is the same after the page is drawn again: which lists are open, how far they were scrolled, and which choice the keyboard was on
  const FIRST = 7, STILL = { people: 'people', date: 'years', place: 'places', event: 'events', group: 'groups' };       // "no place" takes the place of the chosen places

  const draw = (browse) => async (host, mine) => {
    const here = browse ? 'photos' : 'find', called = browse ? 'Photos and Papers' : 'Find'; if (before !== here) { before = here; keep = {}; }
    await live.ready();
    let f = { pairs: false }; try { if (mine.query.f) f = JSON.parse(mine.query.f); } catch (e) { /* an address somebody typed: everything */ }
    const sort = mine.query.sort || 'date', to = (g, s = sort) => { f = g; go(here, [], { f: Object.keys(g).some((k) => k !== 'pairs') ? JSON.stringify(g) : '', sort: s === 'date' ? '' : s }); };      // f: somebody quick ticks two before the page is drawn again, and both count
    const less = (g, key, gone) => { const left = (g[key] || []).filter((x) => x !== gone); if (left.length) g[key] = left; else { delete g[key]; if (key === 'people') { delete g.role; delete g.any_person; } } return g; };
    const flip = (key, value, gap) => { if ((f[key] || []).includes(value)) { to(less({ ...f }, key, value)); return; } const g = { ...f, [key]: [...(f[key] || []), value] }; to(gap ? less(g, 'missing', gap) : g); };
    const still = (gap) => { if ((f.missing || []).includes(gap)) { to(less({ ...f }, 'missing', gap)); return; } const g = { ...f, missing: [...(f.missing || []), gap] }; if (STILL[gap]) delete g[STILL[gap]]; if (gap === 'people') { delete g.role; delete g.any_person; } if (gap === 'date') { delete g.from; delete g.to; } to(g); };
    // Years, from the ruler, the choices or the field. The same ones again: all years
    const setYears = (a, b) => { const g = { ...f }, now = [f.years ?? []].flat(), same = now.length && now[0] === a && now.at(-1) === b; for (const k of ['years', 'from', 'to', 'home', 'dated']) delete g[k]; if (!same) g.years = [a, b]; to(less(g, 'missing', 'date')); };
    const timeless = less({ ...f }, 'missing', 'date'); for (const k of ['years', 'from', 'to', 'home', 'dated']) delete timeless[k];
    ruler.filter(timeless); ruler.narrow(setYears); if (f.years !== undefined) { const [a, b = a] = [f.years].flat(); ruler.shade([{ first: a * 10000 + 101, last: b * 10000 + 1231, words: a === b ? `${a}` : `${a} to ${b}` }]); }
    const way = trail.now, from = way && way.left && Date.now() - way.left < 3000 && way.back === location.hash && way.filters ? way.at : null, spot = from ? await ask('find/position', { sha: from, filters: f, sort }).catch(() => null) : null;
    const chips = await filterChips(f); if (mine.gone) return undefined;
    const title = chips.map(([t]) => t).join(', '), total = el('b', {}), some = el('span', { class: 'row tight hidden' }), after = (done) => (done && !done.dated && !f.missing && f.dated === undefined ? choices() : readRoute(true));      // the ticks stay when the list stays the same
    const bar = chooseBar({ after, extra: (g) => [button('Put in an album', () => albumDialog(g, f)), button('Make an event', async () => { const c = await g.fixed(); await chron.newEvent(c, g.count); })] }), heads = sort === 'date' || sort === 'newest' ? (i) => decade(i) : null; let rack = null;
    const g = grid({ load: async (offset, limit) => { const got = await ask('find/items', { filters: f, sort, offset, limit }); for (const i of got.items) delete i.snippet; return got; }, shapes: true, filters: f, sort, title: title || called, pick: true, heads, start: spot && spot.position > 59 ? Math.floor(spot.position / 12) * 12 - 12 : 0,
      onpick(x) { total.textContent = many(x.total || 0, 'item'); some.classList.toggle('hidden', !x.total); bar.show(x); if (rack) rack.at(); }, onload: (items) => { if (rack) rack.look(items); }, onat: () => { if (rack) rack.at(); },
      empty: chips.length ? nothing('Nothing fits all of these together.', ...chips.slice(0, 4).map(([t, without]) => button(`Without ${t}`, () => to(without), 'small'))) : nothing('There is nothing in the archive yet.', link('Add photos', 'add', [], null, 'go')) });
    // After a key: the tiles stay where they are, only what they say and the counts are new
    rack = rackBar({ grid: g, after: async (those) => { if (mine.gone) return; g.tagged(null, those); await g.again(those); await choices(); } });

    const choose = el('div', { class: 'facets' }), words = text('Words', f.words || '', { type: 'search', placeholder: 'Words in names, stories and texts, such as boat or "blue tin"' });
    const seek = el('form', { class: 'f-seek', role: 'search', onsubmit: (e) => { e.preventDefault(); const g2 = { ...f, words: words.value.trim() }; if (!g2.words) delete g2.words; to(g2); } }, words, el('button', { class: 'strong' }, 'Find'));
    const [y1, y2 = y1] = [f.years ?? []].flat(), typed = text('Year, or years such as 1970-1979', y1 === undefined ? '' : y1 === y2 ? String(y1) : `${y1}-${y2}`, { inputmode: 'numeric', placeholder: '1978 or 1970-1979', autocomplete: 'off' });
    const takeYears = () => {
      const t = typed.value.trim(), m = /^(\d{4})(?:\s*(?:-|\u2013|to)\s*(\d{4}))?$/.exec(t), ten = /^(\d{3})0s$/.exec(t); if (t === typed.defaultValue) return; typed.defaultValue = t; typed.removeAttribute('aria-invalid');
      if (!t) { const g2 = { ...f }; delete g2.years; to(g2); } else if (ten) setYears(ten[1] * 10, ten[1] * 10 + 9); else if (m) setYears(...[+m[1], +(m[2] || m[1])].sort((a, b) => a - b)); else { typed.setAttribute('aria-invalid', 'true'); banner('Type a year, such as 1978, or years, such as 1970-1979.'); }
    };
    typed.addEventListener('keydown', (e) => { if (e.key === 'Enter') takeYears(); }); typed.addEventListener('change', takeYears);
    const narrow = el('details', { class: 'narrowBox', open: keep.narrow ?? (innerWidth > 1000 && (!browse || chips.length > 0)), ontoggle: () => { keep.narrow = narrow.open; } }, el('summary', {}, 'Narrow it down'), field('Year or years', typed), choose), jump = el('span', { class: 'row tight' });
    // ---- the passages in stories and papers with these words (a name or title is said by the picture itself), above the pictures. Looked up once, so that they don't grow while somebody scrolls
    const told = el('section', { class: 'plain f-told hidden', 'aria-label': 'Where the words are' }), PASSAGES = 5;
    async function passages() {
      if (!f.words) return; const ul = el('ul', {}), more = button('Show more', () => part(20), 'quiet small'), waiting = []; let at = 0, all = Infinity;
      const part = async (n) => {
        for (let tries = 0; waiting.length <= n && at < all && tries < 8; tries++) { const got = await ask('find/items', { filters: f, sort, offset: at, limit: 60 }); if (mine.gone) return; all = got.items.length ? got.total : 0; at += got.items.length; waiting.push(...got.items.filter((i) => i.snippet && (i.snippet_in === 'story' || i.snippet_in === 'text'))); }
        ul.append(...waiting.splice(0, n).map((i) => el('li', {}, el('a', { href: address('item', [i.sha]), onclick: () => trail.keep({ title, shas: [i.sha], filters: f, sort, grow: true }), tabindex: -1, 'aria-hidden': 'true' }, el('img', { src: pic.thumb(i), alt: '', loading: 'lazy' })), el('div', {}, el('a', { href: address('item', [i.sha]), onclick: () => trail.keep({ title, shas: [i.sha], filters: f, sort, grow: true }) }, i.title || i.name), el('span', { class: 'muted small' }, ` ${whenText(i)}`), el('p', {}, marked(i.snippet))))));
        told.classList.toggle('hidden', !ul.childElementCount); more.classList.toggle('hidden', !waiting.length && at >= all);
      };
      told.append(el('h2', {}, 'Where it is written'), ul, more); await part(PASSAGES);
    }
    host.append(browse ? findTabs('photos') : '', head(called, null, jump, el('label', { class: 'row tight' }, el('span', { class: 'muted' }, 'Order'), el('select', { onchange: (e) => to(f, e.target.value) }, [['date', 'Oldest first'], ['newest', 'Newest first'], ['added', 'Last added first'], ['name', 'By name']].map(([v, t]) => el('option', { value: v, selected: v === sort }, t))))), browse ? '' : seek, browse || chips.length ? '' : el('p', { class: 'hint f-hint' }, 'Combine anything: a person, a year, a place, a word. Words in quotation marks stay together.'),
      el('div', { class: 'finding' }, narrow, el('div', {}, el('div', { class: 'f-found' }, el('div', { class: 'chips active' }, el('span', { role: 'status' }, total), chips.map(([t, without, id]) => el('span', { class: 'chip' }, id && id.startsWith('p-') ? face({ id, name: t, portrait: PORTRAITS.has(id) }, 'tiny') : null, t, button('\u2715', () => to(without), 'quiet small', { 'aria-label': `Without ${t}` }))), chips.length > 1 ? button('All of it again', () => to({ pairs: false }), 'quiet small') : null,
        (f.people || []).length > 1 ? seg('These people', [['', 'together'], ['any', 'any of them']], f.any_person ? 'any' : '', (v) => { const x = { ...f }; if (v) x.any_person = true; else delete x.any_person; to(x); }) : null,
        (f.people || []).length ? seg('How', [['', 'in any way'], ['in', 'in it'], ['wrote', 'wrote it'], ['about', 'about']], f.role || '', (v) => { const x = { ...f }; if (v) x.role = v; else delete x.role; to(x); }) : null), some), told, el('div', { class: 'f-tools' }, bar.node, rack.node), g.node)));
    some.append(chron.play('Play it', f), button('Save as an album', () => albumDialog(g, f)));
    if (!browse && !chips.length && !from && !held && innerWidth > 700 && matchMedia('(hover: hover)').matches) words.focus({ preventScroll: true });
    const off = keys((e) => { if (e.key === '/') { e.preventDefault(); if (browse) go('find'); else { words.focus(); words.select(); } } });
    if (from) { (async () => { await g.more(); if (!mine.gone && !await g.focus(from) && spot && spot.position === null && way.shas) for (const s of way.shas.slice(way.shas.indexOf(from))) if (await g.focus(s)) break; })().catch((e) => banner(e.message)); }

    // ---- to a year, or to the end, without loading what is before it
    async function years() {
      const got = await ask('find/marks', { filters: f, sort }); if (mine.gone || got.total <= 60) return;
      const jumpTo = async (n) => { await g.go(n); await g.focus(0); };
      jump.replaceChildren(got.marks.length > 1 ? el('label', { class: 'row tight' }, el('span', { class: 'muted' }, 'Go to'), el('select', { class: 'f-jump', onchange: (e) => { const n = e.target.value; if (n !== '') jumpTo(Number(n)).catch((x) => banner(x.message)); e.target.value = ''; } }, el('option', { value: '' }, 'a year'), got.marks.map((m) => el('option', { value: m.offset }, `${m.label} (${m.count.toLocaleString()})`)))) : '', button('The end', () => g.end(), 'quiet small'));
    }

    // ---- the choices, each with how many are left when it is taken
    let turn = 0, once = false;
    async function choices() {
      const my = ++turn, c = await ask('find/facets', { filters: f, limit: 60 }); if (mine.gone || my !== turn) return; if (g.total !== null && c.total !== g.total) g.tagged(c.total, []);
      const facet = (id, on, name, n, press, bar_) => el('label', { class: `facet ${on ? 'on' : ''}` }, el('input', { type: 'checkbox', checked: on, 'data-key': id, onchange: () => { held = { key: id, at: Date.now() }; press(); } }), el('span', { class: bar_ ? 'f-year' : 'grow' }, name), bar_ || null, n != null ? el('span', { class: 'n' }, n.toLocaleString()) : null);
      const list = (label, kind, key, rows, gap) => {
        for (const r of rows) NAMES.set(r.id, r.name);
        if (!rows.length) return null; const now = f[key] || [], ul = el('ul', {}), line = (r) => el('li', {}, facet(r.id, now.includes(r.id), r.name || 'No name', r.count, () => flip(key, r.id, gap)));
        const order = (them) => [...them.filter((r) => now.includes(r.id)), ...them.filter((r) => !now.includes(r.id))], short = (all) => { const them = order(rows); ul.replaceChildren(...them.slice(0, all ? 60 : Math.max(FIRST, now.length)).map(line)); };
        short(keep[kind]); let more = null, look = null;
        if (rows.length > FIRST) more = button(keep[kind] ? 'Fewer' : rows.length >= 60 ? 'More' : `All ${rows.length}`, () => { keep[kind] = !keep[kind]; more.textContent = keep[kind] ? 'Fewer' : rows.length >= 60 ? 'More' : `All ${rows.length}`; more.setAttribute('aria-expanded', String(!!keep[kind])); short(keep[kind]); }, 'quiet small', { 'aria-expanded': String(!!keep[kind]) });
        if (rows.length > FIRST) {
          look = text(`Find in ${label.toLowerCase()}`, '', { type: 'search', placeholder: `Find ${THING[kind][0] === 'person' ? 'a person' : THING[kind][0] === 'place' ? 'a place' : `an ${THING[kind][0]}`}` }); let wait = 0, asked = 0;
          look.addEventListener('input', () => { clearTimeout(wait); wait = setTimeout(async () => { const mine_ = ++asked, w = look.value.trim(); more.classList.toggle('hidden', !!w); if (!w) { short(keep[kind]); return; } try { const got = (await ask('find/facets', { filters: f, which: [kind], words: w, limit: 30 }))[kind]; if (mine_ !== asked) return; for (const r of got) NAMES.set(r.id, r.name); ul.replaceChildren(...(got.length ? got.map(line) : [el('li', { class: 'muted small pad' }, 'Nobody and nothing like that in these.')])); } catch (e) { banner(e.message); } }, 180); });
          look.addEventListener('keydown', (e) => { if (e.key === 'Enter') { const one = ul.querySelector('input'); if (one) one.click(); } });
        }
        return el('section', { class: 'plain', 'aria-label': label }, el('h2', {}, label), look, ul, more);
      };
      const time = () => {
        const [a, b] = Array.isArray(f.years) ? f.years : f.years !== undefined ? [f.years, f.years] : [null, null], all = c.year.filter((y) => y.value != null); if (!all.length) return null;
        const first = all[0].value, last = all.at(-1).value, near = a !== null && b - a < 13, fine = last - first < 13 || near, low = near ? Math.floor(a / 10) * 10 : first, high = near ? Math.max(b, low + 9) : last, rows = fine ? all.filter((y) => y.value >= low && y.value <= high) : c.decade, step = fine ? 1 : 10, most = Math.max(1, ...rows.map((y) => y.count));
        return el('section', { class: 'plain', 'aria-label': 'Years' }, el('h2', {}, 'Years'), el('ul', { class: 'yearBars' }, rows.map((y) => { const i = el('i', {}), on = a !== null && a === y.value && b === y.value + step - 1; i.style.width = `${(y.count / most) * 100}%`; return el('li', {}, facet(`y${y.value}`, on, fine ? String(y.value) : `${y.value}s`, y.count, () => setYears(y.value, y.value + step - 1), el('span', { class: 'barBox', 'aria-hidden': 'true' }, i))); })),
          near && (last > high || first < low) ? button('All years', () => { const g2 = { ...f }; delete g2.years; to(g2); }, 'quiet small') : null);
      };
      const kinds = new Map(c.type.map((t) => [t.value, t.count])), gaps = { people: c.missing.person, date: c.missing.year, 'exact date': c.missing['exact date'], place: c.missing.place, event: c.missing.event, group: c.missing.group, title: c.missing.title, story: c.missing.story, text: c.missing.text }, there = document.activeElement && choose.contains(document.activeElement) ? document.activeElement.dataset.key : null;
      choose.replaceChildren(...[list('People', 'person', 'people', c.person, 'people'), time(), el('section', { class: 'plain', 'aria-label': 'Type' }, el('h2', {}, 'Type'), TYPES.filter(([v]) => kinds.has(v) || (f.types || []).includes(v)).map(([v, t]) => facet(`t${v}`, (f.types || []).includes(v), t, kinds.get(v) || 0, () => flip('types', v)))),
        list('Places', 'place', 'places', c.place, 'place'), list('Events', 'event', 'events', c.event, 'event'), list('Albums', 'group', 'groups', c.group, 'group'), el('section', { class: 'plain', 'aria-label': 'Still missing' }, el('h2', {}, 'Still missing'), MISSING.filter(([v]) => gaps[v] || (f.missing || []).includes(v)).map(([v, t]) => facet(`m${v}`, (f.missing || []).includes(v), t[0].toUpperCase() + t.slice(1), gaps[v] || 0, () => still(v))))].filter(Boolean));
      const back = there || (!once && held && Date.now() - held.at < 5000 && (document.activeElement === document.body || !host.contains(document.activeElement) || document.activeElement.matches('h1')) ? held.key : null); if (!once) { narrow.scrollTop = keep.scroll || 0; held = null; } once = true;
      const it = back && [...choose.querySelectorAll('[data-key]')].find((x) => x.dataset.key === back); if (it) it.focus({ preventScroll: innerWidth > 1000 });
    }
    narrow.addEventListener('scroll', () => { if (once) keep.scroll = narrow.scrollTop; });
    await Promise.all([choices(), years(), passages()]);
    return () => { off(); rack.off(); };
  };
  page('find', { title: 'Find', ruler: true, draw: draw(false) });
  page('photos', { title: 'Photos and Papers', ruler: true, draw: draw(true) });
})();
