// Quick tags: the keys 1 to 9, each with a tag, for Photos and Papers and wherever items are ticked. DESIGN.md section 3.
//   const rack = rackBar({ grid: g, after(done) {...} });  host.append(rack.node);  return rack.off      on leaving the page
//   rack.look(items)     puts the small numbers on their pictures: which keys' tags they have
//   rack.at()            something else is ticked or in focus
// Without a grid, item: () => sha says which one it is about.
'use strict';
const rackBar = (() => {
  const CHOICES = [['in', 'in it'], ['wrote', 'wrote it'], ['about', 'it is about them']], done = [];      // done: what was put on with the keys, on whatever page, for Ctrl+Z

  // What goes on this key? Answers true when it changed.
  function fill(number, now) {
    return dialog(`Key ${number}`, (close) => {
      let role = now && now.change.kind === 'person' ? now.change.key.split('/')[1] : 'in'; const date = text('Date', now && now.change.kind === 'date' ? now.label : '', { placeholder: 'summer 1978' });
      const put = async (change) => { await ask('rack/set', { number, change }); close(true); }, typed = act(() => { if (!date.value.trim()) throw new Error('Type a date first.'); return put({ kind: 'date', value: date.value.trim() }); });
      date.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); typed(e); } });
      return [el('p', { class: 'muted' }, now ? ['Now: ', el('b', {}, now.label), '.'] : 'Choose a tag. Then pressing this number puts it on what is ticked, or on the picture in focus.'),
        field('Person, place, event or album', picker({ kinds: ['person', 'place', 'event', 'group'], label: 'What goes on this key?', placeholder: 'Type a name', make: true, clear: false, onpick: async (it) => { const id = await made(it); await put({ kind: it.kind, key: it.kind === 'person' ? `${id}/${role}` : id }); } }).node),
        field('A person is', seg('A person is', CHOICES, role, (v) => { role = v; })), field('Or a date', el('div', { class: 'row tight' }, date, button('Put the date on this key', typed)), DATES),
        el('div', { class: 'row' }, now ? button('Empty this key', () => put(null)) : null, button('Cancel', () => close()))];
    });
  }

  return function rackBar({ grid: g, item, after = () => {} }) {
    let rack = Array(9).fill(null), line = Promise.resolve(); const has = new Map();
    const row = el('div', { class: 'f-keys', role: 'group', 'aria-label': 'The keys 1 to 9' }), says = el('span', { class: 'hint f-on', role: 'status' }), box = el('details', { class: 'f-rack', open: prefs.get('rackOpen', innerWidth > 700 ? 1 : 0) == 1, ontoggle: () => prefs.set('rackOpen', box.open ? 1 : 0) }, el('summary', {}, 'Quick tags'), says, row), node = el('div', { class: 'f-quick' });
    // Until somebody wants them: one line, and the keys do nothing
    const start = el('p', { class: 'row tight f-start' }, el('span', {}, 'Tag faster with the number keys'), button('Set up', async () => { rack = (await ask('rack/start')).rack; prefs.set('rackOpen', 1); box.open = true; node.replaceChildren(box); await look(); const k = row.querySelector('button'); if (k) k.focus({ preventScroll: true }); }, 'small', { title: 'Nine keys, each with a person, place, event, album or date. KinFolio fills in what you use most; you can change each of them.' }));
    const one = () => (item ? item() : g.count ? null : g.at), shas = () => (item ? [item()] : g.loaded.map((i) => i.sha));

    function draw() {
      const held = row.contains(document.activeElement) ? document.activeElement.dataset.key : null, now = one() ? has.get(one()) || [] : [];
      row.replaceChildren(...rack.map((r, i) => el('span', { class: `f-key ${r ? '' : 'vacant'} ${now.includes(i + 1) ? 'on' : ''}` },
        el('button', { type: 'button', 'data-key': `k${i}`, title: r ? `${r.label}: put it on, or take it off again` : 'Choose a tag for this key', 'aria-label': r ? `${i + 1}: ${r.label}${now.includes(i + 1) ? ', it has this' : ''}` : `${i + 1}: empty, choose a tag`, onclick: () => press(i) }, el('kbd', {}, i + 1), el('span', { class: 'grow' }, r ? r.label : '+'), now.includes(i + 1) ? el('span', { 'aria-hidden': 'true' }, '\u2713') : null),
        r ? el('button', { type: 'button', class: 'quiet f-change', 'data-key': `c${i}`, 'aria-label': `Change key ${i + 1}, ${r.label}`, title: 'Another tag for this key', onclick: () => choose(i) }, '\u2026') : null)));
      if (held) { const b = row.querySelector(`[data-key="${held}"]`); if (b) b.focus({ preventScroll: true }); }
      const i = !item && one() && g.loaded.find((x) => x.sha === one());
      const words = item ? 'A number puts its tag on this one. Again takes it off.' : g.count ? `A number puts its tag on the ${g.count.toLocaleString()} ticked. Again takes it off.` : i ? `A number puts its tag on ${i.title || i.name}. Again takes it off.` : 'Tick pictures, or go to one with the arrow keys. Then press a number.';
      if (says.textContent !== words) says.textContent = words;
    }
    const mark = (these) => { if (g) for (const s of these) { const t = g.node.querySelector(`[data-sha="${s}"]`), n = has.get(s) || []; if (!t) continue; let b = t.querySelector('.f-has'); if (!n.length) { if (b) b.remove(); continue; } if (!b) { b = el('span', { class: 'f-has' }); t.append(b); } b.replaceChildren(el('span', { class: 'skip' }, `Has the tag of key ${n.join(', ')}`), ...n.map((x) => el('kbd', { 'aria-hidden': 'true' }, x))); } };
    async function look(items) {      // in parts of 500
      const those = (items || shas()).map((i) => i.sha || i);
      if (rack.some(Boolean)) for (let n = 0; n < those.length; n += 500) { const part = those.slice(n, n + 500), got = (await ask('rack/has', { items: part })).has; for (const s of part) has.set(s, got[s] || []); mark(part); }
      else { for (const s of those) has.delete(s); mark(those); }
      draw();
    }
    const choose = async (i) => { try { if (await fill(i + 1, rack[i])) { rack = (await ask('rack/list')).rack; await look(); } } catch (e) { banner(e.message); } };

    // What was ticked or in focus when the key went down is what gets the tag, also when another key follows at once
    function press(i) {
      const r = rack[i]; if (!r) { choose(i); return; }
      const target = one() ? { items: [one()] } : g && g.count ? g.fixed() : null;
      if (!target) { undoNotice('Tick pictures first, or go to one with the arrow keys'); return; }
      line = line.then(async () => { banner(); await put(r, await target); }).catch((e) => banner(e.message));
    }
    async function put(r, choice) {
      let plan = await ask('many/plan', { ...choice, changes: [r.change] });
      if (plan.job) { const j = await follow(plan); if (!j || j.state !== 'done') return; plan = j.result; }
      const off = !plan.new && !plan.different_count, change = off ? { ...r.change, no: true } : r.change, what = off ? `Not ${r.label}` : r.label;
      const apply = async (different) => { let got = await ask('many/apply', { ...choice, changes: [change], label: what, different }); if (got.job) { const j = await follow(got); if (!j || j.state !== 'done') return null; got = j.result; } if (got.batch) done.push({ batch: got.batch, choice, label: what }); return got; };
      const tell = (got, batches) => {
        undoNotice(got.changed ? `${r.label}: ${off ? 'taken off' : 'on'} ${many(got.changed, 'item')}` : `${r.label}: nothing changed`, batches, back(batches, choice));
        if (!got.left) return;
        $('notice').insertBefore(el('span', {}, `${got.left.toLocaleString()} left as ${got.left === 1 ? 'it was: it has' : 'they were: they have'} another answer`), $('notice').lastChild);
        $('notice').insertBefore(button('Change that too', async () => { const more = await apply('replace'); if (more) { tell({ ...more, left: 0 }, [...batches, more.batch].filter(Boolean)); await seen(choice); } }, 'small'), $('notice').lastChild); clearTimeout(noticeEnds);
      };
      const got = await apply('leave'); if (!got) return;
      tell(got, [got.batch].filter(Boolean)); await seen(choice);
    }
    const back = (batches, choice) => async () => { for (const b of batches) { const n = done.findIndex((d) => d.batch === b); if (n >= 0) done.splice(n, 1); } if (off_) readRoute(true); else await seen(choice); };      // the notice stays when somebody goes to another page
    async function seen(choice) { live.look(); if (off_) return; const those = choice && choice.items && choice.items.length < 500 ? choice.items : null; await look(those); await after(those); }
    // Ctrl+Z takes back the last press, and then the one before
    const undo = () => { line = line.then(async () => { const d = done.pop(); if (!d) return; await undoBatch(d.batch); undoNotice(`Undone: ${d.label}, ${many(d.choice.items ? d.choice.items.length : 0, 'item')}${done.length ? '. Ctrl+Z once more takes back the one before' : ''}`.replace(', 0 items', '')); await seen(d.choice); }).catch((e) => banner(e.message)); };

    let off_ = false; const quiet = () => document.querySelector('dialog[open]') || tourAt >= 0;
    const stop = keys((e) => { if (/^[1-9]$/.test(e.key) && !e.repeat && !e.shiftKey && box.isConnected && box.open) { e.preventDefault(); press(Number(e.key) - 1); } });
    const z = (e) => { if (e.key.toLowerCase() === 'z' && e.ctrlKey && !e.shiftKey && !e.altKey && !quiet() && done.length && !e.target.closest('textarea, select, input:not([type=checkbox], [type=radio])')) { e.preventDefault(); undo(); } };
    document.addEventListener('keydown', z);
    ask('rack/list').then((got) => { rack = got.rack; node.replaceChildren(got.ready ? box : start); draw(); return look(); }).catch((e) => banner(e.message)); draw();
    return { node, look: (items) => look(items).catch((e) => banner(e.message)), at: draw, off() { off_ = true; stop(); document.removeEventListener('keydown', z); } };
  };
})();
