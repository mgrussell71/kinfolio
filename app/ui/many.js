// Saying something about many items at once, and adding people and things from any page. After parts.js, before the pages.
'use strict';

const THING = { place: ['place', 'places'], event: ['event', 'events'], group: ['album', 'albums'], person: ['person', 'people'] };

// Someone or something that a picker gave, as an ID: a new one is made now. {kind, id or null, name}
async function made(it, more) {
  if (it.id) return it.id;
  if (it.kind === 'person') return (await ask('person/new', { name: it.name, ...it.place, ...more })).person.id;
  return (await ask('thing/new', { kind: it.kind, name: it.name, ...more })).id;
}

// Several of one kind: a picker, and what was picked as chips that can be taken off. c.picked is the list. With roles each person has one.
function chooseSome({ kind, label, make = true, onchange = () => {}, roles }) {
  const picked = [], chips = el('div', { class: 'chips' });
  const draw = () => { chips.replaceChildren(...picked.map((it) => el('span', { class: 'chip' }, kind === 'person' ? face(it, 'tiny') : null, el('span', {}, it.id ? it.name : `${it.name} (new)`),
    roles ? el('select', { class: 's', 'aria-label': `How is ${it.name} connected?`, onchange: (e) => { it.role = e.target.value; onchange(); } }, [['in', 'in it'], ['wrote', 'wrote it'], ['about', 'it is about them']].map(([v, t]) => el('option', { value: v, selected: v === it.role }, t))) : null,
    el('button', { type: 'button', class: 'quiet small', 'aria-label': `Take off ${it.name}`, onclick: () => { picked.splice(picked.indexOf(it), 1); draw(); onchange(); } }, '\u2715')))); };
  const pick = picker({ kinds: [kind], label, make, onpick(it) { if (!picked.some((p) => p.id === it.id && p.name === it.name)) picked.push({ ...it, role: 'in' }); draw(); onchange(); } });
  return { node: el('div', {}, pick.node, chips), picked, focus: pick.focus,
    check() { const left = pick.input.value.trim(); if (left) { pick.focus(); throw new Error(`Choose \u201C${left}\u201D from the list, or clear it.`); } } };        // what was typed and not chosen is never lost in silence
}

// Apply changes to a choice of items, large or small, and offer the undo. Returns the batch. choice: { items } or { filters, without }
async function applyMany(choice, changes, { label, different = 'leave', after } = {}) {
  let done = await ask('many/apply', { ...choice, changes, label, different });
  if (done.job) { const j = await follow(done); if (j && j.state !== 'done') return null; done = (j && j.result) || {}; }
  undoNotice(`${label}: ${many(done.changed || 0, 'tag')} ${changes.every((c) => c.no) ? 'taken off' : 'added'}${done.left ? `, ${done.left.toLocaleString()} left as they were` : ''}`, done.batch, after);
  live.look();
  return done;
}

