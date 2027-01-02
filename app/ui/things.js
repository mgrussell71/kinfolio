// What places, events and albums share: making one, correcting one, and the page of one place or album with its photos.
//   const id = await newThing('event', null, { date: '1978-07' })      a new one; undefined when it was cancelled. where: a spot { lat, lon, radius }
//   await correctThing(t)                         t: what thing/get answers. It draws the page again when something changed
//   return thingOne(host, mine, { above, rack })  a whole page: one place or album, mine.parts[0]. above(t): a node over its photos, with .off when something has to end. rack: the keys 1 to 9
'use strict';
const { newThing, correctThing, thingOne } = (() => {
  const TITLE = { place: 'Places', group: 'Albums' }, PLURAL = { place: 'places', group: 'groups' };

  // The address of a place, and under it where that is. Nothing goes to the internet before Find on map is pressed.
  function whereIs(t, { lat: la = '', lon: lo = '', radius: ra = 300 } = {}) {
    const address_ = text('Address', t.address || '', { placeholder: '12 Main Street, Springfield, Ohio' }), lat = text('North', la), lon = text('East', lo), radius = el('input', { type: 'number', min: 10, value: ra, 'aria-label': 'Radius in metres' }), says = el('div', { role: 'status' });
    const take = (m) => { lat.value = m.lat; lon.value = m.lon; more.open = true; says.replaceChildren(pill('ok', '\u2713', 'found'), ` ${m.address}. Press Save to keep it.`); };
    const find = button('Find on map', async () => {
      if (!address_.value.trim()) { address_.focus(); throw new Error('Type the address first.'); }
      says.replaceChildren('Looking it up'); let got; try { got = await ask('places/lookup', { address: address_.value.trim() }); } catch (e) { says.replaceChildren(); throw e; }
      if (got.found.length === 1) take(got.found[0]);
      else if (got.found.length) says.replaceChildren(el('p', {}, 'Which one is it?'), el('div', { class: 'row tight' }, got.found.map((m) => button(m.address, () => take(m), 'small'))));
      else says.replaceChildren('Not found. The street may have another name now, or the address is outside the United States. Keep the address anyway, and put the place on the map by hand.');
    }, 'small');
    const more = el('details', { open: String(la) !== '' }, el('summary', {}, 'Position on the map'), el('div', { class: 'two' }, field('North', lat), field('East', lon)), field('Radius in metres', radius, 'Photos taken this near belong to it. Leave the position empty when you don\u2019t know it.'));
    return { address: address_, lat, lon, radius, nodes: [field('Address', address_), el('div', { class: 'row tight' }, find, el('span', { class: 'hint' }, 'Uses the internet: sends only this address to the US Census Bureau. For addresses in the United States.')), says, more] };
  }

  // A new place, event or album. where: a spot on the map that has no name yet
  function newThing(kind, where, given = {}) {
    return dialog(where ? 'What is this place called?' : `A new ${THING[kind][0]}`, (close) => {
      const name = text('Name', given.name || ''), date = text('Date', given.date || '', { placeholder: 'summer 1987' }), note = text('Note'), at = whereIs(given, where ? { ...where, radius: Math.max(100, Math.round(where.radius)) } : {}), { lat, lon, radius } = at, place = kind === 'event' ? chooseSome({ kind: 'place', label: 'Where was it?' }) : null;
      return [field('Name', name), kind === 'event' ? [field('Date', date, DATES), field('Place', place.node)] : null, kind === 'place' ? at.nodes : null, field('Note', note),
        el('div', { class: 'row' }, button('Save', async () => {
          if (!name.value.trim()) throw new Error('Type a name first.'); if (place) place.check();
          const what = { kind, name: name.value.trim(), note: note.value.trim() || undefined };
          if (kind === 'event') { what.date = date.value.trim() || undefined; if (place.picked[0]) what.place = await made(place.picked[0]); }
          if (kind === 'place') what.address = at.address.value.trim() || undefined;
          if (kind === 'place' && String(lat.value).trim()) Object.assign(what, { lat: Number(lat.value), lon: Number(lon.value), radius: Number(radius.value) || 300 });
          const { id } = await ask('thing/new', what); close(id); live.look();
        }, 'change'), button('Cancel', () => close()))];
    });
  }

  async function correctThing(t) {
    const kind = t.kind, name = text('Name', t.name), note = el('textarea', { class: 'prose', rows: 2 }, t.note ? t.note.value || t.note : ''), date = text('Date', t.date ? t.date.when || t.date.value : ''), p = t.position || {}, at = whereIs(t, { lat: p.lat ?? '', lon: p.lon ?? '', radius: p.radius || 300 }), { lat, lon, radius } = at, also = [...(t.also || [])], names = el('div', { class: 'chips' }), another = text('Another name'), where = kind === 'event' ? chooseSome({ kind: 'place', label: 'Where was it?' }) : null; let changed = false;
    if (where && t.place) { where.node.prepend(el('p', {}, 'Now: ', el('b', {}, t.place.name))); }
    const drawNames = () => names.replaceChildren(...also.map((n) => el('span', { class: 'chip' }, n, button('\u2715', async () => { also.splice(0, 99, ...(await ask('thing/also', { id: t.id, name: n, no: true })).also); changed = true; drawNames(); }, 'quiet small', { 'aria-label': `Take off ${n}` })))); drawNames();
    await dialog(`Correct ${t.name}`, (close) => [field('Name', name), field('Other names', el('div', {}, names, el('div', { class: 'row' }, another, button('Add this name', async () => { if (another.value.trim()) { also.splice(0, 99, ...(await ask('thing/also', { id: t.id, name: another.value.trim() })).also); another.value = ''; changed = true; drawNames(); } })))),
      kind === 'event' ? [field('Date', date, DATES), field('Place', where.node)] : null, kind === 'place' ? at.nodes : null, field('Note', note),
      el('div', { class: 'row' }, button('Save', async () => {
        if (where) where.check();
        const say = async (k, value) => { await ask('thing/say', { id: t.id, kind: k, value, replace: true }); changed = true; };
        if (name.value.trim() !== t.name) await say('name', name.value.trim()); if (note.value !== note.defaultValue) await say('note', note.value.trim()); if (kind === 'event' && date.value !== date.defaultValue) await say('date', date.value.trim());
        if (kind === 'event' && where.picked[0]) await say('place', await made(where.picked[0]));
        if (kind === 'place' && at.address.value.trim() !== (t.address || '')) await say('address', at.address.value.trim());
        if (kind === 'place' && (lat.value !== lat.defaultValue || lon.value !== lon.defaultValue || radius.value !== radius.defaultValue)) await say('position', String(lat.value).trim() ? { lat: Number(lat.value), lon: Number(lon.value), radius: Number(radius.value) || 300 } : null);
        close();
      }, 'change'), button('Cancel', () => close())),
      el('details', {}, el('summary', {}, `The same ${THING[kind][0]} is there twice`), el('p', { class: 'hint' }, `Choose the other one. "${t.name}" is the name that stays.`), picker({ kinds: [kind], label: 'The other one', async onpick(it) { if (it.id === t.id) throw new Error('Choose another one.'); if (await sure(`${it.name} is the same as ${t.name}?`, 'Everything of both is together from now on.', 'Join them')) { const { batch } = await ask('thing/join', { extra: it.id, keep: t.id }); changed = true; close(); undoNotice(`${it.name} and ${t.name} are one ${THING[kind][0]} now`, batch); } } }).node),
      el('details', {}, el('summary', {}, `Remove this ${THING[kind][0]}`), el('p', { class: 'hint' }, 'The photos stay.'), button(`Remove ${t.name}`, async () => { await ask('thing/remove', { id: t.id }); changed = false; close(); go('things', [kind]); clearTimeout(noticeEnds); $('notice').replaceChildren(pill('ok', '\u2713', `${t.name} was removed`), button('Bring back', async () => { await ask('thing/back', { id: t.id }); show('notice', false); go('thing', [t.id]); }, 'undo small'), button('Close', () => show('notice', false), 'quiet small')); show('notice', true); }, 'danger'))], 'wideBox');
    if (changed) { live.look(); readRoute(true); }
  }

  // One place or album
  async function thingOne(host, mine, { above, rack: withRack } = {}) {
      await live.ready();
      const t = await ask('thing/get', { id: mine.parts[0] }), over = above ? await above(t) : ''; if (mine.gone) { if (over && over.off) over.off(); return undefined; }
      heading(t.name); NAMES.set(t.id, t.name);
      const year = mine.query.year ? Number(mine.query.year) : null, base = t.rule ? { pairs: false, ...t.rule } : { [PLURAL[t.kind]]: [t.id], ...(t.kind === 'place' ? { pairs: false } : {}) }, filters = year ? { ...base, years: [year, year] } : base, after = () => readRoute(true); let rack = null;
      const bar = chooseBar({ after, extra: t.rule ? null : (g) => button(`Take out of ${t.name}`, async () => { await applyMany(g.choice(), [{ kind: t.kind, key: t.id, no: true }], { label: `Not ${t.name}`, after }); after(); }) });
      const g = grid({ load: (offset, limit) => ask('find/items', { filters, sort: 'date', offset, limit }), filters, sort: 'date', title: t.name, pick: true, onpick(x) { bar.show(x); if (rack) rack.at(); }, onload: (items) => rack && rack.look(items), onat: () => rack && rack.at(), heads: (i) => i.year || 'No date', empty: nothing(`Nothing is tagged with ${t.name} yet.`, link('Photos and Papers', 'find', [], null, 'go')) });
      rack = withRack ? rackBar({ grid: g, after: async (those) => { if (mine.gone) return; g.tagged(null, those); await g.again(those); const { total } = await ask('find/items', { filters, limit: 1 }); if (!mine.gone) g.tagged(total, []); } }) : null;
      const most = Math.max(1, ...(t.years || []).map((y) => y.count)), rule = el('p', { class: 'chips' }), note = t.note && (t.note.value || t.note);
      const happened = el('div', { class: 't-who' }); if (t.kind === 'place' && t.events && t.events.length) ask('event/list', { place: t.id, limit: 6 }).then(({ events, total }) => { if (events.length) happened.append(el('h2', {}, 'What happened here'), ...events.map((e) => chron.eventCard(e)), total > events.length ? link(`All ${total}`, 'events', [], { place: t.id }) : ''); }).catch((e) => banner(e.message));
      if (t.rule) filterChips(t.rule).then((c) => rule.append(el('span', { class: 'muted' }, 'Fills itself with: '), ...c.map(([w]) => el('span', { class: 'chip pad' }, w))));
      host.append(up(link(TITLE[t.kind], 'things', [t.kind])), head(t.name, [t.also && t.also.length ? `also ${t.also.join(', ')}` : '', many(t.count, 'item')].filter(Boolean).join(' \u00B7 '), t.count ? chron.play('Play it', filters) : '', link('Narrow these further', 'find', [], { f: JSON.stringify(base) }, 'go'), button('Correct', () => correctThing(t))),
        t.address ? el('p', {}, t.address) : '', note ? el('p', { class: 'prose' }, note) : '', over, rule,
        t.people && t.people.length ? el('section', { class: 'plain t-who' }, el('h2', {}, t.kind === 'place' ? 'Who was here most' : 'Who is in it'), el('div', { class: 'kinFaces' }, t.people.slice(0, 14).map((p) => el('a', { class: 'kinFace', href: address('person', [p.id]) }, face(p), el('b', { class: 'name' }, p.name), el('span', { class: 'small muted' }, [yours(p), many(p.here, 'time')].filter(Boolean).join(', ')))))) : '',
        t.kind === 'place' ? happened : '',
        t.years && t.years.length > 1 ? el('nav', { class: 'yearLine', 'aria-label': 'Years' }, link('All years', 'thing', [t.id], null, 'yearAll'), t.years.map((y) => { const i = el('i', { 'aria-hidden': 'true' }); i.style.height = `${8 + 34 * Math.sqrt(y.count / most)}px`; return el('a', { href: address('thing', [t.id], { year: y.year }), 'aria-current': y.year === year ? 'page' : null, 'aria-label': `${y.year}: ${many(y.count, 'item')}` }, i, el('span', {}, y.year)); })) : '', el('div', { class: 'f-tools' }, bar.node, rack ? rack.node : ''), g.node);
      return () => { if (rack) rack.off(); if (over && over.off) over.off(); };
  }
  return { newThing, correctThing, thingOne };
})();
