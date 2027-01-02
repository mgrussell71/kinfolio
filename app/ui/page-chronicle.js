// The family chronicle: #chronicle, and a decade, year, month or day of it: #time/196X, #time/1978, #time/1978-07, #time/1978-07-14.
// ?f=<filters as JSON> narrows all of it, for example to one person; #time/?1978 is what could be from 1978 too.
'use strict';

// What every page of time shares: the thread with its stretches, events, births and weddings, what was told, and pictures in their own shape.
//   chron.thread(chron.knot('1978', address('time', ['1978']), part, ...what), ...)
const chron = (() => {
  const MOMENT = { born: ['\u2605', 'was born', 'Born'], married: ['\u26AD', 'married', 'Married'], died: ['\u25CF', 'died', 'Died'] };
  const quoted = (f) => (f && Object.keys(f).length ? { f: JSON.stringify(f) } : null);
  // How sure a stretch is as a whole: the line it hangs on, and the words
  const sureness = (p) => (!p.count ? 'quiet' : p.sure ?? p.count - p.about - p.guess ? '' : p.about ? 'about' : 'guess');
  const sureWords = (p) => (!p.count ? null : p.guess === p.count ? pill('', '?', p.count === 1 ? 'the date is a guess' : 'the dates are guesses') : p.guess ? pill('', '?', `${p.guess.toLocaleString()} by a guess`) : p.about === p.count ? pill('', '~', 'about then') : null);
  const thread = (...knots) => el('div', { class: 't-thread' }, knots);
  // One stretch of time: its name in the margin, and what happened beside it. part: { count, sure, about, guess, cls }
  function knot(title, href, part, ...life) {
    return el('section', { class: `plain t-knot ${part.cls ?? sureness(part)} ${title.length > 14 ? 't-long' : ''}` }, el('div', { class: 't-when' }, el('div', { class: 't-stay' }, el('h2', {}, href ? el('a', { href }, title) : title), part.count ? el('p', { class: 'muted small' }, many(part.count, 'item')) : null, sureWords(part))), el('div', { class: 't-life' }, life));
  }
  const gap = (words) => el('p', { class: 't-gap muted' }, words);

  // Pictures in rows, each in its own shape. high: about how high a row is
  function pictures(rows, { title, filters, high = 180, shas, date } = {}) {
    const visit = () => trail.keep({ title, shas: shas ? shas() : rows.map((i) => i.sha), filters: shas ? filters : undefined, sort: 'date', grow: !!shas && !!filters });
    return el('ul', { class: 't-pics' }, rows.map((i) => {
      const paper = i.type === 'document' || i.type === 'sound';
      const says = [i.title || (paper ? i.name : ''), date ? whenText(i) : ''].filter(Boolean);
      const t = tile(i, { visit, caption: () => [...says.map((w, n) => el('span', { class: n ? 'muted' : '' }, w)), i.stories ? el('span', { class: 'muted' }, `\u275D ${many(i.stories, 'story', 'stories')}`) : ''] });
      return shaped(t, i, high);
    }));
  }
  // All that fit the filters, a part at a time. found(total) is told how many there are
  function all(filters, { title, first: begin = 24, high, date, found } = {}) {
    const box = el('div', {}), end = el('div', { class: 'gridEnd' }), those = []; let turn = 0;
    const load = async (limit) => {
      const mine = ++turn, got = await ask('find/items', { filters: { pairs: false, ...filters }, sort: 'date', offset: those.length, limit }); if (mine !== turn) return;
      those.push(...got.items); if (got.items.length) box.append(pictures(got.items, { title, filters: { pairs: false, ...filters }, high, date, shas: () => those.map((i) => i.sha) }));
      if (found) found(got.total);
      end.replaceChildren(...(got.items.length && those.length < got.total ? [button(`Show ${Math.min(120, got.total - those.length)} more of ${got.total.toLocaleString()}`, () => load(120), 'small')] : []));
    };
    load(begin).catch((e) => banner(e.message));
    return el('div', {}, box, end);
  }

  // Faces side by side, each a link. p: { id, name, portrait, word }
  const faces = (people, says) => el('div', { class: 't-faces' }, people.map((p) => el('a', { class: 't-face', href: address('person', [p.id]), title: [p.name, yours(p), says && says(p)].filter(Boolean).join(', ') }, face(p, 'small'), el('span', { class: 'skip' }, p.name))));
  const shorter = (words, most) => (words.length > most ? `${words.slice(0, words.lastIndexOf(' ', most) > most / 2 ? words.lastIndexOf(' ', most) : most)}\u2026` : words);
  // An event: its name, when and where, who was there, and how its introduction begins
  function eventCard(e, { note = 260, cover } = {}) {
    return el('div', { class: 't-event' }, el('div', { class: 't-eventHead' }, el('div', { class: 'grow' }, el('h3', {}, link(e.name, 'thing', [e.id])),
      el('p', { class: 'muted small' }, [e.first ? e.when : 'no date yet', e.place ? [' \u00B7 ', link(e.place.name, 'thing', [e.place.id])] : '', e.count ? ` \u00B7 ${many(e.count, 'item')}` : ''])), e.faces && e.faces.length ? faces(e.faces, (p) => `in ${many(p.here, 'item')}`) : null),
    note && e.note ? el('p', { class: 'prose' }, shorter(e.note, note)) : null, cover && e.cover && e.cover.length ? pictures(e.cover, { title: e.name, high: cover }) : null);
  }
  const who = (p) => el('a', { class: 'chip', href: address('person', [p.id]) }, face(p, 'tiny'), el('span', {}, p.name));
  // "Petra Marsh was born, 3 May 1967", with her face
  const milestone = (m) => el('p', { class: `t-mile ${m.kind}` }, el('i', { 'aria-hidden': 'true' }, MOMENT[m.kind][0]), who(m.people[0]), m.people[1] ? [' and ', who(m.people[1])] : '', ` ${MOMENT[m.kind][1]} `, el('span', { class: 'muted small' }, m.when));
  // Many of them in one line for each kind. The page gets one more than it shows when there are more
  const milestones = (list, most = 4) => ['born', 'married', 'died'].map((kind) => {
    const those = list.filter((m) => m.kind === kind);
    return those.length ? el('p', { class: `t-mile ${kind}` }, el('i', { 'aria-hidden': 'true' }, MOMENT[kind][0]), el('span', { class: 't-kind' }, MOMENT[kind][2]), those.slice(0, most).map((m) => el('span', { class: 't-one' }, m.people.map(who), el('span', { class: 'muted small' }, m.when))), those.length > most ? el('span', { class: 'muted small' }, 'and more') : null) : null;
  });
  // What somebody told, beside the pictures: a page of the book, but small
  const story = (s, most = 340) => el('figure', { class: 't-story' }, el('a', { href: address('item', [s.sha]), 'aria-label': `Open ${s.item.title || s.item.name}` }, el('img', { src: pic.thumb(s.item), alt: '', loading: 'lazy' })),
    el('div', {}, el('blockquote', { class: 'prose' }, shorter(s.text, most), s.text.length > most || s.more ? [' ', link('Read on', 'item', [s.sha])] : ''), el('figcaption', { class: 'muted small' }, `${s.by || 'Somebody'} told this`, s.people.length ? [', with ', s.people.slice(0, 4).map((p, i) => [i ? ', ' : '', link(p.name, 'person', [p.id])])] : '')));

  // In place of the thread: a grid with tick boxes, to tag or make an event of. extra(g): more buttons for what is ticked
  function choosing(filters, { title, done, extra } = {}) {
    const f = { pairs: false, ...filters }, bar = chooseBar({ after: () => readRoute(true), extra: (g) => el('span', { class: 't-more' }, extra ? extra(g) : button('Make an event', () => newEvent(g.choice(), g.count, { filters: f })), button('Put in an album', () => albumDialog(g, f))) });
    const g = grid({ load: (offset, limit) => ask('find/items', { filters: f, sort: 'date', offset, limit }), filters: f, sort: 'date', title, pick: true, onpick: bar.show });
    return el('div', {}, el('div', { class: 'row' }, el('h2', {}, 'Choose photos'), el('span', { class: 'gap' }), button('Done choosing', done, 'small')), bar.node, g.node);
  }
  // An event from what was chosen: the name, and what is known already filled in
  async function newEvent(choice, count, { name = '', date = '', place: at, filters } = {}) {
    const id = await dialog('A new event', (close) => {
      const called = text('Name', name, { placeholder: 'Summer at the lake', autofocus: true }), when = text('When', date, { placeholder: 'summer 1978' }), note = el('textarea', { class: 'prose', rows: 3 }), place = chooseSome({ kind: 'place', label: 'Where was it?' });
      if (at) place.picked.push(at);
      if (!date && choice) ask('show/slides', { ...(choice.items ? { items: choice.items.slice(0, 5000) } : { filters: filters || choice.filters }), limit: 1 }).then((s) => { const row = (s.slides.find((x) => x.row) || {}).row; if (row && row.when && !when.value && row.date_status !== 'suggested') when.placeholder = `For example ${row.when}`; }).catch(() => {});
      return [count ? el('p', { class: 'muted' }, `With ${many(count, 'item')}.`) : null, field('Name', called), field('When', when, count ? 'Leave it empty: then its photos say when it was.' : DATES), field('Where', place.node), field('What happened', note, 'The introduction to its page.'),
        el('div', { class: 'row' }, button('Make the event', async () => {
          if (!called.value.trim()) throw new Error('Type a name first.'); place.check();
          const p = place.picked[0], got = await ask('event/new', { ...(choice || {}), name: called.value.trim(), date: when.value.trim() || undefined, note: note.value.trim() || undefined, place: p ? p.id || { name: p.name } : undefined });
          if (got.job) {      // very many: the event is there when the job is done
            close(); const j = await follow(got); if (!j || j.state !== 'done') return;
            undoNotice(`New event: ${called.value.trim()}`, j.result.batch, () => go('events')); go('event', [got.id]); return;
          }
          close(got.id); undoNotice(`New event: ${called.value.trim()}`, got.batch, () => go('events'));
        }, 'change'), button('Cancel', () => close()))];
    });
    if (id) { live.look(); go('event', [id]); }
    return id;
  }
  const play = (words, filters, cls = 'go') => el('a', { class: cls, href: address('show', [], { f: JSON.stringify(filters || {}) }) }, `\u25B6 ${words}`);
  // The home of an item in the chronicle, from its date: "1978-07-14T10:00" 1978-07-14, "summer 1978" 1978. Nothing for a stretch of years
  const homeOf = (i) => { const d = (i.date || '').replace(/[~?%]/g, ''), m = /^(\d{4}-(?:0\d|1[0-2])(?:-\d\d)?|\d{4}|\d{3}X)/.exec(d); return m && !d.includes('/') ? m[1] : ''; };
  // Filters from the address, with a chip for each and one to see everything again
  async function narrowed(mine, again) {
    let f = {}; try { f = JSON.parse(mine.query.f || '{}') || {}; } catch (e) { /* not ours */ }
    if (!Object.keys(f).length) return { f, chips: null, name: '' };
    const chips = await filterChips(f).catch(() => []), person = f.people && f.people.length === 1 && Object.keys(f).length === 1 ? chips[0] && chips[0][0] : '';
    return { f, name: person || '', chips: el('p', { class: 'chips' }, el('span', { class: 'muted' }, 'Only: '), chips.map(([w]) => el('span', { class: 'chip pad' }, w)), el('a', { class: 'small', href: again }, 'The whole chronicle')) };
  }
  return { thread, knot, gap, pictures, all, faces, eventCard, milestone, milestones, story, shorter, choosing, newEvent, play, homeOf, narrowed, quoted };
})();

