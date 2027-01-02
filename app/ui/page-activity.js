// Everything that was ever done in this archive, the newest first. Only to look, apart from Undo. #activity?who=&kind=&from=&to=
'use strict';
(() => {
  const clock = (at) => new Date(at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  const coded = (what) => btoa(unescape(encodeURIComponent(JSON.stringify(what)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

  page('activity', { title: 'Activity log', async draw(host, mine) {
    await live.ready();
    const q = mine.query, filters = Object.fromEntries(['who', 'kind', 'from', 'to'].filter((n) => q[n]).map((n) => [n, q[n]])), set = (more) => go('activity', [], { ...filters, ...more });
    const [first, log] = await Promise.all([ask('activity/list', filters), ask('log/state')]); if (mine.gone) return;
    const choose = (name, label, all, those) => el('select', { 'aria-label': label, onchange: (e) => set({ [name]: e.target.value }) }, el('option', { value: '' }, all), those.map(([v, t]) => el('option', { value: v, selected: q[name] === v }, t)));
    const date = (name, label) => el('label', { class: 'row tight' }, label, el('input', { type: 'date', value: q[name] || '', 'aria-label': label, onchange: (e) => { if (e.target.value >= '1000') set({ [name]: e.target.value }); }, onblur: (e) => { if (!e.target.value && q[name] && !mine.gone) set({ [name]: '' }); } }));      // while somebody types a year it is 0002 and 0020 first

    const inside = (a) => {
      const list = el('ul', { class: 'a-in' }), more = el('div', {}); let n = 0;
      const load = async () => {
        const got = await ask('activity/open', { key: a.key, offset: n }); n += got.facts.length;
        list.append(...got.facts.map((f) => el('li', {}, f.about ? el('a', { href: f.about.length === 64 ? address('item', [f.about]) : f.about.startsWith('p-') ? address('person', [f.about]) : address('thing', [f.about]) }, f.name) : f.name, f.name ? ': ' : '', f.no ? 'taken away: ' : '', f.what, f.value ? ` \u2013 ${f.value}` : '')));
        more.replaceChildren(...(got.more ? [button('Show more', load, 'quiet small')] : []));
      };
      return { node: el('div', {}, list, more), load };
    };
    const line = (a) => {
      const box = inside(a); let read = false;
      const d = el('details', { ontoggle: act(async () => { if (d.open && !read) { read = true; await box.load(); } }) }, el('summary', {}, el('b', {}, a.what), el('span', { class: 'muted small' }, ` ${[a.by || 'KinFolio', `${day(a.at)}, ${clock(a.at)}`, a.about > 1 ? `about ${many(a.about, 'thing')}` : '', a.undone ? 'undone' : ''].filter(Boolean).join(' \u00B7 ')}`)), box.node);
      const again = async (back) => { await undoBatch(a.batch, back); live.look(); readRoute(true); };
      return el('div', { class: 'item a-line' }, el('div', { class: 'what' }, d), a.batch ? a.undone ? button('Do it again', () => again(true), 'small') : button('Undo', () => again(false), 'undo small') : null);
    };
    const year = (y) => {
      const list = el('div', {}), more = el('div', { class: 'row' }); let n = 0;
      const show = (got) => { n += got.actions.length; list.append(...got.actions.map(line)); more.replaceChildren(...(got.more ? [button('Show more', async () => show(await ask('activity/list', { ...filters, year: y.year, offset: n })), 'quiet')] : [])); };
      const open = y.year === first.year, d = el('details', { class: 'a-year', open, ontoggle: act(async () => { if (d.open && !n) { n = 0.5; const got = await ask('activity/list', { ...filters, year: y.year }); n = 0; show(got); } }) }, el('summary', {}, el('h2', {}, y.year || 'No date'), el('span', { class: 'muted' }, ` ${many(y.count, 'change')}`)), list, more);
      if (open) show(first);
      return d;
    };
    const save = el('a', { class: 'go', download: '', href: `/m/${live.now.media}/activity/${coded(filters)}` }, 'Save this list for Excel');
    const technical = el('div', {}), state = (l) => technical.replaceChildren(el('p', {}, `Now ${bytesText(l.size)}${l.older ? `, and ${many(l.older, 'older one')} of ${bytesText(l.older_size)} together` : ''}.`), el('div', { class: 'row' },
      button('Look at it', async () => { const { text: words } = await ask('log/read'); await dialog('The technical log', () => [el('pre', { class: 'a-log', tabindex: 0 }, words || 'Nothing is in it.')], 'wide'); }), el('a', { class: 'go', download: '', href: `/m/${live.now.media}/log` }, 'Save it'),
      button('Clear it', async () => { if (await sure('Clear the technical log?', 'Only what the program wrote about itself goes, also the older ones. The activity log and the archive stay as they are.', 'Clear it')) { await ask('log/clear'); state(await ask('log/state')); } }, 'quiet')));
    state(log);
    host.append(up(link('Settings', 'settings')), head('Activity log', 'Everything that was ever done in this archive, the newest first.'),
      el('div', { class: 'row a-by' }, choose('who', 'Who did it', 'Everybody', first.who.map((w) => [w, w])), choose('kind', 'What kind of change', 'Every kind of change', first.kinds.map((x) => [x.kind, x.name])), date('from', 'From'), date('to', 'Until'), Object.keys(filters).length ? button('Show everything', () => go('activity'), 'quiet') : null),
      el('p', { role: 'status' }, many(first.total, 'change')), ...(first.total ? first.years.map(year) : [nothing('Nothing fits these together.')]), el('div', { class: 'row' }, save),
      el('h2', {}, 'How these are kept'), el('p', {}, `The activity log takes ${bytesText(first.size)}. It is the archive\u2019s own memory, so it is never shortened or cleared.`),
      el('h2', {}, 'Technical log'), el('p', {}, 'What the program writes about itself, for finding out what went wrong. Large ones are packed by themselves, and the last ten are kept.'), technical);
  } });
})();