// The one way to tag many. Says beforehand what will happen, never replaces a different answer without asking, and can be undone in one step.
// preset: { event: 'Summer at the lake', date: '1978-07', people: [...], place: {...} } fills the form.
// after(done): when it is done, and again after an undo, then without done.
async function tagDialog(choice, count, { after, preset = {}, title } = {}) {
  return dialog(title || `Tag ${many(count, 'item')}`, (close) => {
    let different = 'leave', wait = 0, turn = 0;
    const plan = el('div', { class: 'plan', role: 'status' }), soon = () => { clearTimeout(wait); wait = setTimeout(() => look().catch((e) => { plan.replaceChildren(el('p', { class: 'error' }, e.message)); }), 250); };
    const people = chooseSome({ kind: 'person', label: 'Who is in them?', roles: true, onchange: soon }), place = chooseSome({ kind: 'place', label: 'Where?', onchange: soon }),
      event = chooseSome({ kind: 'event', label: 'What was it?', onchange: soon }), album = chooseSome({ kind: 'group', label: 'Which album?', onchange: soon }), date = text('Date', preset.date || '', { placeholder: 'summer 1987', oninput: soon });
    for (const [c, it] of [[people, preset.people], [place, preset.place], [event, preset.event], [album, preset.group]]) for (const one of [it].flat().filter(Boolean)) c.picked.push({ role: 'in', ...one });
    const chosen = () => [...people.picked, ...place.picked, ...event.picked, ...album.picked];
    const changes = () => [...chosen().map((it) => (it.id ? { kind: it.kind, key: it.kind === 'person' ? `${it.id}/${it.role}` : it.id } : { kind: it.kind, make: { name: it.name, role: it.role, ...(it.kind === 'event' && date.value.trim() ? { date: date.value.trim() } : {}) } })), ...(date.value.trim() ? [{ kind: 'date', value: date.value.trim() }] : [])];
    async function look() {
      const mine = ++turn, those = changes();
      if (!those.length) { plan.replaceChildren('Fill in what they have in common. The rest stays as it is.'); return; }
      let p = await ask('many/plan', { ...choice, changes: those });
      if (mine !== turn) return;
      if (p.job) {      // a very large choice is looked at in the background
        plan.replaceChildren('Looking at all of them. You can already go on.');
        const j = await follow(p); if (mine !== turn) return;
        if (!j || j.state !== 'done') { plan.replaceChildren('It wasn\u2019t looked at beforehand. Different answers stay as they are.'); return; }
        p = j.result;
      }
      const n = p.different_count ?? p.different.length;
      plan.replaceChildren(el('p', {}, el('b', {}, many(p.new, 'new tag')), p.same ? `, ${p.same.toLocaleString()} already there` : '', n ? '. ' : '.', n ? pill('warn', '!', `${n.toLocaleString()} already ${n === 1 ? 'has' : 'have'} another answer`) : null),
        n ? [el('ul', { class: 'others' }, p.different.slice(0, 5).map((d) => el('li', {}, d.row ? el('img', { src: pic.thumb(d.row), alt: '' }) : null, el('span', {}, `${(d.row && (d.row.title || d.row.name)) || ''}: `, el('b', {}, d.when || String(d.value)), d.by ? `, said ${d.by}` : '')))), n > 5 ? el('p', { class: 'muted small' }, `and ${(n - 5).toLocaleString()} more`) : null,
          el('div', { class: 'row' }, seg('What to do with the other answers', [['leave', 'Leave those'], ['replace', 'Replace them'], ['both', 'Keep both, to be settled']], different, (v) => { different = v; }))] : '');
    }
    soon();
    return [title ? el('p', { class: 'muted' }, many(count, 'item')) : null, field('People', people.node), field('Event', event.node), field('Place', place.node), field('Date', date, DATES), field('Album', album.node), plan,
      el('div', { class: 'row' }, button(`Tag ${count === 1 ? 'it' : `all ${count.toLocaleString()}`}`, async () => {
        for (const c of [people, place, event, album]) c.check();
        const those = chosen();
        if (!those.length && !date.value.trim()) throw new Error('Fill in at least one thing first.');
        const label = [...those.map((it) => it.name), date.value.trim()].filter(Boolean).join(', ');
        if (count > 1500) close(true);      // many: that goes on in the background
        const done = await applyMany(choice, changes(), { label, different, after });      // what is new is made in the same step: a new event was then and there
        close(true); if (done && after) await after({ ...done, label, dated: !!date.value.trim() });
      }, 'change'), button('Cancel', () => close()))];
  }, 'wideBox tagBox');
}

// The bar under a grid with tick boxes: how many are chosen, all, none, and what to do with them.   const bar = chooseBar(more); grid({ onpick: bar.show })
function chooseBar({ after, extra } = {}) {
  const node = el('div', { class: 'chooseBar', role: 'region', 'aria-label': 'What is chosen' });
  const show = (g) => {
    const held = [...node.children].indexOf(document.activeElement); node.classList.toggle('some', g.count > 0);
    node.replaceChildren(...(g.count ? [el('b', { role: 'status' }, `${g.count.toLocaleString()} chosen`), g.count < g.total ? button(`All ${g.total.toLocaleString()}`, () => g.all(), 'small') : null, button('None', () => g.none(), 'quiet small'), el('span', { class: 'gap' }),
      button('Tag these', () => tagDialog(g.choice(), g.count, { after }), 'change'), extra ? extra(g) : null] : [el('span', { class: 'muted' }, g.total ? 'Tick photos to tag them together. Shift ticks everything in between.' : ''), g.total ? button(`Tick all ${g.total.toLocaleString()}`, () => g.all(), 'quiet small') : null]).flat().filter(Boolean));
    if (held >= 0) { const b = node.querySelector('button'); if (b) b.focus({ preventScroll: true }); }      // the button that was pressed is gone: the keyboard goes on from here
  };
  return { node, show };
}

