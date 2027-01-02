// Date Photos: photos that belong together, the clues beside them, and the ruler to say when. #dating, #dating?skip=2
'use strict';
(() => {
  const SEASONS = [['21', 'Spring'], ['22', 'Summer'], ['23', 'Autumn'], ['24', 'Winter']], MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  const WAYS = [['in', 'In'], ['about', 'About'], ['before', 'Before'], ['after', 'After']], four = (n) => String(n).padStart(4, '0'), upper = (w) => w[0].toUpperCase() + w.slice(1);
  // What was chosen on the ruler, as a date: { from, to } are years
  function asDate({ from, to, way, part }) {
    if (way === 'before') return `../${four(from)}`;
    if (way === 'after') return `${four(to)}/..`;
    if (from === to) return `${four(from)}${part ? `-${part}` : ''}${way === 'about' ? '~' : ''}`;
    if (from % 10 === 0 && to === from + 9) return `${four(from).slice(0, 3)}X${way === 'about' ? '~' : ''}`;
    return way === 'about' ? `${four(from)}~/${four(to)}~` : `${four(from)}/${four(to)}`;
  }

  page('dating', { title: 'Date Photos', ruler: true, async draw(host, mine) {
    await live.ready();
    const skip = Math.max(0, Number(mine.query.skip) || 0), { total, waiting, undated, stacks: [stack] } = await ask('dating/stacks', { limit: 1, offset: skip }); if (mine.gone) return undefined;
    if (!stack) {
      host.append(head('Date Photos'), total ? nothing(`That was the last one. ${many(waiting, 'photo')} still ${waiting === 1 ? 'waits' : 'wait'}.`, link('From the beginning', 'dating', [], null, 'go'), link('To the chronicle', 'chronicle', [], null, 'small'))
        : !(live.now.counts || {}).items ? nothing('When there are photos without a date, they wait here, with clues.', link('Add photos', 'add', [], null, 'go'))
        : nothing('Every photo has a date. New photos without one come to this page by themselves.', link('To the chronicle', 'chronicle', [], null, 'go')));
      return undefined;
    }
    let clues = null, choice = null, typed = null, turn = 0, wait = 0, reading = 0;
    const filters = { items: stack.choice.items || [] }, says = el('p', { class: 'name t-says', role: 'status' }), warns = el('p', { class: 'small', role: 'status' }), finer = el('div', { class: 't-finer' }), clueBox = el('div', {}, el('p', { class: 'muted' }, 'Looking for clues.'));
    const type = text('Or type it', '', { placeholder: 'summer 1978' }), save = button('Date these', () => keep(typed ? typed.date : asDate(choice), typed ? typed.when : null), 'change'), next = skip + 1 < total;
    const ways = seg('How sure is it?', WAYS, 'in', (v) => { way = v; if (choice) { choice.way = v; choice.part = ''; typed = null; type.value = ''; read(); } }); let way = 'in';
    const ticks = el('div', { class: 'row small' }), g = grid({ load: (offset, limit) => ask('find/items', { filters, sort: 'date', offset, limit }), filters, sort: 'date', title: stack.title, pick: true, onpick: ticked, caption: (i) => [el('span', {}, i.title || i.name), i.date ? el('span', { class: 'muted' }, whenText(i)) : ''] });

    function ticked() {
      const all = g.count === g.total;
      ticks.replaceChildren(el('span', { class: 'muted' }, stack.count === 1 ? '' : all ? 'All are ticked. Untick what is from another time.' : `${many(g.count, 'photo')} of ${stack.count.toLocaleString()} ticked.`), all || stack.count === 1 ? '' : button('Tick all', () => g.all(), 'quiet small'));
      draw(); clearTimeout(wait); wait = setTimeout(() => look().catch((e) => banner(e.message)), clues ? 500 : 0);
    }
    let lookedAt = '';
    async function look() {      // the clues of what is ticked: without the photo of Petra, her birth says nothing
      if (mine.gone || !g.count) return;
      const those = g.choice(), key = JSON.stringify(those), now = ++turn; if (key === lookedAt) return;
      const got = await ask('dating/clues', those); if (mine.gone || now !== turn) return;
      lookedAt = key; clues = got; drawClues(); draw();
    }
    const thing = (c) => (c.who ? el('a', { class: 't-clueWho', href: address('person', [c.id]) }, face(c.who, 'tiny'), c.text) : c.id ? link(c.text, c.kind === 'event' ? 'event' : 'person', [c.id]) : c.sha ? el('a', { href: address('item', [c.sha]) }, c.text) : c.text);
    function drawClues() {
      const { between } = clues, guesses = clues.guesses.length ? clues.guesses : stack.guess ? [{ date: stack.guess, when: stack.when, sure: stack.sure, from: stack.from }] : [], hard = clues.clues.filter((c) => !c.soft), soft = clues.clues.filter((c) => c.soft);
      ruler.shade(between ? [{ first: between.first, last: between.last, words: 'The clues fit here' }] : hard.length ? [] : soft.slice(0, 3).map((c, i) => ({ first: c.first, last: c.last, soft: true, words: i ? '' : 'Perhaps here' })));
      clueBox.replaceChildren(...[guesses.length ? el('ul', { class: 't-clues' }, guesses.map((x) => el('li', {}, el('span', { class: 'grow' }, pill('', '?', 'a guess'), ' ', el('b', {}, upper(x.when)), el('span', { class: 'muted small' }, ` from ${x.from}${x.sure ? `, ${percent(x.sure)}` : ''}`)), button('Yes, that\u2019s right', () => keep(x.date, x.when), 'small')))) : null,
        between ? el('p', { class: 't-together' }, 'The clues say: ', el('b', {}, between.when)) : clues.contradict ? el('p', {}, pill('warn', '!', 'These clues contradict each other'), '. Perhaps a face has the wrong name.') : null,
        hard.length ? el('ul', { class: 't-clues' }, hard.map((c) => el('li', {}, thing(c)))) : null,
        soft.length ? [el('h3', {}, 'Hints'), el('ul', { class: 't-clues' }, soft.map((c) => el('li', {}, thing(c))))] : null,
        clues.clues.length ? null : el('p', { class: 'muted' }, 'No clues from the people in it or from other photos.'), el('p', { class: 'hint' }, 'More clues come when you say who is in a photo.')].flat().filter(Boolean));
    }
    // What was chosen or typed, read by the server: how it is said, and which days it covers
    let now = null;
    async function read() {
      const n = ++reading, what = type.value.trim() || (choice && asDate(choice)); draw();
      if (!what) { typed = null; now = null; draw(); return; }
      let got = null, problem = ''; try { got = await ask('time/read', { text: what }); } catch (e) { problem = e.message; }
      if (n !== reading || mine.gone) return;
      now = got; typed = type.value.trim() ? got : null; draw(problem);
    }
    function draw(problem = '') {
      const on = !!(type.value.trim() ? typed : choice), n = g.count; save.textContent = stack.count === 1 ? 'Date this photo' : `Date these ${n.toLocaleString()}`; save.disabled = !on || !n;
      says.textContent = problem ? '' : on && now ? upper(now.when) : 'Press a year on the ruler below, or drag over several'; says.classList.toggle('t-ask', !on || !now);
      const off = !problem && on && now && clues && clues.between && (now.last < clues.between.first || now.first > clues.between.last), against = off ? clues.clues.filter((c) => !c.soft && (now.last < c.first || now.first > c.last)) : [];
      warns.replaceChildren(...(problem ? [problem] : off ? [pill('warn', '!', 'That doesn\u2019t fit'), ` ${against.map((c) => c.text).join('; ') || `The clues say ${clues.between.when}`}. You can save it all the same.`] : []));
      const c = type.value.trim() ? null : choice, one = c && c.from === c.to && (c.way === 'in' || c.way === 'about'), ten = c && c.to === c.from + 9 && c.from % 10 === 0 && (c.way === 'in' || c.way === 'about');
      const small = (label, words, pressed, fn) => el('button', { type: 'button', class: 'small', 'aria-pressed': String(pressed), 'aria-label': label, onclick: fn }, words);
      finer.replaceChildren(...(one ? [el('span', { class: 'muted small' }, `When in ${c.from}?`), ...[['', 'Not known'], ...SEASONS, ...MONTHS.map((m, i) => [String(i + 1).padStart(2, '0'), m])].map(([v, t]) => small(t, +v && +v < 20 ? t.slice(0, 3) : t, c.part === v, () => { c.part = v; read(); }))]
        : ten ? [el('span', { class: 'muted small' }, 'Which year?'), ...Array.from({ length: 10 }, (x, i) => small(`${c.from + i}`, `${c.from + i}`, false, () => ruler.press(four(c.from + i))))] : []));
    }
    async function keep(date, when) {
      if (!g.count) throw new Error('Tick at least one photo first.');
      const those = g.choice(), said = when || (now && now.when) || date, count = g.count;
      const done = await applyMany(those, [{ kind: 'date', value: date }], { label: said, different: 'leave' }); if (!done) return;
      undoNotice(`${many(count, 'photo')} dated: ${said}`, done.batch, () => { if (route.name === 'dating') readRoute(true); }); await live.look();
      if (!mine.gone) readRoute(true);
    }
    type.addEventListener('input', () => { clearTimeout(reading_); reading_ = setTimeout(read, 250); }); let reading_ = 0;
    type.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); clearTimeout(reading_); read().then(() => { if (!save.disabled) save.click(); }); } });

    const year = (d) => (/^\d{4}/.test(d || '') ? +d.slice(0, 4) : /^\d{3}X/.test(d || '') ? +d.slice(0, 3) * 10 : null);
    ruler.choose((from, to) => { type.value = ''; typed = null; choice = { from: +from, to: +to, way, part: '' }; read(); }, { from: year(stack.guess) });
    host.append(head('Date Photos', `${many(waiting, 'photo')} in ${many(total, 'group')}: ${[undated ? `${undated.toLocaleString()} without a date` : '', waiting > undated ? `${(waiting - undated).toLocaleString()} with only a guess` : ''].filter(Boolean).join(', ')}. The easiest come first.`,
      el('nav', { class: 't-steps', 'aria-label': 'Groups' }, skip ? link('\u2190 The one before', 'dating', [], skip > 1 ? { skip: skip - 1 } : null, 'small') : '', el('span', { class: 'muted small' }, `${(skip + 1).toLocaleString()} of ${total.toLocaleString()}`), next ? link('Skip \u2192', 'dating', [], { skip: skip + 1 }, 'small') : '')),
    el('div', { class: 't-dating' }, el('div', { class: stack.count < 9 ? 't-large' : '' }, el('h2', {}, stack.title), el('p', { class: 'muted small' }, `${many(stack.count, 'photo')} that lay together in one folder`), ticks, g.node),
      el('div', {}, el('section', {}, el('h2', {}, 'When was it?'), says, ways, finer, field('Or type it', type, DATES), warns, el('div', { class: 'row' }, save)), el('section', { 'aria-live': 'polite' }, el('h2', {}, 'Clues'), clueBox))));
    draw(); await g.more(); if (mine.gone) return undefined; g.all();
    return () => { clearTimeout(wait); clearTimeout(reading_); };
  } });
})();