(() => {
  const tens = (at) => `${at.slice(0, 3)}0s`, under = (home, at) => home === at || home.startsWith(`${at}-`) || (at.endsWith('X') && home.slice(0, 3) === at.slice(0, 3));
  const newest = () => prefs.get('timeOrder', 'new') !== 'old';
  const order = () => seg('Order of time', [['new', 'Newest first'], ['old', 'Oldest first']], newest() ? 'new' : 'old', (v) => { prefs.set('timeOrder', v); readRoute(true); });
  // The empty stretch between two parts, whichever way time runs
  const between = (last, n, s = '') => { if (last === null) return null; const a = Math.min(last, n) + 1, b = Math.max(last, n) - 1; return b < a ? null : s ? nothingFrom(`${a}0`, `${b}0`, s) : nothingFrom(a, b); };
  async function myTimeline() {
    if (!live.now.me) await whoDialog(false);
    if (live.now.me) go('person', [live.now.me.id]); else if (live.now.by) banner('KinFolio knows your name, but not who you are in the family tree. Choose yourself under Who are you, at the top right.');
  }
  const upper = (w) => w[0].toUpperCase() + w.slice(1), nothingFrom = (a, b, s = '') => chron.gap(a === b ? `Nothing from ${s ? 'the ' : ''}${a}${s} yet` : `Nothing from ${s ? 'the ' : ''}${a}${s} to ${s ? 'the ' : ''}${b}${s} yet`);

  page('chronicle', { title: 'Chronicle', ruler: true, async draw(host, mine) {
    await live.ready();
    const { f, chips, name } = await chron.narrowed(mine, address('chronicle')), q = chron.quoted(f);
    ruler.filter(f);
    const [t, told] = await Promise.all([ask('time/page', { filters: f, newest: newest() }), ask('time/stories', { filters: f, each: 3 })]); if (mine.gone) return;
    if (!t.total && !t.milestones.length && !t.events.length && !chips) {
      host.append(head('The family chronicle'), nothing('Every family has a story. Add photos, videos and papers, and it is told here in the order of time: decades, years and days, with the people and what they remember.', link('Add the first photos', 'add', [], null, 'go')));
      return;
    }
    const full = t.parts.filter((p) => p.count).sort((a, b) => (a.at < b.at ? -1 : 1)), stretch = full.length ? `, from the ${full[0].title} to the ${full.at(-1).title}` : '';
    const used = new Set(), quote = (at) => { const s = told.stories.find((x) => under(x.home, at) && !used.has(x.sha)); if (s) used.add(s.sha); return s ? chron.story(s, 240) : null; };
    let last = null;
    const shelves = () => t.shelves.map((s) => chron.knot(upper(s.title), null, s, s.count > s.cover.length ? chron.all({ ...f, home: s.home }, { title: s.title, first: 6 }) : chron.pictures(s.cover, { title: s.title })));
    host.append(head(name ? `The chronicle of ${name}` : 'The family chronicle', `${many(t.total, 'item')}${stretch}`, t.total ? chron.play('Play it all', f) : null, name ? null : button('My timeline', myTimeline)), chips || '', el('div', { class: 'row tight' }, order()),
      chron.thread(
        newest() ? null : shelves(),
        t.parts.map((p) => {
          const ten = +p.at.slice(0, 3), empty = between(last, ten, 's'), events = p.events.map((id) => t.events.find((e) => e.id === id)).filter(Boolean).slice(0, 3); last = ten;
          return [empty, chron.knot(p.title, address('time', [p.at], q), p, events.map((e) => chron.eventCard(e, { note: 200 })), p.events.length > 3 ? el('p', { class: 'small' }, link(`and ${many(p.events.length - events.length, 'more event')}`, 'time', [p.at], q)) : null,
            p.cover.length ? chron.pictures(p.cover, { title: p.title, high: 200 }) : null, quote(p.at), chron.milestones(t.milestones.filter((m) => under(m.home, p.at))), p.count > p.cover.length ? el('p', {}, link(`More of the ${p.title}`, 'time', [p.at], q)) : null)];
        }),
        newest() ? shelves() : null,
        t.undated ? chron.knot('No date', q ? null : address('dating'), { count: t.undated, cls: 'quiet' }, el('p', { class: 'prose' }, 'When were these? Somebody in the family may know.'), el('p', { class: 'row' }, link('Date these photos', 'dating', [], null, 'go')), chron.all({ ...f, home: 'undated' }, { title: 'No date', first: 6, high: 130 })) : null),
      !t.total ? el('p', { class: 'empty' }, 'No photos yet.') : '');
  } });

  page('time', { title: 'Chronicle', place: 'chronicle', ruler: true, async draw(host, mine) {
    await live.ready();
    const at = mine.parts[0] || '', maybe = at.startsWith('?'), { f, chips, name } = await chron.narrowed(mine, address('time', [at])), q = chron.quoted(f), here = { ...f, home: at };
    if (!at) { go('chronicle'); return; }
    ruler.filter(f); ruler.at(at.replace('?', ''));
    if (maybe) { await couldBe(host, mine, at.slice(1), f, q); return; }
    const [t, told] = await Promise.all([ask('time/page', { at, filters: f, newest: newest() }), ask('time/stories', at.length > 4 ? { filters: here, limit: 200 } : { filters: here, each: 2 })]); if (mine.gone) return;
    const title = t.level === 'decade' ? `The ${tens(at)}` : t.title, year = at.slice(0, 4), some = t.level === 'decade' || t.level === 'year'; heading(title);
    const to = (x) => address('time', [x], q), above = [el('a', { href: address('chronicle', [], q) }, name || 'Chronicle')];
    if (t.level !== 'decade') above.push(el('a', { href: to(`${at.slice(0, 3)}X`) }, tens(at)));
    if (t.level === 'month' || t.level === 'day') above.push(el('a', { href: to(year) }, year));
    if (t.level === 'day') above.push(el('a', { href: to(at.slice(0, 7)) }, t.title.replace(/^\d+ /, '').replace(` ${year}`, '')));
    const step = (x, words, key) => (x ? el('a', { class: 'small', href: to(x), 'aria-keyshortcuts': key }, words) : el('span', { class: 'muted small t-none' }, words));
    // What was told stands beside its pictures: a few on a decade or year, all of it on a month or day
    const stories = (which, all_) => { const those = told.stories.filter(which), most = some ? 2 : 200, more = (all_ ?? those.length) - Math.min(most, those.length); return [those.slice(0, most).map((s) => chron.story(s)), more > 0 ? el('p', { class: 'muted small' }, `${many(more, 'more story', 'more stories')} with the pictures`) : null]; };
    const loose = [...t.events.filter((x) => x.home === at).map((e) => chron.eventCard(e)), ...t.milestones.filter((x) => x.home === at).map(chron.milestone)];
    const shelf = t.shelves.find((s) => s.title === t.title);      // what is known to be of this year or month and no better stands together, photos and events
    let last = null; const swap = el('div', {});
    const thread = () => {
      last = null;
      const unsure = loose.length && !shelf ? chron.knot(t.level === 'day' ? 'This day' : `Some time in ${t.level === 'decade' ? `the ${tens(at)}` : t.title}`, null, { cls: 'quiet' }, loose) : null, late = newest() && t.level !== 'day';
      return chron.thread(
        late ? null : unsure,
        t.level === 'day' && t.total ? chron.knot('Pictures', null, { count: t.total, cls: '' }, stories(() => true), chron.all(here, { title, high: 220 })) : null,
        t.parts.map((p) => {
          const n = +p.at.slice(-4), gap = t.level === 'decade' ? between(last, n) : null; last = n;
          const events = t.events.filter((e) => under(e.home, p.at)), more = p.events.length - events.length;
          return [gap, chron.knot(t.level === 'decade' ? p.title : p.title.replace(` ${year}`, ''), to(p.at), p, events.map((e) => chron.eventCard(e)), more > 0 ? el('p', { class: 'small' }, el('a', { href: to(p.at) }, `and ${many(more, 'more event')}`)) : null,
            t.milestones.filter((m) => under(m.home, p.at)).map(chron.milestone), stories((s) => under(s.home, p.at), told.counts && told.counts[p.at]),
            !p.count ? null : t.level === 'month' ? chron.all({ ...f, home: p.at }, { title: p.title }) : chron.pictures(p.cover, { title: p.title, high: t.level === 'year' ? 210 : 180 }),
            t.level !== 'month' && p.count > p.cover.length ? el('p', {}, el('a', { href: to(p.at) }, `All ${p.count.toLocaleString()} of ${p.title}`)) : null)];
        }),
        late ? unsure : null,
        t.shelves.map((s) => chron.knot(`Some time in ${t.level === 'decade' ? `the ${s.title}`.replace(/^the (?!\d{3}0s)/, '') : s.title}`, null, s, s === shelf ? loose : null, stories((x) => x.home === at && (x.item.when || '').replace(/^(perhaps |about )+/, '') === s.title), chron.all({ ...f, home: s.home }, { title: s.title }))));
    };
    const back = () => swap.replaceChildren(thread());
    back();
    host.append(up(...above),
      head(title, [t.total ? many(t.total, 'item') : 'No photos yet', name ? `the chronicle of ${name}` : ''].filter(Boolean).join(' \u00B7 '), el('nav', { class: 't-steps', 'aria-label': 'Earlier and later' }, step(t.before, '\u2190 Earlier', 'ArrowLeft'), step(t.after, 'Later \u2192', 'ArrowRight'))), name ? el('p', {}, el('a', { class: 'small', href: address('time', [at]) }, 'The whole family')) : chips || '',
      t.people.length || t.places.length ? el('div', { class: 't-there' }, t.people.length ? chron.faces(t.people, (p) => `in ${many(p.here, 'item')}`) : null, t.places.length ? el('p', {}, el('span', { class: 'muted' }, 'At '), t.places.slice(0, 6).map((p, i) => [i ? ', ' : '', link(p.name, 'thing', [p.id])])) : null) : '',
      t.total ? el('div', { class: 'row' }, chron.play(`Play ${t.level === 'decade' ? 'these years' : `this ${t.level}`}`, here), button('Make an event of these', () => chron.newEvent({ filters: here, without: [] }, t.total, { filters: here })), button('Choose photos', () => swap.replaceChildren(chron.choosing(here, { title, done: back }))), t.level === 'day' ? null : order()) : '',
      swap, !t.total && !t.milestones.length && !t.events.length ? el('p', { class: 'empty' }, `Nothing is known from ${title.replace('The', 'the')} yet. `, link('Add something', 'add')) : '',
      t.maybe ? el('p', { class: 't-maybe' }, pill('', '~', ''), el('a', { href: to(`?${at}`) }, `${many(t.maybe, 'more item')} could be from ${title.replace('The', 'the')} too`)) : '');
    return keys((e) => { const x = { ArrowLeft: t.before, ArrowRight: t.after }[e.key]; if (x && !(e.target.closest && e.target.closest('#ruler'))) { e.preventDefault(); location.hash = to(x); } });
  } });

  // What could be from this time too: known no better than "the 1960s", or "before 1980"
  async function couldBe(host, mine, at, f, q) {
    const t = await ask('time/page', { at, filters: f }); if (mine.gone) return;
    const title = t.level === 'decade' ? `the ${tens(at)}` : t.title, here = { ...f, home: `?${at}` }, swap = el('div', {}), back = () => swap.replaceChildren(chron.all(here, { title: `Perhaps ${title}`, date: true, first: 60 })); back(); heading(`Perhaps ${title}`);
    host.append(up(link('Chronicle', 'chronicle', [], q), el('a', { href: address('time', [at], q) }, upper(title))), head(`Perhaps ${title}`, `${many(t.maybe, 'item')} of a wider time that has ${title} in it. When you know more, say so.`, t.maybe ? button('Choose photos', () => swap.replaceChildren(chron.choosing(here, { title, done: back }))) : null), swap);
  }
})();