// Save a choice as an album, or filters as one that fills itself
const albumDialog = (g, filters) => dialog('Save as an album', (close) => {
  const name = text('Name', '', { placeholder: 'For Grandma\u2019s birthday' }), note = text('Note'), some = g.count > 0; let kind = some || (filters && filters.home) ? 'these' : 'rule';      // an album can't fill itself with a page of the chronicle
  return [field('Name', name), field('Note', note), !filters || filters.home ? null : field('What goes in it', el('div', {}, seg('What goes in it', [['these', some ? `The ${g.count.toLocaleString()} chosen` : `These ${(g.total || 0).toLocaleString()}`], ['rule', 'Fill it by itself']], kind, (v) => { kind = v; })), 'An album that fills itself always shows what fits these filters, also what is added later.'),
    el('div', { class: 'row' }, button('Save the album', async () => {
      if (!name.value.trim()) throw new Error('Give the album a name.');
      const choice = some ? g.choice() : { filters, without: [] };
      const done = await ask('groups/save', { name: name.value.trim(), note: note.value.trim() || undefined, ...(kind === 'rule' ? { rule: filters } : choice) });
      close(true); go('thing', [done.group]); if (done.job) undoNotice('The album is being filled');
    }, 'change'))];
});

// ---------------------------------------------------------------- the family

const HOW = [['birth', 'by birth'], ['adopted', 'adopted'], ['step', 'step'], ['foster', 'foster']];
const RELATIVE = { parent: 'Parent', partner: 'Partner', child: 'Child', sibling: 'Brother or sister' };
const SEX = [['F', 'Woman'], ['M', 'Man'], ['', 'Not said']];

// Where somebody belongs in the family, as a part of a dialog. value(): { as, to, how or tie }, { outside: true }, or {} for not known yet; it throws when something is missing.
function placeForm(called) {
  const AS = [['', 'I don\u2019t know yet'], ['child', 'child of\u2026'], ['partner', 'married to, or partner of\u2026'], ['parent', 'parent of\u2026'], ['sibling', 'brother or sister of\u2026'], ['outside', 'a friend or neighbour, not family']];
  const as = el('select', { 'aria-label': `How is ${called} related to the family?` }, AS.map(([v, t]) => el('option', { value: v }, t))), more = el('div', {}); let to = null, how = 'birth', tie = 'married';
  const whom = picker({ kinds: ['person'], label: 'Of whom?', placeholder: 'Type a name', onpick(it) { to = it; draw(); } });
  function draw() {
    if (!as.value || as.value === 'outside') { more.replaceChildren(); return; }
    more.replaceChildren(...[to ? el('div', { class: 'row tight' }, face(to, 'tiny'), el('b', {}, to.name), el('span', { class: 'muted small' }, [to.years, yours(to)].filter(Boolean).join(', ')), button('Change', () => { to = null; draw(); whom.focus(); }, 'quiet small')) : whom.node,
      as.value === 'child' || as.value === 'parent' ? seg('How', HOW, how, (v) => { how = v; }) : as.value === 'partner' ? seg('Together as', [['married', 'Married'], ['partners', 'Partners']], tie, (v) => { tie = v; }) : null].filter(Boolean));
  }
  as.addEventListener('change', draw);
  return { node: el('div', { class: 'placeForm' }, as, more), focus: () => as.focus(),
    value() {
      if (!as.value) return {}; if (as.value === 'outside') return { outside: true };
      if (!to) { whom.focus(); throw new Error(`Choose whose ${{ child: 'child', partner: 'partner', parent: 'parent', sibling: 'brother or sister' }[as.value]} ${called} is.`); }
      return { as: as.value, to: to.id, ...(as.value === 'partner' ? { tie } : as.value === 'sibling' ? {} : { how }) };
    } };
}

// Somebody new? First whether it isn't one of those who are there, then their place in the family. Nothing is made here: it gives back what a picker gives, or undefined.
async function newPerson(name) {
  const [{ names }, { names: others }] = await Promise.all([ask('find/names', { words: name, kinds: ['person'], near: true, limit: 4 }), ask('find/names', { kinds: ['person'], limit: 1 })]);
  return dialog(`Add ${name} as a new person?`, (close) => {
    const called = text('Name', name, { maxlength: 200 }), place = placeForm(name.split(' ')[0]);
    return [names.length ? el('section', { class: 'plain' }, el('p', {}, el('b', {}, 'Is it somebody who is there already?')), el('div', { class: 'likeThem' }, names.map((p) => el('button', { type: 'button', onclick: () => close(p) }, face(p, 'tiny'), el('span', {}, el('b', {}, p.name), ' ', el('span', { class: 'muted small' }, [p.years, yours(p)].filter(Boolean).join(', '))))))) : null,
      field('Name', called), others.length ? el('div', { class: 'field' }, el('span', {}, `How is ${name.split(' ')[0]} related to the family?`), place.node, el('span', { class: 'hint' }, 'When you don\u2019t know yet, KinFolio keeps it for you under \u201CTo answer\u201D.')) : null,
      el('div', { class: 'row' }, button('Add as a new person', () => { const now = called.value.trim(); if (!now) throw new Error('Type a name.'); close({ kind: 'person', id: null, name: now, place: place.value() }); }, 'change'), button('Cancel', () => close()))];
  }, 'wideBox');
}

