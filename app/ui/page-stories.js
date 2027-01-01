// Stories and letters, as the pages of a book. #stories, #stories/<person>, ?kind=story|writing&words=
'use strict';

// Pages of a book that go on as you scroll, for a person's page too.  what: { person, kind, words }
function readings(host, what, mine, empty) {
  const list = el('div', { class: 'book' }), end = el('div', { class: 'gridEnd' }), all = []; let total = null, busy = false;
  async function more() {
    if (busy || (total !== null && all.length >= total)) return;
    busy = true;
    try {
      const got = await ask('person/stories', { ...what, limit: 12, offset: all.length });
      if (mine.gone) return;
      total = got.stories.length ? got.total : all.length; all.push(...got.stories);
      const shas = [...new Set(all.map((s) => s.item.sha))];
      list.append(...got.stories.map((s) => {      // each with a way to its time in the chronicle
        const card = storyCard(s, shas), at = chron.homeOf(s.item);
        if (at) card.querySelector('.bookText').append(el('p', { class: 'small' }, link(`${/X$/.test(at) ? 'These years' : at.length > 4 ? 'These days' : `The year ${at}`} in the chronicle`, 'time', [at])));
        return card;
      }));
      end.replaceChildren(...(total === 0 ? (empty ? [nothing(empty)] : []) : all.length < total ? [button('Show more', more, 'quiet')] : []));
    } finally { busy = false; }
  }
  host.append(list, end);
  const watch = new IntersectionObserver((e) => { if (mine.gone) watch.disconnect(); else if (e[0].isIntersecting) more().catch((x) => banner(x.message)); }, { rootMargin: '500px' });
  watch.observe(end);
}

// Telling a story begins with a photo or paper: whose, and then which one. It opens there, ready to type.
async function tellDialog(person) {
  const MANY = 12, sha = await dialog('Tell a story', (close) => {
    let who = person || null, offset = 0, turn = 0; const those = el('div', { class: 'tellPics' }), chosen = el('div', {}), next = el('div', {});
    async function look() {
      const mine = ++turn, filters = { types: ['photo', 'video'], pairs: false, ...(who ? { people: [who.id] } : {}) }, { items, total } = await ask('find/items', { filters, sort: 'date', limit: MANY, offset }); if (mine !== turn) return;
      those.replaceChildren(...(items.length ? items.map((i) => el('button', { type: 'button', 'aria-label': `${i.title || i.name}, ${whenText(i)}`, onclick: () => close(i.sha) }, el('img', { src: pic.thumb(i), alt: '' }), el('span', { class: 'small muted' }, whenText(i)))) : [el('p', { class: 'muted' }, 'There are no photos here yet. Any photo will do that has something to do with it.')]));
      next.replaceChildren(total > MANY ? button('Other photos', async () => { offset = offset + MANY < total ? offset + MANY : 0; await look(); }, 'small') : '');
    }
    const whom = () => chosen.replaceChildren(who ? el('span', { class: 'chip' }, face(who, 'tiny'), who.name, button('\u2715', async () => { who = null; offset = 0; whom(); await look(); }, 'quiet small', { 'aria-label': 'Everybody\u2019s photos' })) : picker({ kinds: ['person'], label: 'Whose photos?', placeholder: 'With whom? Type a name', onpick: async (it) => { who = it; offset = 0; whom(); await look(); } }).node);
    whom(); look().catch((e) => banner(e.message));
    return [el('p', {}, 'A story is kept with a photo, so that whoever sees the photo finds the story. Which one makes you think of it?'), chosen, those, el('div', { class: 'row' }, next, button('Cancel', () => close()))];
  }, 'wideBox');
  if (sha) go('item', [sha], { tell: 1 });
}

page('stories', {
  title: 'Stories',
  async draw(host, mine) {
    await live.ready();
    const person = mine.parts[0] || null, { kind = '', words = '' } = mine.query, who = person ? await ask('person/life', { person }) : null;
    if (mine.gone) return;
    const to = (change) => go('stories', change.person === undefined ? mine.parts : change.person ? [change.person] : [], { kind, words, ...change, person: undefined });
    const find = text('Words in stories and letters', words, { type: 'search', placeholder: 'Words, such as boat' });
    find.addEventListener('keydown', (e) => { if (e.key === 'Enter') to({ words: find.value.trim() }); });
    host.append(head(who ? `Stories with ${who.person.name}` : 'Stories', 'What the family told and wrote, beside the photo it belongs to.', button('Tell a story', () => tellDialog(who && who.person), 'strong')),
      el('div', { class: 'filterBar' }, seg('What to read', [['', 'All'], ['story', 'Stories'], ['writing', 'Letters and papers']], kind, (v) => to({ kind: v })), find, button('Find', () => to({ words: find.value.trim() })),
        who ? el('span', { class: 'chip' }, face(who.person, 'tiny'), who.person.name, button('\u2715', () => to({ person: null }), 'quiet small', { 'aria-label': 'Everybody\u2019s stories' })) : el('div', { class: 'narrow' }, picker({ kinds: ['person'], label: 'About or by someone', onpick: (it) => to({ person: it.id }) }).node)));
    readings(host, { person: person || undefined, kind: kind || undefined, words: words || undefined }, mine, words ? `No story or letter has the words "${words}".` : 'No stories yet. Open any photo and tell what you remember: who was there, what was said, why somebody laughs. It takes a minute, and nobody else can do it.');
  },
});
