// What waits for an answer. #review, #review/<kind>, #review/settle
'use strict';
(() => {
  const KIND2 = { who: ['Faces', 'Is this really them? The guesses that are less sure'], date: ['Dates', 'Guessed from names of folders and files'], title: ['Titles', 'Guessed from the file'], place: ['Places', 'From the position in the file'], text: ['Texts', 'Drafts read by a tool'], describe: ['Descriptions', 'Written by a tool. They can be searched already, so this can wait'], event: ['Events', 'Likely the same occasion'], person: ['People', 'Who may be in it'], group: ['Albums', ''], same: ['The same person?', 'From the family tree'], words: ['Words', ''] };
  const title = (kind) => (KIND2[kind] || [kind[0].toUpperCase() + kind.slice(1).replace(/_/g, ' '), ''])[0];
  const bare = (says) => says.replace(/^[A-Z][a-z ]{2,24}: /, '');

  async function overview(host, mine) {
    const c = await ask('review/counts'), faces = await ask('faces/state').catch(() => ({})); if (mine.gone) return;
    const settle = Object.values(c.settle).reduce((s, n) => s + n, 0), card = (n, name, words, href, first2) => (n || n === '' ? el('a', { class: `askCard ${first2 ? 'first' : ''}`, href }, el('b', { class: 'big' }, n === '' ? '\u2026' : n.toLocaleString()), el('span', { class: 'name' }, name), el('span', { class: 'muted small' }, words)) : null);
    const groups = card('', 'Offered groups', 'Tag many photos at once', address('groups')), cards = [settle ? card(settle, 'To be settled', 'Two answers: which one is right?', address('review', ['settle']), true) : null, card(c.tree, 'From the newer family tree', 'Yours, or the file?', address('review', ['tree']), true), card(faces.groups, 'Faces without a name', 'Who is this?', address('faces')), card(c.alone, 'Not linked to the family yet', 'How are they related?', address('review', ['alone'])), ...Object.entries(c.suggested).map(([k, n]) => card(n, title(k), (KIND2[k] || ['', ''])[1], k === 'who' ? address('faces', ['check']) : address('review', [k]))), groups].filter(Boolean);
    host.append(head('To Answer', 'KinFolio guesses, you decide. A few at a time is fine: nothing here is urgent.'), el('div', { class: 'askCards' }, cards));
    ask('groups/offers', { limit: 60 }).then((g) => { if (g.groups.length) groups.querySelector('.big').textContent = g.groups.length >= 60 ? '60+' : g.groups.length; else groups.remove(); if (!host.querySelector('.askCard')) host.append((live.now.counts || {}).items ? nothing('Everything has its answer. Well done!', link('Back to the tree', 'tree', [], null, 'go')) : nothing('When there are photos, what KinFolio guesses about them waits here for your yes or no.', link('Add photos', 'add', [], null, 'go'))); }).catch(() => groups.remove());
  }

  const about = (r) => (r.item ? el('a', { class: 'askPic', href: address('item', [r.item.sha]), 'aria-label': `Open ${r.item.title || r.item.name}` }, el('img', { src: r.kind === 'who' ? pic.face(r.item.sha, r.key, r.item.turn) : pic.thumb(r.item), alt: '', loading: 'lazy' })) : r.subject && r.subject.kind !== 'archive' ? el('span', { class: 'askPic' }, face({ name: r.subject.name, portrait: false })) : el('span', { class: 'askPic' }));
  const whose = (r) => (r.item ? r.item.title || r.item.name : r.subject && r.subject.kind === 'archive' ? link(r.subject.name, 'home') : r.subject ? link(r.subject.name || 'No name', r.subject.kind === 'person' || (r.subject.id || '').startsWith('p-') ? 'person' : 'thing', [r.subject.id]) : '');

  async function suggestions(host, mine, kind) {
    const list = el('ul', { class: 'askRows' }), end = el('div', { class: 'gridEnd' }), bar = el('div', { class: 'chooseBar some' }), rows = [], off = new Set(); let total = null, seen = 0;
    const left = () => rows.filter((r) => !r.done), ticked = () => left().filter((r) => !off.has(r));
    const drawBar = () => { const n = ticked().length; bar.classList.toggle('hidden', !left().length); bar.replaceChildren(button(`Yes to the ${n.toLocaleString()} ticked`, () => answer(ticked(), false), 'change', { disabled: !n }), button('No to them', () => answer(ticked(), true), '', { disabled: !n }), el('span', { class: 'gap' }), button('Tick all', () => { off.clear(); redraw(); }, 'quiet small'), button('Untick all', () => { left().forEach((r) => off.add(r)); redraw(); }, 'quiet small'), el('span', { class: 'muted small' }, total != null ? `${Math.max(0, total - (rows.length - left().length)).toLocaleString()} to go` : '')); };
    const redraw = () => { rows.forEach((r) => { if (r.box) r.box.checked = !off.has(r); }); drawBar(); };
    async function answer(those, no) {
      const done = await ask('review/answer', { rows: those.map(({ about: a, kind: k, key, value }) => ({ about: a, kind: k, key, value, no })) });
      those.forEach((r) => { r.done = true; r.node.remove(); }); undoNotice(`${those.length === 1 ? bare(those[0].says) : many(those.length, 'answer')}: ${no ? 'no' : 'yes'}`, done.batch); live.look(); drawBar();
      if (left().length < 10) await more();
    }
    async function more() {
      if (total !== null && seen >= total) { if (!left().length) { end.replaceChildren(nothing('All answered.', link('What else waits', 'review', [], null, 'go'))); } return; }
      const got = await ask('review/list', { status: 'suggested', kind, limit: 60, offset: left().length }); if (mine.gone) return;
      if (total === null) total = got.total; const known = new Set(rows.map((r) => `${r.about} ${r.kind} ${r.key} ${r.value}`)), fresh = got.rows.filter((r) => !known.has(`${r.about} ${r.kind} ${r.key} ${r.value}`)); seen = fresh.length ? seen + fresh.length : total;
      for (const r of fresh) {
        r.box = el('input', { type: 'checkbox', checked: true, 'aria-label': `${r.says} for ${r.item ? r.item.name : r.subject ? r.subject.name : ''}`, onchange: (e) => { if (e.target.checked) off.delete(r); else off.add(r); drawBar(); } });
        if (r.sure != null && r.sure < .6) { off.add(r); r.box.checked = false; }
        r.node = el('li', {}, el('label', { class: 'askTick' }, r.box), about(r), el('div', { class: 'grow' }, el('p', { class: 'says' }, bare(r.says)), el('p', { class: 'muted small' }, [r.why, percent(r.sure)].filter(Boolean).join(', ')), el('p', { class: 'small' }, whose(r))), el('span', { class: 'yesNo' }, button('Yes', () => answer([r], false), 'small', { 'aria-label': `Yes: ${r.says}` }), button('No', () => answer([r], true), 'small', { 'aria-label': `No: ${r.says}` })));
        rows.push(r); list.append(r.node);
      }
      drawBar(); end.replaceChildren(...(seen < total ? [button('Show more', more, 'quiet')] : !left().length ? [nothing('Nothing waits here.', link('What else waits', 'review', [], null, 'go'))] : []));
    }
    host.append(up(link('To Answer', 'review')), head(title(kind), 'Everything that is fairly sure is ticked. Untick what is wrong, then say yes to the rest.'), bar, list, end);
    await more();
  }

  async function settle(host, mine) {
    const list = el('ul', { class: 'askRows' }), end = el('div', { class: 'gridEnd' }); let answered = 0, shown = 0;
    async function more() {
      const got = await ask('review/list', { status: 'to be settled', limit: 40, offset: shown - answered }); if (mine.gone) return; shown += got.rows.length;
      list.append(...got.rows.map((r) => { const node = el('li', { class: 'settleRow' }, about(r), el('div', { class: 'grow' }, el('p', {}, el('b', {}, r.kind === 'words' ? 'Words' : title(r.kind).replace(/s$/, '')), r.kind === 'words' ? ' on ' : ' of ', whose(r)), el('div', { class: 'choicesRow' }, r.choices.map((c) => el('button', { type: 'button', class: 'choice', onclick: act(async () => { await ask('review/settle', { about: r.about, kind: r.kind, key: r.key, value: c.value, no: c.no || undefined }); answered++; node.replaceChildren(el('p', {}, pill('ok', '\u2713', bare(c.says)), el('span', { class: 'muted small' }, ' The wrong one? You can still correct it: '), r.item ? link('Open it', 'item', [r.item.sha]) : whose(r))); live.look(); }) }, el('span', { class: 'says' }, bare(c.says)), el('span', { class: 'muted small' }, [c.by ? `says ${c.by}` : '', day(c.at)].filter(Boolean).join(', '))))))); return node; }));
      end.replaceChildren(...(!shown ? [nothing('Nothing to settle: nobody disagrees.', link('What else waits', 'review', [], null, 'go'))] : got.rows.length === 40 ? [button('Show more', more, 'quiet')] : []));
    }
    host.append(up(link('To Answer', 'review')), head('To be settled', 'Two people said something different. Press the right one. The other stays in the history.'), list, end); await more();
  }

  // Everybody without a family link: say how, or that they are no family
  async function alone(host, mine) {
    const list = el('ul', { class: 'askRows' }), end = el('div', { class: 'gridEnd' }); let shown = 0;
    async function more() {
      const got = await ask('tree/alone', { limit: 60, offset: shown }); if (mine.gone) return; shown += got.people.length;
      const again = () => { if (!mine.gone) readRoute(true); };
      list.append(...got.people.map((p) => el('li', {}, face(p), el('div', { class: 'grow' }, link(p.name || 'No name', 'person', [p.id], null, 'name'), el('p', { class: 'muted small' }, [p.years, p.count ? many(p.count, 'item') : 'no photos yet'].filter(Boolean).join(', '))),
        el('span', { class: 'yesNo' }, button('Say how', async () => { if (await placeDialog(p, again)) again(); }, 'small', { 'aria-label': `Say how ${p.name} is related` }), button('Not family', async () => { const d = await ask('person/outside', { person: p.id }); undoNotice(`${p.name} is a friend or neighbour`, d.batch, again); live.look(); again(); }, 'small', { 'aria-label': `${p.name} is not family` })))));
      end.replaceChildren(...(!got.total ? [nothing('Everybody has a place.', link('What else waits', 'review', [], null, 'go'))] : shown < got.total ? [button('Show more', more, 'quiet')] : []));
    }
    host.append(up(link('To Answer', 'review')), head('Not linked to the family yet', 'They have a name, but no parent, partner, child, brother or sister in the tree. Somebody who is there twice? Open their page and press Correct.'), list, end); await more();
  }

  // What a newer family tree file left to answer
  async function fromFile(host, mine) {
    const got = await ask('tree/asks', { limit: 100 }); if (mine.gone) return; const { total } = got, again = () => { if (!mine.gone) readRoute(true); };
    const answer = (words, body) => async () => { const d = await ask('tree/answer', body); undoNotice(words, d.batch); live.look(); again(); };
    const had = (w) => [w.items ? many(w.items, 'photo or paper', 'photos and papers') : '', w.facts ? 'facts you added or changed' : '', w.relatives ? many(w.relatives, 'relative you linked', 'relatives you linked') : '', w.joined ? `joined with ${w.joined.join(', ')}` : ''].filter(Boolean).join(', ') || 'this is you';
    const who = (p) => el('div', { class: 'grow' }, link(p.name || 'No name', 'person', [p.id], null, 'name'), el('p', { class: 'muted small' }, [yours(p), p.years].filter(Boolean).join(', ')));
    const more = (n, shown) => (n > shown ? el('p', { class: 'muted' }, `The first ${shown} of ${n.toLocaleString()}. The others follow when these are answered.`) : null);
    host.append(up(link('To Answer', 'review')), head('From the newer family tree', 'You did something with these yourself, so KinFolio didn\u2019t change them.'));
    if (!total.left_out && !total.changed) host.append(nothing('All answered.', link('What else waits', 'review', [], null, 'go')));
    if (total.left_out) host.append(el('section', { class: 'plain' }, el('h2', {}, `Not in the file any more (${total.left_out.toLocaleString()})`), total.sure > 1 ? el('div', { class: 'row' }, button(`Join the ${total.sure.toLocaleString()} clear matches`, async () => { if (await sure('Join the clear matches?', 'These have a like name, fitting years and the same parent, partner or child. Each becomes one with the person beside \u201Cprobably\u201D. Their photos and stories go along. You can undo it.', 'Join them')) await answer('They are joined', { do: 'join', all: true })(); })) : null,
      el('ul', { class: 'askRows' }, got.left_out.map((p) => el('li', {}, face(p), el('div', { class: 'grow' }, who(p), el('p', { class: 'small' }, had(p.work)), p.maybe ? el('p', {}, 'Probably ', link(p.maybe.name, 'person', [p.maybe.id]), p.maybe.years ? `, ${p.maybe.years}` : '', ' now') : null),
        el('span', { class: 'yesNo' }, p.maybe ? button('The same person', answer(`${p.name} is ${p.maybe.name}`, { do: 'join', person: p.id }), 'change small') : null, button('Keep', answer(`${p.name} stays`, { do: 'keep', person: p.id }), 'small'), button('Drop', answer(`${p.name} was dropped`, { do: 'drop', person: p.id }), 'small'))))), more(total.left_out, got.left_out.length)));
    if (total.changed) host.append(el('section', { class: 'plain' }, el('h2', {}, `Another answer than yours (${total.changed.toLocaleString()})`), total.changed > 1 ? el('div', { class: 'row' }, button('Take all from the file', answer('The answers from the file', { do: 'file', all: true }), 'small'), button('Keep all of mine', answer('Your answers stay', { do: 'mine', all: true }), 'small')) : null,
      el('ul', { class: 'askRows' }, got.changed.map((c) => el('li', {}, face(c.person), el('div', { class: 'grow' }, who(c.person), el('p', {}, el('b', {}, c.label))), el('span', { class: 'yesNo' }, button(`Yours: ${c.mine}`, answer(`${c.label}: ${c.mine}`, { do: 'mine', person: c.about, kind: c.kind }), 'small'), button(`File: ${c.file}`, answer(`${c.label}: ${c.file}`, { do: 'file', person: c.about, kind: c.kind }), 'small'))))), more(total.changed, got.changed.length)));
  }

  page('review', {
    title: 'To Answer',
    async draw(host, mine) { await live.ready(); const kind = mine.parts[0]; if (!kind) await overview(host, mine); else if (kind === 'settle') await settle(host, mine); else if (kind === 'alone') await alone(host, mine); else if (kind === 'tree') await fromFile(host, mine); else await suggestions(host, mine, kind); },
  });
})();