// The place of somebody who is there already. Returns true when something was said.
async function placeDialog(person, after) {
  const called = first(person), place = placeForm(called);
  return dialog(`How is ${called} related to the family?`, (close) => [el('div', { class: 'row tight' }, face(person), el('div', {}, el('b', { class: 'name' }, person.name), el('p', { class: 'muted small' }, person.years))), place.node,
    el('div', { class: 'row' }, button('Save', async () => {
      const v = place.value(); if (!v.as && !v.outside) { place.focus(); throw new Error('Choose how, or press Cancel.'); }
      const done = v.outside ? await ask('person/outside', { person: person.id }) : await ask('tree/link', { person: v.to, as: v.as, other: person.id, ...(v.how ? { how: v.how } : {}), ...(v.tie ? { kind: v.tie } : {}) });
      close(true); undoNotice(v.outside ? `${person.name} is a friend or neighbour` : `${person.name} is linked to the family`, done.batch, after); live.look();
    }, 'change'), button('Cancel', () => close()))], 'wideBox');
}

// Add somebody beside somebody. Returns the card of the other one.
async function relativeDialog(person, as = 'parent') {
  return dialog(`Add a relative of ${first(person)}`, (close) => {
    let other = null, sex = '', how = 'birth', kind = 'married';
    const chosen = el('div', {}), born = text('Born', '', { placeholder: '1936' }), died = text('Died'), from = text('Since', '', { placeholder: '1959' }), to = text('Until'), body = el('div', {}), ended = el('input', { type: 'checkbox' });
    const pick = picker({ kinds: ['person'], label: 'Name', placeholder: 'Type the name', make: 'later', onpick(it) { other = it; draw(); } });
    function draw() {
      chosen.replaceChildren(...(other ? [el('div', { class: 'row' }, el('span', { class: 'chip' }, face(other, 'tiny'), other.name, el('span', { class: 'muted small' }, other.id ? other.years || 'already in the tree' : 'new')), button('Somebody else', () => { other = null; draw(); pick.focus(); }, 'quiet small'))] : [pick.node]));
      body.replaceChildren(...[as === 'parent' || as === 'child' ? field('How', seg('How', HOW, how, (v) => { how = v; })) : null,
        as === 'partner' ? [field('Together as', seg('Together as', [['married', 'Married'], ['partners', 'Partners']], kind, (v) => { kind = v; })), el('div', { class: 'two' }, field('Since', from), field('Until', to)), el('label', { class: 'row' }, ended, 'They separated')] : null,
        other && !other.id ? [field('Woman or man', seg('Woman or man', SEX, sex, (v) => { sex = v; })), el('div', { class: 'two' }, field('Born', born), field('Died', died)), el('p', { class: 'hint' }, 'Leave empty what you don\u2019t know. "About 1936" is fine too.')] : null].flat().filter(Boolean));
    }
    draw();
    return [seg('What are they?', Object.entries(RELATIVE), as, (v) => { as = v; draw(); }), el('div', { class: 'field' }, el('span', {}, 'Name'), chosen), body,
      el('div', { class: 'row' }, button('Add', async () => {
        const typed = pick.input.value.trim();
        if (!other && typed) {       // typed and not chosen: somebody by that name, or almost, may be there already
          if ((await ask('find/names', { words: typed, kinds: ['person'], near: true, limit: 1 })).names.length) { pick.focus(); throw new Error(`Choose \u201C${typed}\u201D from the list, so that nobody is there twice.`); }
          other = { id: null, name: typed };
        }
        if (!other) throw new Error('Type a name first.');
        const link = { person: person.id, as, ...(other.id ? { other: other.id } : { name: other.name, sex: sex || undefined, born: born.value.trim() || undefined, died: died.value.trim() || undefined }) };
        if (as === 'parent' || as === 'child') link.how = how;
        if (as === 'partner') Object.assign(link, { kind, from: from.value.trim() || undefined, to: to.value.trim() || undefined, ended: ended.checked ? (kind === 'married' ? 'divorced' : 'separated') : undefined });
        close((await ask('tree/link', link)).other); live.look();
      }, 'change'), button('Cancel', () => close()))];
  });
}

