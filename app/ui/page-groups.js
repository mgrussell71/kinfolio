// Offered groups, to tag many at once. #groups, #groups/<key>
'use strict';
(() => {
  const KINDS = { event: 'Probably one event', folder: 'Probably together', day: 'Same day', place: 'Same place', people: 'Same faces', alike: 'Look-alikes', scene: 'Same scene' };
  page('groups', {
    title: 'Offered groups', place: 'review',
    async draw(host, mine) {
      await live.ready();
      const key = mine.parts.join('/'), kind = mine.query.kind || '';
      if (key) {
        const g = await ask('groups/items', { key }), offers = await ask('groups/offers', { limit: 60 }).catch(() => ({ groups: [] })); if (mine.gone) return;
        const it = offers.groups.find((x) => x.key === key) || { title: 'A group', why: '' }, bar = chooseBar({ after: (done) => said(done), extra: (gr) => el('span', { class: 't-more' }, button('Make an event', () => chron.newEvent(gr.choice(), gr.count, { name: it.kind === 'folder' ? it.title.replace(/^[\d\s._-]+/, '') : '' })), button('Put in an album', () => albumDialog(gr))) });
        const intro = el('div', { 'aria-live': 'polite' }), next = offers.groups[offers.groups.findIndex((x) => x.key === key) + 1];
        async function said(done) {      // what was said, and on to the next one; the ticks stay, for whoever has more to say
          intro.replaceChildren(done ? el('div', { class: 'note ok' }, pill('ok', '\u2713', 'Said'), ` ${done.label}. `, el('div', { class: 'row' }, next ? link(`Next: ${next.title}`, 'groups', [next.key], null, 'go') : null, link('All groups', 'groups', [], null, 'small'))) : el('p', {}, 'Everything is ticked. Untick what doesn\u2019t belong, then say what they have in common.'));
          if (done === undefined || (done && done.dated)) await gr.again();      // undefined: after an undo
        }
        await said(null); let given = 0; const items = new Map(g.rows.map((r) => [r.sha, r]));
        const gr = grid({ load: async (offset, limit) => { const part = g.items.slice(offset, offset + limit), missing = part.filter((s) => !items.has(s)); if (missing.length) (await ask('find/items', { filters: { items: missing }, limit: missing.length, count: false })).items.forEach((r) => items.set(r.sha, r)); given = offset + part.length; return { items: part.map((s) => items.get(s)).filter(Boolean), total: g.items.length }; }, filters: { items: g.items }, title: it.title, pick: true, onpick: bar.show });
        await gr.more(); gr.all();
        host.append(up(link('To Answer', 'review'), link('Offered groups', 'groups')), head(it.title, [it.why, it.when, many(g.items.length, 'item')].filter(Boolean).join(' \u00B7 ')), intro, bar.node, gr.node);
        return;
      }
      const list = el('div', { class: 'offers' }, el('p', { class: 'empty', role: 'status' }, 'Looking for photos that belong together.'));
      host.append(up(link('To Answer', 'review')), head('Offered groups', 'Photos that seem to belong together. Say once what they have in common, and all of them have it.', button('Find similar scenes', async () => { await follow(await ask('groups/scenes')); if (!mine.gone) go('groups', [], { kind: 'scene' }); }, 'small', { title: 'Looks at the pictures themselves. The first time this takes a while.' })),
        tabs('Kinds of groups', [[address('groups'), 'All', 0, !kind], ...Object.entries(KINDS).map(([k, t]) => [address('groups', [], { kind: k }), t, 0, k === kind])]), list);
      let groups; try { ({ groups } = await ask('groups/offers', { kinds: kind ? [kind] : undefined, limit: 60 })); } catch (e) { if (!mine.gone) list.replaceChildren(nothing(e.message, (live.now.missing || []).length ? link('Get the parts', 'settings', ['parts'], null, 'go') : null)); return; }      // a part is not on this drive
      if (mine.gone) return;
      list.replaceChildren(...(groups.length ? groups.map((g) => el('a', { class: 'offer', href: address('groups', [g.key]) }, el('div', { class: 'stack' }, g.cover.slice(0, 4).map((i) => el('img', { src: pic.thumb(i), alt: '', loading: 'lazy' }))), el('b', { class: 'name' }, g.title), el('span', { class: 'muted small' }, [KINDS[g.kind] || g.why, g.when && g.when !== g.title ? g.when : ''].filter(Boolean).join(' \u00B7 ')), el('span', { class: 'small' }, many(g.count, 'item'), g.bare ? `, ${g.bare.toLocaleString()} without anything said yet` : '')))
        : [nothing(kind === 'scene' ? 'No similar scenes are known. "Find similar scenes" looks at the pictures themselves.' : 'There is nothing to offer now. New photos bring new groups.')]));
    },
  });
})();
