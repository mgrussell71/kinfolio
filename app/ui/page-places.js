// Places on the map, and the same places in a list. #places, #places?words=<name>, #place/<id>
'use strict';
const { placeAtlas, placeIt } = (() => {
  const says = (lat, lon) => `${Math.abs(lat).toFixed(4)}\u00B0 ${lat < 0 ? 'south' : 'north'}, ${Math.abs(lon).toFixed(4)}\u00B0 ${lon < 0 ? 'west' : 'east'}`, years = (p) => (p.first ? (p.first === p.last ? String(p.first) : `${p.first} to ${p.last}`) : ''), long = (m) => (m >= 1500 ? `${Math.round(m / 1000).toLocaleString()} km` : `${Math.round(m).toLocaleString()} m`);
  const apart = (a, b) => { const r = Math.PI / 180, h = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2; return 12742000 * Math.asin(Math.min(1, Math.sqrt(h))); };
  const plain = (all) => (all.outlines ? null : el('p', { class: 'hint' }, 'The map shows where the places lie, without coasts and borders: that part is not on this drive. ', all.offered ? link('Get the map outlines', 'settings', ['parts']) : null));

  // Its undo is saying again what was there before
  async function position(id, name, value, was) {
    const say = async (v) => { const done = await ask('thing/say', { id, kind: 'position', value: v, replace: true }); if (done.job) await follow(done); live.look(); };
    await say(value); undoNotice(value ? `${name} has its place on the map` : `${name} has no position any more`); clearTimeout(noticeEnds);
    $('notice').insertBefore(button('Undo', async () => { await say(was || null); show('notice', false); readRoute(true); }, 'undo small'), $('notice').lastChild);
  }

  // A spot where photos were taken gets a name: a new one, or a place that is there already
  function nameSpot(spot, places) {
    const close_ = places.filter((p) => p.lat != null).map((p) => ({ ...p, metres: apart(spot, p) })).filter((p) => p.metres < 5000).sort((a, b) => a.metres - b.metres).slice(0, 3), at = { lat: spot.lat, lon: spot.lon, radius: Math.max(150, Math.round(spot.radius || 300)) };
    return dialog('What is this place called?', (close) => {
      const pics = el('div', { class: 'spotPics' }); ask('find/items', { filters: { near: at, missing: ['place'] }, limit: 6, count: false }).then(({ items }) => pics.append(...items.map((i) => el('img', { src: pic.thumb(i), alt: '' })))).catch(() => {});
      const pick = async (it) => {
        if (!it.id) { const done = await ask('thing/new', { kind: 'place', name: it.name, ...at }); if (done.job) await follow(done); close(true); undoNotice(`${it.name} is on the map`, done.batch); }
        else {
          const known = await ask('thing/get', { id: it.id });
          if (known.position) { close(true); await applyMany({ filters: { near: at, missing: ['place'] } }, [{ kind: 'place', key: it.id }], { label: it.name }); } else { await position(it.id, it.name, at, null); close(true); }      // it lies somewhere already: these photos belong to it all the same
        }
        live.look();
      };
      const called = picker({ kinds: ['place'], label: 'Name of this place', placeholder: 'A new name, or a place that is there already', make: true, clear: false, onpick: pick });
      const keep = async () => { const name = called.input.value.trim(); if (!name) { called.focus(); throw new Error('Type a name first.'); } const { names } = await ask('find/names', { words: name, kinds: ['place'], limit: 20 }); await pick(names.find((n) => n.name.toLowerCase() === name.toLowerCase()) || { id: null, name }); };
      return [pics, el('p', { class: 'muted' }, `${many(spot.count, 'item')} taken here: ${says(spot.lat, spot.lon)}`), field('Its name', called.node),
        close_.length ? field('Or it belongs to', el('div', { class: 'row tight' }, close_.map((p) => button(`${p.name}, ${long(p.metres)} away`, () => pick(p), 'small')))) : null, el('div', { class: 'row' }, button('Keep this name', keep, 'change'), button('Cancel', () => close()))];
    });
  }

  // Where is it? The map is moved under a cross, and the circle says how far the place reaches
  async function placeIt(t) {
    const all = await ask('places/map'), was = t.position || null;
    return dialog(`Where is ${t.name}?`, (close) => {
      let here = was || { lat: 0, lon: 0 }; const words = el('span', { class: 'muted', role: 'status' }), number = el('input', { type: 'number', class: 's', min: 10, max: 1000000, value: was ? was.radius : 300, 'aria-label': 'Radius in metres' });
      const m = placeMap({ places: all.places.filter((p) => p.id !== t.id), spots: all.spots, outlines: all.outlines, radius: Number(number.value), label: `Where ${t.name} is`, onaim(lat, lon) { here = { lat, lon }; words.textContent = says(lat, lon); } });
      number.addEventListener('input', () => m.reach(Number(number.value) || 10)); m.node.classList.add('f-aim'); if (was) m.see(was.lat, was.lon, Math.max(was.radius * 3, 2000));
      return [el('p', { class: 'muted' }, 'Move the map until the cross lies on it: drag, or use the arrow keys. Plus and minus zoom.'), m.node, el('div', { class: 'row' }, words, el('span', { class: 'gap' }), el('label', { class: 'row tight' }, 'It reaches', number, 'metres')), plain(all),
        el('div', { class: 'row' }, button('It is here', async () => { await position(t.id, t.name, { lat: Math.round(here.lat * 1e6) / 1e6, lon: Math.round(here.lon * 1e6) / 1e6, radius: Number(number.value) || 300 }, was); close(true); readRoute(true); }, 'change'), was ? button('Take it off the map', async () => { await position(t.id, t.name, null, was); close(true); readRoute(true); }) : null, button('Cancel', () => close()))];
    }, 'wideBox');
  }

  // The map on the page of one place
  async function placeAtlas(t) {
    const all = await ask('places/map');
    if (!t.position) return el('div', { class: 'note' }, 'Nobody said yet where this is. ', button('Put it on the map', () => placeIt(t), 'small'));
    const m = placeMap({ ...all, chosen: t.id, wheel: false, label: `Where ${t.name} is`, onspot: async (s) => { if (await nameSpot(s, all.places)) readRoute(true); } });
    return Object.assign(el('div', { class: 'f-one' }, m.node, el('div', { class: 'row tight' }, el('span', { class: 'hint' }, `${says(t.position.lat, t.position.lon)}. Photos taken within ${long(t.position.radius)} belong to it.`), el('span', { class: 'gap' }), button('Move it', () => placeIt(t), 'small')), plain(all)), { off: m.off });
  }

  page('places', { title: 'Places', async draw(host, mine) {
    await live.ready();
    const all = await ask('places/map'); if (mine.gone) return undefined;
    const those = [...all.places, ...all.nowhere].sort((a, b) => a.name.localeCompare(b.name)); for (const p of those) NAMES.set(p.id, p.name);
    const add = button('New place', async () => { const id = await newThing('place'); if (id) go('place', [id]); }), says_ = el('p', { class: 'hint', role: 'status' });
    host.append(head('Places', those.length ? 'Where the family lived, met and travelled. Press a dot or a name to see what was photographed there.' : null, add));
    if (!those.length && !all.spots.length) { host.append(nothing('No places yet. Photos from a phone know where they were taken; you only give the spot a name.', link('Photos and Papers', 'photos', [], null, 'go'))); return undefined; }
    const naming = async (s) => { if (await nameSpot(s, all.places)) readRoute(true); }, m = placeMap({ ...all, label: 'Map of the places', onspot: naming }), list = el('ul', { class: 'f-names' }), find = text('Find a place', mine.query.words || '', { type: 'search', placeholder: 'Name or address' }); let order = prefs.get('placesBy', 'name');
    const low = (s) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
    function draw() {
      const words = low(find.value).split(/\s+/).filter(Boolean), fit = those.filter((p) => words.every((w) => low([p.name, ...(p.also || []), p.address || ''].join(' ')).includes(w))).sort((a, b) => (order === 'count' ? b.count - a.count : 0));
      list.replaceChildren(...fit.slice(0, 300).map((p) => el('li', {}, el('a', { href: address('place', [p.id]), onpointerenter: () => m.light(p.id, true), onpointerleave: () => m.light(p.id, false), onfocus: () => m.light(p.id, true), onblur: () => m.light(p.id, false) }, el('span', { class: 'grow' }, el('b', { class: 'name' }, p.name), el('span', { class: 'small muted' }, [p.address, years(p), p.lat == null ? 'not on the map' : ''].filter(Boolean).join(', '))), el('span', { class: 'n' }, p.count.toLocaleString())))));
      says_.textContent = !those.length ? 'No place has a name yet. Press a question mark on the map and say what it is called.' : !fit.length ? `Nothing is called \u201C${find.value.trim()}\u201D.` : fit.length > 300 ? `${(fit.length - 300).toLocaleString()} more. Type a few letters of the name.` : ''; m.only(words.length ? fit.map((p) => p.id) : null);
    }
    find.addEventListener('input', draw); find.addEventListener('keydown', (e) => { if (e.key === 'Enter' && list.querySelector('a')) list.querySelector('a').click(); });
    host.append(el('div', { class: 'f-atlas' }, el('div', { class: 'f-mapSide' }, m.node, plain(all)), el('section', { class: 'f-listSide', 'aria-label': 'All places' }, find, el('div', { class: 'row tight' }, seg('Order', [['name', 'By name'], ['count', 'Most photos']], order, (v) => { order = v; prefs.set('placesBy', v); draw(); })), list, says_)));
    draw();

    // ---- the spots without a name, busiest first
    const spots = el('section', { class: 'plain f-spots' }), rows = el('div', {}), end = el('div', { class: 'gridEnd' }); let n = 0;
    const more = async () => {
      const got = await ask('places/unnamed', { limit: 12, offset: n }); if (mine.gone || !got.spots.length) return; n += got.spots.length;
      if (!spots.isConnected) { spots.append(el('h2', {}, `${many(got.total, 'spot')} without a name`), el('p', { class: 'muted' }, 'Photos were taken here, but nobody said what this place is called. On the map they have a question mark.'), rows, end); host.append(spots); }
      rows.append(...got.spots.map((s) => el('div', { class: 'item', onpointerenter: null }, el('div', { class: 'spotPics' }, s.items.slice(0, 5).map((sha) => el('a', { href: address('item', [sha]), 'aria-label': 'Open the photo', onclick: () => trail.keep({ title: 'Places', shas: s.items }) }, el('img', { src: pic.thumb({ sha }), alt: '', loading: 'lazy' })))),
        el('div', { class: 'what' }, el('b', {}, many(s.count, 'photo')), el('p', { class: 'muted small' }, s.near && s.near.length ? `${long(s.near[0].metres)} from ${s.near[0].name}` : says(s.lat, s.lon))), button('On the map', () => { m.see(s.lat, s.lon, 5000); m.node.scrollIntoView({ block: 'center' }); m.node.focus({ preventScroll: true }); }, 'quiet small'), button('Give it a name', () => naming(s), 'small'))));
      end.replaceChildren(n < got.total ? button('Show more', more, 'quiet') : '');
    };
    if (all.spots.length) await more();
    return m.off;
  } });
  page('place', { title: 'A place', place: 'places', draw: (host, mine) => thingOne(host, mine, { above: placeAtlas, rack: true }) });
  return { placeAtlas, placeIt };
})();