// A life as one line, from birth to death or today: a bar for the photos of each year, a mark for each event. With onpick its chapters are buttons.
function lifeLine(life, { onpick, small } = {}) {
  const p = life.person, year = (d) => { const m = /\d{3}[\dX]/.exec(d || ''); return m ? Number(m[0].replace(/X/g, '0')) : null; }, events = life.chapters.flatMap((c) => c.events);
  const seen = [year(p.born), year(p.died), ...life.years.map((y) => y.year), ...events.map((e) => e.year)].filter((y) => y);
  if (!seen.length) return null;
  const now = new Date().getFullYear(), from = Math.min(...seen), alive = !p.died && now - from < 100, to = Math.max(from + 1, ...seen, alive ? now : 0) + 1, most = Math.max(1, ...life.years.map((y) => y.count));
  const x = (y) => `${((Math.max(from, Math.min(to, y)) - from) / (to - from)) * 100}%`, w = (a, b) => `${((Math.min(to, b) - Math.max(from, a)) / (to - from)) * 100}%`;
  const place = (e, left, width, height) => { e.style.left = left; if (width) e.style.width = width; if (height) e.style.height = height; return e; };
  const bars = life.years.map((y) => place(el('i', { class: 'bar', title: `${y.year}: ${many(y.count, 'item')}` }), x(y.year), w(y.year, y.year + 1), `${20 + 80 * Math.sqrt(y.count / most)}%`));
  const marks = events.filter((e) => e.year).map((e) => place(el('i', { class: `mark ${e.kind}`, title: `${e.title}, ${e.when}` }), x(e.year + .5)));
  const parts = small ? [] : life.chapters.map((c, i) => place(el('button', { type: 'button', class: 'part', 'data-part': i, title: `${c.title}, ${c.years}`, 'aria-label': `${c.title}, ${c.years}: ${many(c.count, 'item')}`, onclick: () => onpick(i) }, el('span', {}, c.title)), x(c.from), w(c.from, c.to + 1)));
  const step = [1, 2, 5, 10, 20, 50].find((s) => (to - from) / s <= (small || innerWidth < 600 ? 5 : 10)), years = [];
  for (let y = Math.ceil(from / step) * step; y < to; y += step) years.push(place(el('span', { class: 'yr' }, y), x(y)));
  const node = el('div', { class: `line ${small ? 'smallLine' : ''}`, role: 'group', 'aria-label': `The life of ${p.name} from ${from} to ${alive ? 'today' : to - 1}` }, parts, el('div', { class: 'bars', 'aria-hidden': 'true' }, bars, marks), el('div', { class: 'years', 'aria-hidden': 'true' }, years));
  return Object.assign(node, { at(i) { parts.forEach((b, n) => { if (n === i) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); }); } });
}

// ---------------------------------------------------------------- things to read

// A story or a letter as a page of a book. s: one of person/stories. Long ones are opened in the item.
function storyCard(s, by) {
  const i = s.item, wrote = s.people.filter((p) => p.role === 'wrote'), others = s.people.filter((p) => p.role !== 'wrote'), name = i.title || (s.kind === 'writing' ? i.name : '');
  return el('article', { class: `bookPage ${s.kind}` }, el('a', { class: 'bookPhoto', href: address('item', [i.sha]), onclick: () => trail.keep({ title: 'Stories', shas: by || [i.sha] }), 'aria-label': `Open ${i.title || i.name}` }, el('img', { src: pic.thumb(i), alt: '', loading: 'lazy' })),
    el('div', { class: 'bookText' }, el('h2', {}, name || whenText(i)), el('p', { class: 'muted small' }, [s.kind === 'writing' ? (wrote.length ? `Written by ${wrote.map((p) => p.name).join(' and ')}` : 'A paper') : `Told by ${s.by || 'somebody'}`, name ? whenText(i) : ''].filter(Boolean).join(', ')),
      el('div', { class: 'prose' }, s.text, s.more ? '\u2026 ' : '', s.more ? link('Read on', 'item', [i.sha]) : null, s.text ? null : el('span', { class: 'muted' }, 'Nobody has typed out yet what it says. ', link('Do it now', 'item', [i.sha]))), others.length || wrote.length ? el('div', { class: 'chips' }, [...wrote, ...others].map((p) => personChip(p))) : null));
}
