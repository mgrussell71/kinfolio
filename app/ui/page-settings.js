// Settings: you, and the AI tools. Updates, the parts from others and appearance are in update.js, parts-list.js and app.js. #settings, and #settings/parts
'use strict';
(() => {
  // The guides are Markdown: headings, lists, tables, code and paragraphs are enough. Never as HTML text: only as nodes.
  function inline(line) { return line.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/).filter(Boolean).map((t) => (t[0] === '`' ? el('code', {}, t.slice(1, -1)) : t.startsWith('**') ? el('b', {}, t.slice(2, -2)) : /^\[.+\]\(/.test(t) ? t.slice(1, t.indexOf(']')) : t)); }
  function markdown(source) {
    const out = [], lines = source.split(/\r?\n/); let i = 0;
    while (i < lines.length) {
      const l = lines[i], h = /^(#+)\s+(.*)/.exec(l);
      if (/^```/.test(l)) { const code = []; while (++i < lines.length && !/^```/.test(lines[i])) code.push(lines[i]); i++; out.push(el('pre', {}, code.join('\n'))); } else if (h) { out.push(el(h[1].length < 2 ? 'h2' : 'h3', {}, inline(h[2]))); i++; } else if (/^\s*\|/.test(l)) {
        const rows = []; while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++].trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()));
        out.push(el('table', {}, rows.filter((r) => !r.every((c) => /^:?-+:?$/.test(c))).map((r, n) => el('tr', {}, r.map((c) => el(n ? 'td' : 'th', {}, inline(c)))))));
      } else if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
        const items = [], sorted = /^\s*\d/.test(l); while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) { if (/^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, '')); else items[items.length - 1] += ` ${lines[i].trim()}`; i++; }
        out.push(el(sorted ? 'ol' : 'ul', { class: 'dots' }, items.map((t) => el('li', {}, inline(t)))));
      } else if (l.trim()) { const p = []; while (i < lines.length && lines[i].trim() && !/^(#|```|\s*\||\s*([-*]|\d+\.)\s)/.test(lines[i])) p.push(lines[i++].trim()); if (p.length) out.push(el('p', {}, inline(p.join(' ')))); else i++; } else i++;
    }
    return out;
  }
  const guide = async (t) => { const g = await ask('tools/guide', { name: t.guide }); await dialog(t.title, () => el('div', { class: 'guide' }, markdown(g.text.replace(/^#\s.*\n/, ''))), 'wideBox'); };

  const TYPES2 = { text: ['photo', 'document'], handwriting: ['photo', 'document'], describe: ['photo'], speech: ['video', 'sound'] };

  // A tool on the internet: exactly what would be sent, by name, and a yes for just these. Returns their IDs, or nothing.
  function allow(t, tool) {
    return dialog('This tool uses the internet', (close) => {
      const list = el('ul', { class: 'dots' }), say = el('p', { role: 'status' }), send = button('Send these, this once', () => close(shown), 'change', { disabled: true }), others = button('Other ones', () => look(20)); let shown = [], offset = 0;
      async function look(by) {
        offset += by; send.disabled = true;
        const { items, total } = await ask('find/items', { filters: { types: TYPES2[t.job], pairs: false }, limit: 20, offset }), { items: sent } = items.length ? await ask('tools/will-send', { items: items.map((i) => i.sha) }) : { items: [] };
        shown = sent.map((s) => s.sha); list.replaceChildren(...sent.map((s) => el('li', {}, s.name, el('span', { class: 'muted' }, `, ${bytesText(s.bytes)}`)))); send.disabled = !shown.length; others.disabled = offset + 20 >= total;
        say.textContent = shown.length ? `Only ${shown.length === 1 ? 'this one' : `these ${shown.length}`}. What it has done before is left out.` : 'There is nothing to send.';
      }
      look(0).catch((e) => { say.textContent = e.message; });
      return [el('p', {}, `${tool.name} sends files to another computer. This is what would be sent, and nothing else:`), list, say, el('div', { class: 'row' }, send, others, button('Don\u2019t send anything', () => close(null)))];
    });
  }

  async function run(t) {
    const tool = t.tools[0], own = !TYPES2[t.job], what = { job: t.job, ...(own ? {} : { name: tool.name }) };
    if (!own && tool.online) { const items = await allow(t, tool); if (!items) return; Object.assign(what, { items, online: true }); }
    const j = await follow(await ask('tools/run', what)), r = j && j.result;
    if (r && !own) undoNotice(`${tool.name}: ${many(r.suggestions, 'suggestion')} for ${many(r.items, 'item')}`); else if (r) undoNotice(`${t.title}: done`);
    draw();
  }
  async function draw() {
    const { tools } = await ask('tools/status'); if (route.name !== 'settings') return;
    $('aiTools').replaceChildren(el('p', { class: 'muted' }, 'They work on this drive, without the internet. What they find is only ever a suggestion: people decide.'), ...tools.map((t) => el('div', { class: 'item' }, el('div', { class: 'what' }, el('span', { class: 'h' }, t.title), el('p', { class: 'muted small' }, t.tools.length ? t.tools.map((x) => [x.name, x.version, x.licence, x.online ? 'uses the internet' : ''].filter(Boolean).join(', ')).join('; ') : t.why), t.waiting ? el('p', { class: 'small' }, `${many(t.waiting, 'item')} not done yet`) : null),
      t.state === 'ready' ? pill('ok', '\u2713', 'ready') : pill('', '\u2013', t.state), t.state === 'ready' && t.waiting && t.job !== 'enhance' ? button('Do them now', () => run(t), 'small') : null,
      TYPES2[t.job] && t.tools.filter((x) => !x.online).length > 0 && t.tools.length > 1 ? button('Compare', () => compareTools(t), 'small') : null, t.guide ? button('How it works', () => guide(t), 'quiet small') : null)));
  }
  async function compareTools(t) {
    const offline = t.tools.filter((x) => !x.online), newer = offline.at(-1), j = await follow(await ask('tools/compare', { job: t.job, name: newer.name })), r = j && j.result; if (!r) return;
    const good = (x) => (x == null ? 'has not read these' : `${Math.round(x * 100)}% right`);
    await dialog('Old and new, compared', () => (r.items ? [el('p', {}, `Tried on ${many(r.items, 'item')} that people have checked already. Nothing was stored.`), el('table', {}, el('tr', {}, el('th', {}, 'Tool'), el('th', {}, 'How much of it was right')), el('tr', {}, el('td', {}, `${r.tool} (tried now)`), el('td', {}, good(r.new))), el('tr', {}, el('td', {}, 'The tool before it'), el('td', {}, good(r.old))))] : [el('p', {}, 'There is nothing yet that a person has checked, so the tools can\u2019t be compared. Correct a few texts first.')]));
  }

  let howMany = 5;
  async function recent() {
    const { changes } = await ask('many/recent'); if (route.name !== 'settings') return;
    $('recent').replaceChildren(...(changes.length ? [...changes.slice(0, howMany).map((c) => el('div', { class: 'item' }, el('div', { class: 'what' }, el('b', {}, c.label || 'A change'), el('p', { class: 'muted small' }, [many(c.count, 'answer'), c.by, day(c.at), c.undone ? 'undone' : ''].filter(Boolean).join(', '))), c.undone ? button('Do it again', async () => { await undoBatch(c.batch, true); await recent(); live.look(); }, 'small') : button('Undo', async () => { await undoBatch(c.batch); await recent(); live.look(); }, 'undo small'))), changes.length > howMany ? el('div', { class: 'row' }, button('Show more', async () => { howMany += 15; await recent(); }, 'quiet')) : ''] : [el('p', { class: 'empty' }, 'No changes of many items yet.')]));
  }

  page('settings', {
    title: 'Settings',
    async draw(host, mine) {
      const you = (n) => $('you').replaceChildren(formRow('You are', el('div', { class: 'row' }, el('b', {}, n.by || (n.looking ? 'Just looking' : 'Not known yet')), button('Change', () => whoDialog(false, true))), n.me ? `In the tree: ${n.me.name}` : 'Not linked to anybody in the tree.'));
      you(live.now);
      // First the parts: one that isn't on this drive may be why the archive can't be opened
      const parts = partsList.draw().then(() => { if (mine.parts[0] === 'parts' && !mine.gone) $('parts').scrollIntoView({ block: 'start' }); });
      const waits = () => { for (const id of ['aiTools', 'recent']) if (!$(id).childElementCount) $(id).replaceChildren(el('p', { class: 'muted' }, live.now.state === 'failed' ? 'Not known while the archive can\u2019t be opened.' : 'The archive is still opening.')); };
      waits(); await parts; if (mine.gone) return;
      Promise.resolve(live.ready()).then(async () => { if (mine.gone) return; you(live.now); await Promise.all([draw(), recent()]); if (mine.parts[0] === 'parts' && !mine.gone) $('parts').scrollIntoView({ block: 'start' }); }, waits).catch((e) => { if (!mine.gone) banner(e.message); });
    },
  });
})();
