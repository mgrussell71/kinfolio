// A person's life, told in chapters, and everything connected to them. #person/<person>, #person/<person>/<view>
'use strict';
(() => {
  const SAYS = [['name', 'Name'], ['given', 'First names'], ['family_name', 'Family name'], ['born', 'Born'], ['born_place', 'Born in'], ['died', 'Died'], ['died_place', 'Died in'], ['note', 'Note']];

  const kinFace = (p, word) => el('a', { class: 'kinFace', href: address('person', [p.id]) }, face(p), el('b', { class: 'name' }, p.name || 'No name'), el('span', { class: 'small muted' }, [word, p.years].filter(Boolean).join(', ')));
  function howWord(kind, p) {
    if (kind === 'partners') { const h = p.how || {}; return h.ended || h.kind === 'divorced' ? (h.kind === 'partners' ? 'former partner' : 'was married to') : h.kind === 'partners' ? 'partner' : h.from ? `married ${h.from.slice(0, 4)}` : 'married'; }
    if (kind === 'siblings') return p.how === 'half' ? { F: 'half-sister', M: 'half-brother' }[p.sex] || 'half' : { F: 'sister', M: 'brother' }[p.sex] || '';
    const base = kind === 'parents' ? { F: 'mother', M: 'father' }[p.sex] || 'parent' : { F: 'daughter', M: 'son' }[p.sex] || 'child';
    return p.how && p.how !== 'birth' ? `${p.how === 'step' ? 'step' : `${p.how} `}${base}` : base;
  }

  // ---- the head, the same above every view
  function top(life) {
    const p = life.person, a = life.about, c = life.counts, say = (kind) => a[kind] && a[kind].value ? a[kind] : null;
    const fact = (word, when, where) => (when || where ? el('span', {}, `${word} `, when ? [el('b', {}, when.when || when.value), ' ', mark(when.status)] : null, where ? [' in ', el('b', {}, where.value), ' ', mark(where.status)] : null) : null);
    const n = (number, one, more, view) => (number ? el('a', { href: address('person', [p.id, view]) }, el('b', {}, number.toLocaleString()), ` ${number === 1 ? one : more}`) : null);
    const groups = [['parents', 'Parents'], ['partners', p.me ? 'Your partner' : p.sex === 'F' ? 'Her partner' : p.sex === 'M' ? 'His partner' : 'Partner'], ['siblings', 'Brothers and sisters'], ['children', 'Children']].filter(([k]) => life.family[k].length);
    if (life.family.partners.length && life.family.partners.every((q) => (q.how || {}).ended || (q.how || {}).kind === 'divorced')) groups.forEach((g) => { if (g[0] === 'partners') g[1] = 'Former partner'; });
    if (life.family.partners.length > 1) groups.forEach((g) => { if (g[0] === 'partners') g[1] += 's'; });
    return el('header', { class: 'lifeHead' }, el('div', { class: 'lifeTop' }, face(p, 'huge'), el('div', { class: 'grow' }, el('h1', {}, p.name || 'No name'),
      life.also.length ? el('p', { class: 'muted' }, `also ${life.also.join(', ')}`) : null,
      p.me ? el('p', { class: 'sentence' }, 'This is you') : life.sentence ? el('p', { class: 'sentence' }, life.sentence, life.path.length > 2 ? el('span', { class: 'muted small' }, `, by way of ${life.path.slice(1, -1).map((q) => q.name).join(', ')}`) : null)
        : live.now.me ? null : el('p', { class: 'muted' }, button('Who are you?', () => whoDialog(), 'small'), ` Then KinFolio can say what ${first(p)} is to you.`),
      life.outside ? el('p', { class: 'muted' }, 'A friend or neighbour of the family') : life.alone ? el('p', { class: 'muted' }, `${first(p)} is not linked to the family yet. `, button('Say how', async () => { if (await placeDialog(p)) readRoute(true); }, 'small')) : null,
      el('p', { class: 'facts' }, fact('Born', say('born'), say('born_place')), fact('Died', say('died'), say('died_place'))), say('note') ? el('p', { class: 'prose' }, a.note.value) : null,
      el('p', { class: 'numbers' }, n(c.in, `photo or video with ${them(p)}`, `photos and videos with ${them(p)}`, 'photos'), n(c.wrote, 'thing written', 'things written', 'writings'), n(c.about, `about ${them(p)}`, `about ${them(p)}`, 'writings'), n(c.stories, 'story', 'stories', 'stories')),
      el('div', { class: 'row' }, link('Show in the tree', 'tree', [p.id], null, 'small'), link(`${p.me ? 'Your' : her(p)[0].toUpperCase() + her(p).slice(1)} chronicle`, 'chronicle', [], chron.quoted({ people: [p.id] }), 'small'), c.in ? chron.play('Play', { people: [p.id], role: 'in' }, 'small') : null, button('Correct', () => correct(life), 'small'), button('Add a relative', async () => { if (await relativeDialog(p)) readRoute(true); }, 'small'), link('Faces to check', 'faces', [p.id], null, `small ${p.count ? '' : 'hidden'}`)))),
      groups.length ? el('div', { class: 'kinGroups' }, groups.map(([kind, title]) => el('section', { class: 'plain' }, el('h2', {}, title), el('div', { class: 'kinFaces' }, life.family[kind].map((q) => kinFace(q, howWord(kind, q))))))) : null);
  }

  // ---- correcting what is known
  async function correct(life) {
    const p = life.person, a = life.about, also = [...life.also]; let sex = p.sex || '', changed = false;
    const boxes = Object.fromEntries(SAYS.map(([kind, label]) => [kind, kind === 'note' ? el('textarea', { class: 'prose', rows: 3 }, a.note ? a.note.value : '') : text(label, kind === 'name' ? p.name : a[kind] ? a[kind].when || a[kind].value : '')]));
    const before = Object.fromEntries(Object.entries(boxes).map(([k, b]) => [k, b.value]));
    const from = (kind) => { const f = a[kind]; if (!f) return kind === 'born' || kind === 'died' ? 'Not known. "About 1936" is fine too.' : kind.includes('place') ? 'Not known.' : ''; return f.status === 'to be settled' ? el('span', {}, mark(f.status), ' ', ...(f.choices || []).map((c) => el('button', { type: 'button', class: 'small', onclick: () => { boxes[kind].value = c.when || c.value; } }, `${c.when || c.value}, says ${c.by || 'a file'}`))) : source(f); };
    const names = el('div', { class: 'chips' }), another = text('Another name', '', { placeholder: 'For example a name before marriage' });
    const drawNames = () => names.replaceChildren(...also.map((n) => el('span', { class: 'chip' }, n, el('button', { type: 'button', class: 'quiet small', 'aria-label': `Take off ${n}`, onclick: act(async () => { also.splice(0, 99, ...(await ask('person/also', { person: p.id, name: n, no: true })).also); changed = true; drawNames(); }) }, '\u2715'))));
    drawNames();
    const kin = ['parents', 'partners', 'children'].flatMap((k) => life.family[k].map((q) => [q, howWord(k, q)]));
    await dialog(`What is known about ${p.name}`, (close) => {
      const twin = picker({ kinds: ['person'], label: `Who else is ${p.name}?`, async onpick(it) {
        if (it.id === p.id) throw new Error('Choose somebody else.');
        if (await sure(`${it.name} and ${p.name} are the same person?`, `Everything of ${it.name}${it.years ? `, ${it.years},` : ''} is shown under ${p.name} from now on.`, 'Yes, the same person')) { const { batch } = await ask('person/join', { extra: it.id, keep: p.id }); changed = true; close(); undoNotice(`${it.name} and ${p.name} are one person now`, batch); }
      } });
      return [SAYS.map(([kind, label]) => field(label, boxes[kind], from(kind))), field('Woman or man', seg('Woman or man', SEX, sex, (v) => { sex = v; })),
        field('Other names', el('div', {}, names, el('div', { class: 'row' }, another, button('Add this name', async () => { if (another.value.trim()) { also.splice(0, 99, ...(await ask('person/also', { person: p.id, name: another.value.trim() })).also); another.value = ''; changed = true; drawNames(); } })))),
        el('div', { class: 'row' }, button('Save', async () => {
          for (const [kind] of SAYS) if (boxes[kind].value !== before[kind]) { await ask('person/say', { person: p.id, kind, value: boxes[kind].value.trim(), replace: true }); before[kind] = boxes[kind].value; changed = true; }
          if (sex !== (p.sex || '')) { await ask('person/say', { person: p.id, kind: 'sex', value: sex, replace: true }); changed = true; }
          close();
        }, 'change'), button('Cancel', () => close())),
        kin.length ? el('details', {}, el('summary', {}, 'Family links that are wrong'), el('ul', {}, kin.map(([q, word]) => el('li', { class: 'item' }, el('span', { class: 'what' }, q.name, el('span', { class: 'muted' }, `, ${word}`)), button('Take off this link', async () => { if (await sure('Take off this link?', `${q.name} and ${p.name} both stay in the tree.`, 'Take it off')) { const { batch } = await ask('tree/unlink', { person: p.id, other: q.id }); changed = true; close(); undoNotice(`${q.name} and ${p.name} are no longer linked`, batch); } }, 'small'))))) : null,
        el('details', {}, el('summary', {}, 'This person is in the tree twice'), el('p', { class: 'hint' }, `Choose the other one. ${p.name} is the name that stays.`), twin.node),
        el('details', {}, el('summary', {}, 'Remove this person'), el('p', { class: 'hint' }, `The photos stay. ${first(p)} is no longer in the tree, and you can bring ${them(p)} back.`), button(`Remove ${p.name}`, async () => {
          await ask('person/remove', { person: p.id }); close(); go('tree');
          clearTimeout(noticeEnds); $('notice').replaceChildren(pill('ok', '\u2713', `${p.name} was removed`), button('Bring back', async () => { await ask('person/back', { person: p.id }); show('notice', false); go('person', [p.id]); }, 'undo small'), button('Close', () => show('notice', false), 'quiet small')); show('notice', true);
        }, 'danger'))];
    }, 'wideBox');
    if (changed) { live.look(); if (!route.gone && route.parts[0] === p.id) readRoute(true); }
  }

  // ---- the life in chapters
  function flow(items, p) {
    return el('ul', { class: 'flow' }, items.map((i) => {
      const role = (i.roles || []).includes('in') ? '' : (i.roles || [])[0] || '', sideways = i.turn % 180, ratio = i.width && i.height ? Math.min(2.2, Math.max(.6, sideways ? i.height / i.width : i.width / i.height)) : .8;
      const t = tile(i, { visit: () => trail.keep({ title: p.name, shas: items.map((x) => x.sha) }), caption: () => [el('span', {}, i.title || (i.type === 'document' ? i.name : '')), el('span', { class: 'muted' }, [whenText(i), i.age != null && role === '' && !/[X/]/.test(i.date || '') ? `${first(p)}, ${i.age}` : ''].filter(Boolean).join(' \u00B7 '))], extra: () => (role ? el('span', { class: 'role' }, role === 'wrote' ? `\u270E ${first(p)} wrote it` : `\u275D about ${first(p)}`) : null) });
      if (role) t.classList.add(role); t.style.flexGrow = ratio; t.style.flexBasis = `${ratio * 150}px`; return t;
    }));
  }
  const MOMENT = { birth: '\u2605', death: '\u25CF', partner: '\u26AD', child: '\u2767', loss: '\u25CF', event: '\u25C6' };
  function chapters(host, life, mine) {
    const p = life.person;
    if (!life.chapters.length || (!life.chapters.some((c) => c.count) && !life.undated)) host.append(nothing(`Nothing is known of ${first(p)}\u2019s life yet but this. It fills up when ${her(p)} face gets a name, or when you tag a photo or a letter with ${her(p)} name.`, link('Name the faces', 'faces', [], null, 'go'), link('Find a photo', 'find', [], null, 'small')));
    if (!life.chapters.length) return undefined;
    const parts = [], jump = (i) => parts[i].scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    const line = lifeLine(life, { onpick: (i) => { jump(i); parts[i].querySelector('h2').focus({ preventScroll: true }); } });
    if (line) host.append(el('div', { class: 'lineBox' }, line));
    life.chapters.forEach((c) => {
      const items = el('div', {}), node = el('section', { class: 'chapter plain' }, el('div', { class: 'chapterHead' }, el('h2', { tabindex: -1 }, c.title), el('p', { class: 'muted' }, c.years), c.ages ? el('p', { class: 'muted small' }, `${c.ages} years old`.replace('up to 12 years', 'up to 12 years')) : null),
        el('div', { class: 'chapterBody' }, c.events.length ? el('ul', { class: 'moments' }, c.events.map((e) => el('li', { class: e.kind }, el('i', { 'aria-hidden': 'true' }, MOMENT[e.kind] || '\u25C6'), el('span', {}, e.id && e.id !== p.id ? link(e.title, e.id.startsWith('e-') ? 'thing' : 'person', [e.id]) : e.title, el('span', { class: 'muted' }, ` ${e.when}`))))) : null, items));
      parts.push(node); host.append(node);
      const those = []; const load = async (limit) => {
        const got = await ask('person/chapter', { person: p.id, from: c.from, to: c.to, limit, offset: those.length });
        if (mine.gone) return;
        those.push(...got.items); items.replaceChildren(flow(those, p), ...(those.length < got.total ? [button(those.length > 12 ? 'Show more' : `Show all ${got.total.toLocaleString()}`, () => load(120), 'quiet')] : []));
      };
      if (c.count) load(8).catch((e) => { if (!mine.gone) banner(e.message); });
    });
    if (life.undated) host.append(el('section', { class: 'chapter plain' }, el('div', { class: 'chapterHead' }, el('h2', {}, 'Some time'), el('p', { class: 'muted' }, 'no date yet')), el('div', { class: 'chapterBody' }, el('p', {}, `${many(life.undated, 'photo or paper', 'photos and papers')} of ${first(p)} ${life.undated === 1 ? 'has' : 'have'} no date. `, link(`Help to date ${life.undated === 1 ? 'it' : 'them'}`, 'person', [p.id, 'undated'])))));
    // Where you are in the life, while you scroll
    const scroller = $('detail'), where = () => { const y = scroller.getBoundingClientRect().top + 190; let i = parts.findIndex((n) => n.getBoundingClientRect().bottom > y); if (i < 0) i = parts.length - 1; if (line) line.at(parts[0].getBoundingClientRect().top > y + 60 ? -1 : i); };
    scroller.addEventListener('scroll', where, { passive: true }); where();
    return () => scroller.removeEventListener('scroll', where);
  }

  // ---- the other views
  const VIEWS = {
    photos(host, life) {
      const p = life.person, filters = { people: [p.id], role: 'in', pairs: false }, bar = chooseBar({ after: (done) => { if (!done || done.dated) readRoute(true); } });
      const g = grid({ load: (offset, limit) => ask('find/items', { filters, sort: 'date', offset, limit }), filters, sort: 'date', title: p.name, pick: true, onpick: bar.show, heads: decade, empty: `No photos of ${first(p)} yet.` });
      host.append(el('p', { class: 'row' }, el('span', { class: 'muted' }, 'By year, the ones without a date last.'), link('Narrow these further', 'find', [], { f: JSON.stringify({ people: [p.id], pairs: false }) })), bar.node, g.node);
    },
    writings(host, life, mine) {
      const p = life.person, part = (title, role) => {
        const filters = { people: [p.id], role }, g = grid({ load: (offset, limit) => ask('find/items', { filters, sort: 'date', offset, limit }), filters, title: p.name, empty: role === 'wrote' ? `Nothing is marked as written by ${first(p)}. Open a letter, and choose "wrote it" next to ${her(p)} name.` : `Nothing is marked as about ${first(p)}.` });
        host.append(el('h2', { class: 'part' }, title), g.node);
      };
      readings(host, { person: p.id, kind: 'writing' }, mine, '');
      if (life.counts.wrote || !life.counts.about) part(`Written by ${p.name}`, 'wrote');
      if (life.counts.about) part(`About ${p.name}`, 'about');
    },
    stories(host, life, mine) { host.append(el('div', { class: 'row' }, button(`Tell a story about ${life.person.me ? 'yourself' : first(life.person)}`, () => tellDialog(life.person)))); readings(host, { person: life.person.id, kind: 'story' }, mine, `No stories with ${first(life.person)} yet. What do you remember of ${them(life.person)}?`); },
    async places(host, life, mine) {
      const { places } = await ask('person/places', { person: life.person.id }), p = life.person; if (mine.gone) return;
      if (!places.length) { host.append(nothing(`No places are known for ${first(p)} yet. They come from the photos ${p.sex === 'F' ? 'she is' : p.sex === 'M' ? 'he is' : 'they are'} in.`)); return; }
      const map = dotMap(places.map((l) => ({ ...l, href: address('thing', [l.id]) }))); if (map) host.append(map);
      host.append(el('ol', { class: 'journey' }, places.map((l) => el('li', {}, el('span', { class: 'years2' }, l.first ? (l.first === l.last ? l.first : `${l.first} to ${l.last}`) : 'some time'), l.cover ? el('img', { src: pic.thumb(l.cover), alt: '' }) : null, el('span', { class: 'grow' }, el('b', { class: 'name' }, link(l.name, 'thing', [l.id])), el('span', { class: 'muted' }, ` ${many(l.count, 'item')} with ${first(p)}`)), link('Show them', 'find', [], { f: JSON.stringify({ people: [p.id], places: [l.id], pairs: false }) }, 'small')))));
    },
    async with(host, life, mine) {
      const p = life.person, { people } = await ask('person/together', { person: p.id, limit: 60 }); if (mine.gone) return;
      if (!people.length) { host.append(nothing(`Nobody has been named together with ${first(p)} yet.`)); return; }
      const most = people[0].together;
      host.append(el('p', { class: 'muted' }, `Who is most often in the same photo as ${first(p)}.`), el('ul', { class: 'together' }, people.map((q) => {
        const bar = el('i', { class: 'howOften', 'aria-hidden': 'true' }); bar.style.width = `${(q.together / most) * 100}%`;
        return el('li', {}, el('a', { class: 'who', href: address('person', [q.id]) }, face(q), el('span', { class: 'grow' }, el('b', { class: 'name' }, q.name), el('span', { class: 'muted' }, yours(q)))), el('div', { class: 'often' }, bar, el('span', { class: 'small muted' }, `${many(q.together, 'time')}${q.first ? `, ${q.first === q.last ? q.first : `${q.first} to ${q.last}`}` : ''}`)), link('Show them', 'find', [], { f: JSON.stringify({ people: [p.id, q.id], pairs: false }) }, 'small'));
      })));
    },
    undated(host, life) {
      const p = life.person, year = Number((p.born || '').slice(0, 4)) || null, filters = { people: [p.id], dated: false, pairs: false }, after = () => readRoute(true);
      const bar = chooseBar({ after, extra: year ? (g) => { const age = el('input', { type: 'number', class: 's age', min: 0, max: 120, 'aria-label': `About how old is ${first(p)} in these?` }); return el('span', { class: 'row tight' }, el('label', { class: 'row tight' }, `${first(p)} is about`, age, 'here'), button('Date them', () => { if (age.value === '') throw new Error('Type an age first.'); return tagDialog(g.choice(), g.count, { after, preset: { date: `about ${year + Number(age.value)}` } }); })); } : null });
      const g = grid({ load: (offset, limit) => ask('find/items', { filters, sort: 'name', offset, limit }), filters, sort: 'name', title: p.name, pick: true, onpick: bar.show, empty: `Every photo of ${first(p)} has a date.` });
      host.append(el('p', {}, `Tick the photos from about the same time, then say when it was${year ? `, or how old ${first(p)} is` : ''}. A rough date is much better than none.`), bar.node, g.node);
    },
  };

  page('person', {
    title: 'A life', place: 'tree',
    async draw(host, mine) {
      await live.ready();
      const life = await ask('person/life', { person: mine.parts[0] }), p = life.person, c = life.counts, view = VIEWS[mine.parts[1]] ? mine.parts[1] : '';
      if (mine.gone) return undefined;
      heading(p.name);
      const to = (v, title, n) => [address('person', v ? [p.id, v] : [p.id]), title, n, v === view], body = el('div', { class: 'lifeBody' });
      host.append(top(life), tabs(`About ${p.name}`, [to('', 'Life'), to('photos', 'Photos', c.in), to('writings', 'Writings', c.wrote + c.about), to('stories', 'Stories', c.stories), to('places', 'Places'), to('with', 'With'), life.undated || view === 'undated' ? to('undated', 'Undated', life.undated) : null]), body);
      if (view) { await VIEWS[view](body, life, mine); return undefined; }
      return chapters(body, life, mine);
    },
  });
})();
