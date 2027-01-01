// Events by time, and one event as a page of the chronicle. #events, #events?words=&person=&place=, #event/<id>
'use strict';
(() => {
  page('events', { title: 'Events', ruler: true, async draw(host, mine) {
    await live.ready();
    const { words = '', person = '', place = '' } = mine.query, any = words || person || place, to = (change) => go('events', [], { words, person, place, ...change });
    if (person || place) ruler.filter({ ...(person ? { people: [person] } : {}), ...(place ? { places: [place] } : {}) });
    const chips = any && (person || place) ? await filterChips({ ...(person ? { people: [person] } : {}), ...(place ? { places: [place] } : {}) }).catch(() => []) : [];
    const find = text('Find an event', words, { type: 'search', placeholder: 'A name, a word or a year' }); find.addEventListener('keydown', (e) => { if (e.key === 'Enter') to({ words: find.value.trim() }); });
    const chip = (says, off) => el('span', { class: 'chip pad' }, says, button('\u2715', off, 'quiet small', { 'aria-label': `Not only: ${says}` })), body = el('div', {}), end = el('div', { class: 'gridEnd' }); let n = 0, year = null;
    const said = chips.map(([w]) => w);
    host.append(head('Events', 'Weddings, holidays, birthdays, ordinary Sundays: what the family remembers together.', button('New event', async () => { const id = await newThing('event'); if (id) go('event', [id]); })),
      el('div', { class: 'filterBar' }, find, person ? chip(said.shift() || 'This person', () => to({ person: '' })) : el('div', { class: 'narrow' }, picker({ kinds: ['person'], label: 'With whom', onpick: (it) => to({ person: it.id }) }).node),
        place ? chip(said.shift() || 'This place', () => to({ place: '' })) : el('div', { class: 'narrow' }, picker({ kinds: ['place'], label: 'Where', onpick: (it) => to({ place: it.id }) }).node)), body, end);
    const more = async () => {
      const got = await ask('event/list', { words, person: person || undefined, place: place || undefined, limit: 60, offset: n }); if (mine.gone) return; n += got.events.length;
      const those = []; for (const e of got.events) { const its = e.first ? String(Math.floor(e.first / 10000)).padStart(4, '0') : 'No time yet'; if (its !== year) { year = its; those.push([its, []]); } if (!those.length) those.push(['', []]); those.at(-1)[1].push(e); }
      if (got.events.length) body.append(chron.thread(those.map(([its, events]) => chron.knot(its, /^\d/.test(its) ? address('time', [its]) : null, { cls: !events[0].first ? 'quiet' : events.every((e) => !e.own_date || /[~?%]/.test(e.date || '')) ? 'about' : '' }, events.map((e) => chron.eventCard(e, { cover: 130 }))))));
      end.replaceChildren(...(n < got.total ? [button(`Show more of ${got.total.toLocaleString()}`, more, 'quiet')] : !n ? [any ? nothing('No event fits this.', link('All events', 'events', [], null, 'small')) : nothing('No events yet. An event is a wedding, a summer, a birthday: it gathers its photos, papers and stories on one page.')] : []));
    };
    await more();
    if (any || mine.gone) return;
    const offers = await ask('groups/offers', { kinds: ['event'], limit: 12 }).catch(() => ({ groups: [] })); if (mine.gone || !offers.groups.length) return;
    host.append(el('section', { class: 'plain t-likely' }, el('h2', {}, 'Probably events too'), el('p', { class: 'muted' }, 'Photos taken on days in a row. Give the real ones a name.'), el('div', { class: 'offers' }, offers.groups.map((g) => el('div', { class: 'offer' },
      el('div', { class: 'stack' }, g.cover.slice(0, 4).map((i) => el('img', { src: pic.thumb(i), alt: '', loading: 'lazy' }))), el('b', { class: 'name' }, link(g.title, 'groups', [g.key])), el('span', { class: 'muted small' }, [g.when && g.when !== g.title ? g.when : '', many(g.count, 'item')].filter(Boolean).join(' \u00B7 ')),
      el('p', {}, button('Name this event', async () => { const { items } = await ask('groups/items', { key: g.key }); await chron.newEvent({ items }, items.length); }, 'small')))))));
  } });

  page('event', { title: 'An event', place: 'events', ruler: true, async draw(host, mine) {
    await live.ready();
    const id = mine.parts[0], x = await ask('event/get', { id }); if (mine.gone) return;
    const e = x.event, f = { events: [id] }, year = e.first ? String(Math.floor(e.first / 10000)).padStart(4, '0') : '', swap = el('div', {}), after = () => readRoute(true);
    heading(e.name); NAMES.set(e.id, e.name);
    ruler.at(/^\d{3}[\dX]/.test(e.home) ? e.home : ''); if (e.first) ruler.shade([{ first: e.first, last: e.last, words: e.name }]);
    const beside = (one, words, cls) => (one ? el('a', { class: `t-beside ${cls}`, href: address('event', [one.id]) }, el('span', { class: 'muted small' }, words), el('b', { class: 'name' }, one.name), el('span', { class: 'muted small' }, one.when)) : el('span', {}));
    const correct = button('Correct', async () => { await correctThing(await ask('thing/get', { id })); }), known = x.days.map((d) => d.home);
    const back = () => swap.replaceChildren(chron.thread(
      x.milestones.length ? chron.knot('The family', null, { cls: 'quiet' }, x.milestones.map(chron.milestone)) : null,
      x.days.map((d) => { const whole = /^\d{4}-\d\d-\d\d$/.test(d.home), at = whole ? d.home : chron.homeOf({ date: d.home.startsWith('span') ? '' : d.home });
        return chron.knot(whole ? d.title.replace(` ${d.home.slice(0, 4)}`, '') : d.title, at ? address('time', [at]) : null, { count: d.count, cls: whole ? '' : d.home === 'undated' ? 'quiet' : 'about' }, x.stories.filter((s) => s.day === d.home).map((s) => chron.story(s, 700)), chron.all({ ...f, home: d.home }, { title: e.name })); })));
    const choose = () => swap.replaceChildren(chron.choosing(f, { title: e.name, done: back, extra: (g) => button(`Take out of ${chron.shorter(e.name, 30)}`, async () => { await applyMany(g.choice(), [{ kind: 'event', key: id, no: true }], { label: `Not ${e.name}`, after }); after(); }) }));
    back();
    host.append(up(link('Events', 'events'), year && link(year, 'time', [year])),
      head(e.name, null, e.count ? chron.play('Play it', f) : null, e.count ? button('Choose photos', choose) : null, correct),
      el('p', { class: 'lead' }, e.first ? (chron.homeOf(e) ? link(e.when, 'time', [chron.homeOf(e)]) : e.when) : el('span', { class: 'muted' }, 'Nobody has said yet when it was'), e.place ? [', at ', link(e.place.name, 'thing', [e.place.id])] : '', el('span', { class: 'muted' }, ` \u00B7 ${many(e.count, 'item')}`), !e.own_date && e.first ? [' ', pill('', '~', 'its time comes from its photos')] : ''),
      e.note ? el('p', { class: 'prose t-intro' }, e.note) : el('p', { class: 'row' }, button('Tell what happened', async () => {
        const said = await dialog(`What happened at ${e.name}?`, (close) => { const box = el('textarea', { class: 'prose', rows: 7, 'aria-label': 'What happened', autofocus: true }); return [box, el('p', { class: 'hint' }, 'It becomes the introduction to this page.'), el('div', { class: 'row' }, button('Save', () => { if (!box.value.trim()) throw new Error('Write a few words first.'); close(box.value.trim()); }, 'change'), button('Cancel', () => close()))]; });
        if (said) { await ask('thing/say', { id, kind: 'note', value: said, replace: true }); live.look(); after(); }
      }, 'small')),
      x.people.length ? el('section', { class: 'plain t-who' }, el('h2', {}, 'Who was there'), el('div', { class: 'kinFaces' }, x.people.slice(0, 16).map((p) => el('a', { class: 'kinFace', href: address('person', [p.id]) }, face(p), el('span', { class: 'name' }, p.name), el('span', { class: 'muted small' }, yours(p) || many(p.here, 'photo')))), x.people.length > 16 ? el('span', { class: 'muted' }, `and ${many(x.people.length - 16, 'more', 'more')}`) : null)) : '',
      swap, e.count ? '' : nothing('No photos yet. Tick them in Photos and papers, press "Tag these" and give this event.', link('Find its photos', 'find', [], year ? { f: JSON.stringify({ years: [+year, +year] }) } : null, 'go')),
      x.stories.some((s) => !known.includes(s.day)) ? el('div', {}, x.stories.filter((s) => !known.includes(s.day)).map((s) => chron.story(s, 700))) : '',
      x.papers.length ? el('section', { class: 'plain' }, el('h2', {}, 'Letters and papers'), chron.pictures(x.papers, { title: e.name, high: 170 })) : '');
    if (e.first && e.last - e.first < 20000) {      // the same days, without an event
      const day = (d) => { const s = String(d).padStart(8, '0'); return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}`; }, near = { from: day(e.first), to: day(e.last), missing: ['event'], pairs: false };
      const { total } = await ask('find/items', { filters: near, limit: 1 }).catch(() => ({ total: 0 })); if (mine.gone) return;
      if (total) {
        const inside = el('div', {}), box = el('details', { ontoggle: () => { if (!box.open || inside.childElementCount) return;
          const bar = chooseBar({ after, extra: (g) => button(`They belong to ${chron.shorter(e.name, 30)}`, async () => { await applyMany(g.choice(), [{ kind: 'event', key: id, value: true }], { label: e.name, after }); after(); }, 'change') });
          const g = grid({ load: (offset, limit) => ask('find/items', { filters: near, sort: 'date', offset, limit }), filters: near, sort: 'date', title: e.name, pick: true, onpick: bar.show }); inside.append(bar.node, g.node); } }, el('summary', {}, `${many(total, 'more item')} from this time ${total === 1 ? 'has' : 'have'} no event. ${total === 1 ? 'Does it' : 'Do they'} belong here?`), inside);
        host.append(box);
      }
    }
    if (x.before || x.after) host.append(el('nav', { class: 't-besides', 'aria-label': 'The events before and after' }, beside(x.before, '\u2190 Before it', ''), beside(x.after, 'After it \u2192', 'after')));
  } });
})();
