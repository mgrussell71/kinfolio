// Albums, also those that fill themselves. #albums, #albums?words=<name>, #album/<id>
'use strict';
page('albums', { title: 'Albums', place: 'photos', async draw(host, mine) {
  await live.ready();
  const words = mine.query.words || '', find = text('Find an album', words, { type: 'search', placeholder: 'Find a name' }), list = el('ul', { class: 'covers' }), end = el('div', { class: 'gridEnd' }); let n = 0;
  find.addEventListener('keydown', (e) => { if (e.key === 'Enter') go('albums', [], { words: find.value.trim() }); });
  const years = (t) => (t.first ? (t.first === t.last ? String(t.first) : `${t.first} to ${t.last}`) : '');
  host.append(findTabs('albums'), head('Albums', 'Photos and Papers that you put together. An album can also fill itself from filters.', find, button('New album', async () => { const id = await newThing('group'); if (id) go('album', [id]); })), list, end);
  const more = async () => {
    const got = await ask('thing/list', { kind: 'group', words, limit: 60, offset: n }); if (mine.gone) return; n += got.things.length;
    list.append(...got.things.map((t) => el('li', {}, el('a', { class: 'cover', href: address('album', [t.id]) }, t.cover ? el('img', { src: pic.thumb(t.cover), alt: '', loading: 'lazy' }) : el('span', { class: 'noCover', 'aria-hidden': 'true' }, initials(t.name)), el('b', { class: 'name' }, t.name), el('span', { class: 'muted small' }, [years(t), many(t.count, 'item'), t.rule ? 'fills itself' : ''].filter(Boolean).join(' \u00B7 '))))));
    end.replaceChildren(...(n < got.total ? [button('Show more', more, 'quiet')] : !n ? [words ? nothing(`Nothing is called \u201C${words}\u201D.`) : nothing('No albums yet. Tick a few photos and put them in one, or let an album fill itself from filters.', link('Photos and Papers', 'find', [], null, 'go'))] : []));
  };
  await more();
} });
page('album', { title: 'An album', place: 'photos', draw: (host, mine) => thingOne(host, mine, { rack: true }) });
