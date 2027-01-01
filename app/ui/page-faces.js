// Naming faces. #faces: one group of look-alike faces after the other. #faces/check, or #faces/<person>: is this really them?
'use strict';
(() => {
  // A face with a tick box: ticked means "this one too". The date under it opens the photo.
  const faceTick = (f, on, change) => { const box = el('input', { type: 'checkbox', checked: on, 'aria-label': `Face${f.when ? `, ${f.when}` : ''}`, onchange: (e) => change(e.target.checked) });
    return el('li', { class: 'faceTick' }, el('label', {}, el('img', { src: pic.face(f.sha, f.face, f.turn), alt: '', loading: 'lazy' }), box), el('a', { href: address('item', [f.sha]), title: 'Open the photo', onclick: () => trail.keep({ title: 'Faces', shas: [f.sha] }) }, f.sure != null ? percent(f.sure) : f.when && f.when !== 'Date not known' ? f.when : 'photo')); };
  const weak = (p) => p.sure < 0.5;      // less alike than a suggestion has to be: shown, but not on a key, because one press would name the whole group
  const ids = (faces) => faces.map(({ sha, face }) => ({ sha, face }));

  // ---- who is this? one group after the other
  async function naming(host, mine, state) {
    const box = el('div', { class: 'naming', 'aria-live': 'polite' }); host.append(box); let skip = 0, now = null, busy = false, choose = () => {};
    const number = (n) => { const b = host.parentNode && host.parentNode.querySelector('.tabs a[aria-current] .n'); if (b) b.textContent = n ? n.toLocaleString() : ''; };      // the number on the tab goes down as well
    async function next() {
      const got = await ask('faces/groups', { limit: 1, offset: skip }); if (mine.gone) return;
      if (!got.groups.length) {
        now = null; const over = got.total || 0; number(over); left.textContent = '';
        box.replaceChildren(over ? nothing(`You skipped ${many(over, 'group')}.`, button('Look at them again', () => { skip = 0; return next(); })) : nothing(state.unnamed || state.groups ? 'Every group of faces has its answer. Thank you!' : 'No faces wait for a name.', ...(state.suggested ? [link('Is this them?', 'faces', ['check'], null, 'go')] : []), link('Back to the tree', 'tree', [], null, 'small')));
        return;
      }
      const g = got.groups[0], off = new Set(); now = g;
      const chosen = () => g.faces.filter((f) => !off.has(f.face)), n = el('p', { class: 'muted', role: 'status' });
      const count = () => { const c = chosen().length; n.textContent = `${many(c, 'face')} of ${g.count.toLocaleString()} ticked${g.count > g.faces.length ? `. The other ${(g.count - g.faces.length).toLocaleString()} come next` : ''}`; };
      const say = async (what, words) => {
        if (busy) return; if (!chosen().length) throw new Error('Tick at least one face.'); busy = true;
        try { const those = ids(chosen()), done = await ask('faces/name', { faces: those, ...what }); undoNotice(`${words}: ${many(those.length, 'face')}`, done.batch, next); live.look(); await next(); } finally { busy = false; }
      };
      const guesses = g.guesses.map((p, i) => el('button', { type: 'button', class: 'guessCard', onclick: act(() => say({ person: p.id }, p.name)) }, weak(p) ? null : el('kbd', {}, i + 1), face(p), el('span', { class: 'grow' }, el('b', { class: 'name' }, p.name), el('span', { class: 'muted' }, [yours(p), p.years].filter(Boolean).join(', ')), el('span', { class: 'small muted' }, weak(p) ? `only a little alike, ${percent(p.sure)}` : `${p.sure >= .9 ? 'probably' : 'perhaps'}, ${percent(p.sure)}`))));
      const pick = picker({ kinds: ['person'], label: 'Find someone in the family, or add a new person', make: true, onpick: (p) => say(p.id ? { person: p.id } : { name: p.name, ...p.place }, p.name) });
      choose = (key) => {
        if (key === ' ') { skip++; return next(); } if (key === 'n') { pick.focus(); return null; } if (key === 's') return say({ person: 'stranger' }, 'Somebody we don\u2019t know');
        const p = g.guesses[Number(key) - 1]; return p && !weak(p) ? say({ person: p.id }, p.name) : null;
      };
      box.replaceChildren(el('div', { class: 'namingFaces' }, el('h2', { tabindex: -1 }, g.count === 1 ? 'Who is this?' : 'Who is this, in all of these?'), el('p', { class: 'muted' }, [g.years, g.count > 1 ? 'untick whoever is somebody else' : ''].filter(Boolean).join(' \u00B7 ')),
        el('ul', { class: `faceTicks ${g.faces.length < 4 ? 'few' : ''}` }, g.faces.map((f) => faceTick(f, true, (on) => { if (on) off.delete(f.face); else off.add(f.face); count(); }))), n),
      el('div', { class: 'namingAsk' }, guesses, pick.node, el('div', { class: 'row' }, button([el('kbd', {}, 'S'), ' Somebody we don\u2019t know'], () => choose('s')), button([el('kbd', {}, 'Space'), ' Skip'], () => choose(' '))), el('p', { class: 'hint' }, `Keys: ${g.guesses.some((p) => !weak(p)) ? '1 to 4 for a guess, ' : ''}N to type a name. After every name the guesses get better.`)));
      count(); left.textContent = `${many(got.total - skip, 'group')} to go`; number(got.total);
    }
    const left = el('p', { class: 'togo' }); host.prepend(left);
    await next();
    return keys((e) => { if (!now) return; const k = e.key.toLowerCase(); if (/^[1-4 ns]$/.test(k)) { e.preventDefault(); banner(); Promise.resolve(choose(k)).catch((x) => banner(x.message)); } });
  }

  // ---- is this them? a person at a time, everything that is surest is ticked
  async function checking(host, mine, person) {
    const box = el('div', { class: 'checking' }), end = el('div', { class: 'gridEnd' }); let offset = 0;
    async function more() {
      const { people } = await ask('faces/suggested', { person: person || undefined, limit: 10, offset }); if (mine.gone) return;
      offset += people.length;
      box.append(...people.map(({ person: p, count, faces, known }) => {
        const off = new Set(), yes = el('button', { type: 'button', class: 'change' }), node = el('section', { class: 'plain oneCheck' });
        const words = () => { const n = faces.length - off.size; yes.textContent = off.size ? `${n ? `Yes to ${n}, no to ${off.size}` : `No, none of these is ${first(p)}`}` : `Yes, ${n === 1 ? 'this is' : `all ${n} are`} ${first(p)}`; };
        yes.addEventListener('click', act(async () => {
          const good = ids(faces.filter((f) => !off.has(f.face))), bad = ids(faces.filter((f) => off.has(f.face))), done = [];
          if (good.length) done.push((await ask('faces/name', { faces: good, person: p.id })).batch); if (bad.length) done.push((await ask('faces/refuse', { faces: bad, person: p.id })).batch);
          node.replaceChildren(el('p', { class: 'muted' }, pill('ok', '\u2713', 'done'), ` ${p.name}: ${many(good.length, 'face')} confirmed${bad.length ? `, ${bad.length} taken off` : ''}.`)); undoNotice(`${p.name}: ${many(good.length, 'face')}`, done.filter(Boolean)); live.look();
        }));
        words();
        node.append(el('div', { class: 'checkHead' }, face(p), el('div', { class: 'grow' }, el('h2', {}, `Is this ${p.name}?`), el('p', { class: 'muted' }, [yours(p), p.years, count > faces.length ? `${faces.length} of ${count}` : ''].filter(Boolean).join(', '))), known.length ? el('div', { class: 'sureFaces' }, el('span', { class: 'small muted' }, 'This is surely them:'), known.map((f) => el('img', { src: pic.face(f.sha, f.face, f.turn), alt: `${p.name}, confirmed` }))) : null),
          el('ul', { class: 'faceTicks' }, faces.map((f) => faceTick(f, true, (on) => { if (on) off.delete(f.face); else off.add(f.face); words(); }))), el('div', { class: 'row' }, yes));
        return node;
      }));
      end.replaceChildren(!offset ? nothing(person ? 'No faces wait to be checked for this person.' : 'No guesses wait for an answer.', link('Name faces', 'faces', [], null, 'small')) : people.length === 10 ? button('Show more', more, 'quiet') : '');
    }
    host.append(box, end); await more();
  }

  page('faces', {
    title: 'Faces',
    async draw(host, mine) {
      await live.ready();
      const part = mine.parts[0], state = await ask('faces/state'); if (mine.gone) return undefined;
      const look = button('Look for faces now', async () => { await follow(await ask('faces/search')); if (!mine.gone) readRoute(true); }, 'small'), body = el('div', {});
      host.append(head('Faces', 'A face with a name puts that person in the photo, and the photo in their life.', state.available && state.waiting ? el('span', { class: 'row tight' }, el('span', { class: 'muted' }, `${many(state.waiting, 'photo')} not looked at yet`), look) : null));
      if (!state.available) host.append(el('div', { class: 'note warn' }, pill('warn', '!', 'not on this drive'), ' The tool that finds faces is missing. You can still mark faces by hand on each photo. ', link('About the tools', 'settings')));
      host.append(tabs('Faces', [[address('faces'), 'Who is this?', state.groups, !part], [address('faces', ['check']), 'Is this them?', state.suggested, !!part]]), body);
      if (part) { await checking(body, mine, part.startsWith('p-') ? part : null); return undefined; }
      return naming(body, mine, state);
    },
  });
})();
