// Welcome: why this exists, who you are, and three ways to go on. #home. It also draws while the archive is opening, and when it can't be opened.
'use strict';
(() => {
  let arrived = false;      // chosen a moment ago: that is no coming back
  const way = (name, title, about) => el('a', { class: 'way', href: address(name) }, el('h3', {}, title), el('p', {}, about));
  const ways = () => el('div', { class: 'ways' }, way('tree', 'Family tree', 'Start from a person, and see their life.'), way('chronicle', 'Chronicle', 'Start from a year, and read what happened.'), way('add', 'Add to the archive', 'Photos, videos, papers, or a family tree file.'));
  const prose = (t) => el('div', { class: 'w-words' }, t.split(/\n\s*\n/).map((p) => el('p', {}, p.split('\n').flatMap((l, i) => (i ? [el('br'), l] : [l])))));
  const signed = (a) => el('p', { class: 'muted small' }, [a.by, day(a.at)].filter(Boolean).join(', '));

  // The words are written in a dialog, as plain text with empty lines between paragraphs
  async function write(now, starter) {
    const box = el('textarea', { class: 'prose', rows: 12, 'aria-label': 'Your words' }); box.value = now ? now.value : starter; const kept = drafts.box('words', box, 'Your text');
    const said = await dialog(now ? 'Edit the words' : 'Write your own words', (close) => [el('p', { class: 'muted' }, 'Why does this archive exist, who made it, and what may a relative do here? Everybody who opens KinFolio reads this first, and it is in START HERE.html too.'), box,
      now && now.by ? el('p', { class: 'hint' }, `${now.by} wrote these. What was there before stays in the archive\u2019s history.`) : null,
      el('div', { class: 'row' }, button('Keep these words', () => { if (!now && box.value.trim() === starter.trim()) throw new Error('These are still the example words. Change them into your own first.'); close(box.value); }, 'change'), button('Cancel', () => { drafts.done('words'); close(); }), kept)], 'wideBox');
    if (said === undefined || now && now.status !== 'to be settled' && said.trim() === now.value) return;
    if (!said.trim() && !(now && await sure('Take the words away?', 'The welcome page shows the example again. The words stay in the archive\u2019s history.', 'Take them away', 'danger'))) return;
    await ask('welcome/say', { text: said, replace: true }); drafts.done('words'); undoNotice(said.trim() ? 'Your words are kept' : 'The words are taken away'); readRoute(true);
  }

  function theWords(w) {
    const now = w.words;
    if (!now) return el('section', { class: 'w-why' }, el('h2', {}, 'Why this is here'), el('p', {}, pill('warn', '!', 'An example'), ' Nobody has written the real words yet. They should come from whoever made this archive.'), prose(w.starter), el('div', { class: 'row' }, button('Write your own words', () => write(null, w.starter))));
    if (now.status === 'to be settled') return el('section', { class: 'w-why' }, el('h2', {}, 'Why this is here'), el('p', {}, mark(now.status), ' Different words were written on different drives. All are kept. Which should people read here?'),
      el('div', { class: 'w-both' }, now.choices.map((c) => el('div', {}, prose(c.value), signed(c), el('div', { class: 'row' }, button('Show these', async () => { await ask('welcome/say', { value: c.value }); undoNotice('Settled'); readRoute(true); }, 'change', { 'aria-label': `Show the words of ${c.by || 'nobody known'}` }))))),
      el('div', { class: 'row' }, button('Make one text of them', () => write({ ...now, by: null, value: now.choices.map((c) => c.value).join('\n\n') }, w.starter))));
    return el('section', { class: 'w-why' }, el('h2', {}, 'Why this is here'), prose(now.value), signed(now), el('div', { class: 'row' }, button('Edit', () => write(now, w.starter), 'small')));
  }

  // The same person may have come in with a family tree file
  function twice(those) {
    return el('section', { class: 'w-same' }, el('h2', {}, 'Is this you too?'), el('p', {}, `${those.length === 1 ? 'Somebody' : 'One of these people'} in the family tree may be you. Joined, all photos, stories and relations of both stay.`),
      those.map((p) => el('div', { class: 'item' }, face(p), el('div', { class: 'what' }, el('a', { class: 'h', href: address('person', [p.id]) }, p.name), el('p', { class: 'muted small' }, [p.years, p.why].filter(Boolean).join('; '))),
        button('That is me too, join them', async () => { const r = await ask('person/join', { extra: p.extra, keep: p.keep }); await live.look(); undoNotice(`${r.person.name} is one person now`, r.batch); readRoute(true); }, 'change', { 'aria-label': `${p.name} is me too, join them` }),
        button('That is somebody else', async () => { await ask('who/different', { person: p.id }); readRoute(true); }, '', { 'aria-label': `${p.name} is somebody else` }))));
  }

  page('home', {
    title: 'KinFolio',
    async draw(host, route) {
      const top = el('h1', {}, 'Welcome to KinFolio'), lead = el('p', { class: 'lead' }, 'The family\u2019s photos, videos and papers, with everything that is known about them.'), rest = el('div', {});
      const start = el('section', { class: 'plain w-start' }, el('h2', {}, 'Get started'), ways()), tour = button('Show me around', () => startTour()), foot = el('div', { class: 'row centre' }, tour);
      const wait = el('p', { class: 'muted', role: 'status' });
      host.append(el('div', { class: 'w-home' }, top, lead, wait, rest, start, foot));
      const off = live.on(() => { if (live.now.state === 'opening') wait.textContent = 'The archive is still opening. What the family wrote here comes in a moment.'; });
      try { await live.ready(); } catch (e) {        // it can't be opened: this page still says what KinFolio is, and what is wrong
        off(); if (route.gone) return; wait.className = ''; wait.replaceChildren(pill('bad', '\u2715', 'The archive can\u2019t be opened'), ` ${e.message}`);
        const again = live.on(() => { if (live.now.state === 'ready') { again(); if (!route.gone) readRoute(true); } }); return again;
      }
      off(); await live.look(); const w = await ask('welcome/get'); if (route.gone) return;       // look: after an undo, who is there may have changed
      const s = live.now, settle = w.words && w.words.status === 'to be settled'; wait.remove();
      if (w.visit === 'first') {
        const section = el('section', {}, el('h2', {}, 'Who are you?')); rest.append(theWords(w), section);
        const known = await whoPanel.load(); if (route.gone) return;
        section.append(el('p', {}, known.total ? 'Then KinFolio can say what everybody is to you, and it remembers who said what. It is kept on this PC only.' : 'There is no family tree here yet. Say your name, and it begins with you.'),
          whoPanel({ ...known, looking: true, isNew: !known.total, async chosen(batch, r) { arrived = true; await live.look(); readRoute(true); if (batch) undoNotice(`${r.by} is in the family tree`, batch); } }));
        return;
      }
      top.textContent = `${arrived ? 'Welcome' : 'Welcome back'}${w.visit === 'known' ? `, ${s.by || ''}` : arrived ? ' to KinFolio' : ''}`; arrived = false;
      lead.textContent = w.items || w.people ? `${[w.items ? many(w.items, 'photo or paper', 'photos and papers') : '', w.people ? many(w.people, 'person', 'people') : ''].filter(Boolean).join(' and ')} ${w.items + w.people === 1 ? 'is' : 'are'} here.${w.items ? '' : ' Now add the first photos.'}` : 'There is nothing in this archive yet. Add photos, or begin with the family tree.';
      const words = theWords(w), read = button(settle ? 'Read the words' : 'Read the words again', () => { const on = words.classList.toggle('hidden'); read.setAttribute('aria-expanded', String(!on)); if (!on) words.scrollIntoView({ block: 'nearest' }); }, '', { 'aria-expanded': String(settle) });
      words.classList.toggle('hidden', !settle); rest.append(words);
      foot.prepend(button(w.visit === 'known' ? 'Switch person' : 'Say who you are', () => whoDialog(false, true)), read);
      if (w.visit === 'known' && !s.me && w.people) rest.prepend(el('p', { class: 'w-loose' }, 'You aren\u2019t in the family tree yet, so KinFolio can\u2019t say what everybody is to you. ', button('Find or add yourself', () => whoDialog(), 'small')));
      if (s.me) { const { same } = await ask('who/same'); if (!route.gone && same.length) rest.prepend(twice(same)); }
    },
  });
})();
