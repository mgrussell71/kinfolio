// This drive, the other copies, health, repair and merging. #drives
'use strict';
(() => {
  let draft = null, focusBack = false;        // what was being typed when a job ended and the page was drawn again
  const DO = { copy: 'The copy', check: 'The check', repair: 'The repair', merge: 'The merge', rebuild: 'The index', viewer: 'The start page and the Viewer' };
  const damage = (list) => (list || []).map((d) => (typeof d === 'string' ? { file: d } : { file: d.name || d.file || d.path || d.sha, why: d.why || d.path || '' }));

  // How a job ended, in a few plain sentences
  function report(j) {
    const r = j.result || {}, bad = [], lines = []; let good = true;
    if (j.kind === 'copy') {
      good = !!r.finished; lines.push(good ? `The new copy is complete: ${many(r.files || 0, 'file')}, ${bytesText(r.bytes)}${r.skipped ? `. ${many(r.skipped, 'file')} ${r.skipped === 1 ? 'was' : 'were'} there already` : ''}.` : 'The copy isn\u2019t complete yet. Make it again to the same folder: it goes on where it stopped.');
      if ((r.damaged || []).length) { good = false; bad.push(problemList(damage(r.damaged), `${many(r.damaged.length, 'original')} damaged here, so not copied`)); }
      bad.push(problemList(r.problems, `${many((r.problems || []).length, 'file')} could not be copied`)); if (good) lines.push(`It is in ${r.folder}. There, START HERE says how to open it, on any computer.`);
    } else if (j.kind === 'check') {
      good = !!r.ok; lines.push(good ? `All ${many(r.items || 0, 'item')} are here and ${r.full === false ? 'have the right size' : 'every one was read and is good'}.` : 'Something is wrong on this drive. Repair it from another copy.');
      bad.push(problemList(damage(r.missing), `${many((r.missing || []).length, 'original')} missing`), problemList(damage(r.damaged), `${many((r.damaged || []).length, 'original')} damaged`));
      if (r.facts && r.facts.damaged.length) bad.push(el('p', {}, `${many(r.facts.damaged.length, 'file')} with what is known can\u2019t be read completely. Repair takes it from another copy.`));
      if (r.viewing_missing) lines.push(`${many(r.viewing_missing, 'viewing copy is', 'viewing copies are')} missing. Repair takes them from another copy.`);
    } else if (j.kind === 'repair') {
      good = !!r.ok; const came = [r.repaired ? `${many(r.repaired, 'original')} put back` : '', r.new ? `${many(r.new, 'new item')} came along from the other drive` : '', r.facts ? `${many(r.facts, 'file')} with what is known put right` : '', r.viewing ? `${many(r.viewing, 'viewing copy', 'viewing copies')} put back` : ''].filter(Boolean);
      lines.push(came.length ? `${came.join(', ')}.` : 'There was nothing that needed to be put back.'); if (good) lines.push('Everything is here now.');
      bad.push(problemList(r.still, 'Still missing or damaged. Try another copy'), problemList(r.problems, 'Could not be read'));
    } else if (j.kind === 'merge') {
      const sides = [['here', 'this drive'], ['there', 'the other drive']].map(([n, name]) => ({ name, bad: [], ...(r.health || {})[n] })).map((s) => ({ ...s, bad: [...(s.missing || []).map((d) => ({ file: d.name, why: 'missing' })), ...(s.damaged || []).map((d) => ({ file: d.name, why: 'damaged' }))] }));
      const hurt = sides.filter((s) => s.bad.length), unread = sides.filter((s) => s.ok === null), known = new Set(sides.flatMap((s) => [...(s.missing || []), ...(s.damaged || [])]).map((d) => d.sha)), rest = (r.problems || []).filter((p) => !p.sha || !known.has(p.sha));
      good = !rest.length && !hurt.length; lines.push(`Both drives ${hurt.length ? 'know' : 'are'} the same now. ${many(r.items_here || 0, 'item')} came here, ${many(r.items_there || 0, 'item')} went there.`);
      if (r.settle_new) bad.push(el('p', {}, pill('warn', '!', `${many(r.settle_new, 'answer')} to be settled`), ' You and the other drive say something different. Both are kept. ', link('Settle them', 'review', ['settle'])));
      bad.push(...hurt.map((s) => problemList(s.bad, `Not good on ${s.name}: ${many(s.bad.length, 'original')}`)));
      if (hurt.length) bad.push(el('p', {}, `Press Repair ${hurt.length > 1 ? 'on both drives' : hurt[0].name === 'this drive' ? 'below' : 'on that drive'} and choose a copy where they are good.`));
      if (unread.length) bad.push(el('p', {}, pill('', '\u2013', 'not all read'), ` Nobody has read every original on ${unread.map((s) => s.name).join(' and ')} yet, so nothing is known about their health. To be certain, press Full check ${unread.length > 1 ? 'on each of them' : 'there'}.`));
      bad.push(problemList(rest, 'Could not be done'));
    } else lines.push(j.kind === 'rebuild' ? `The index is made again, for ${many(r.items || 0, 'item')}.` : `Written, with ${many(r.items || 0, 'item')}.`);
    if (j.state === 'stopped') {      // a merge that was stopped after the merge itself still says what it did
      good = false;
      if (j.kind === 'merge' && j.result) lines.push('What comes after it was stopped: the start page and the Viewer may be older than the archive.');
      else { lines.splice(0, lines.length, j.kind === 'check' ? 'Stopped before the end, so it says nothing about the drive yet.' : 'Stopped. Start it again to go on where it was.'); bad.length = 0; }
    }
    return el('div', { class: `note ${good ? 'ok' : 'warn'}` }, good ? pill('ok', '\u2713', DO[j.kind] || j.name) : pill('warn', '!', DO[j.kind] || j.name), lines.map((l) => el('p', {}, l)), bad, el('div', { class: 'row' }, button('Close', async (e) => { const box = e.target.closest('.note'); await ask('jobs/forget', { id: j.id }); box.remove(); }, 'quiet small')));
  }

  const health = (h) => (!h ? pill('', '\u2013', 'never checked') : h.ok ? pill('ok', '\u2713', `good, checked ${day(h.at)}${h.full === false ? ' (quickly)' : ''}`) : pill('bad', '\u2715', `damaged, checked ${day(h.at)}`));
  const other = () => folderDialog('Where is the other KinFolio?', { archive: true });

  async function describe(c) {
    await dialog(c.here ? 'About this drive' : `About ${c.name}`, (close) => {
      const boxes = { name: text('Name', c.name || '', { placeholder: 'Ruth\u2019s drive' }), holder: text('Who has it', c.holder || ''), where: text('Where it is', c.where || '', { placeholder: 'in the desk, at Ruth\u2019s' }), note: text('Note', c.note || '') };
      return [field('Name', boxes.name), field('Who has it', boxes.holder), field('Where it is', boxes.where, 'So the family can find it, also in many years.'), field('Note', boxes.note), el('div', { class: 'row' }, button('Save', async () => { await ask('drives/describe', { copy: c.id, ...Object.fromEntries(Object.entries(boxes).map(([k, b]) => [k, b.value.trim()])) }); close(); readRoute(true); }, 'change'), button('Cancel', () => close()),
        c.here ? null : button('This copy doesn\u2019t exist any more', async () => { if (await sure(`Take ${c.name} off the list?`, 'Only when it is lost, broken or thrown away. The drive itself is not touched.', 'Take it off')) { await ask('drives/retire', { copy: c.id }); close(); readRoute(true); } }, 'quiet'))];
    });
  }
  async function makeCopy(d) {
    const folder = await folderDialog('Where should the copy go?', { make: true }); if (!folder) return;
    await dialog('Make a copy', (close) => {
      const name = text('Name', '', { placeholder: 'Omar\u2019s drive' }), holder = text('Who gets it'), where = text('Where it will be');
      return [el('p', {}, 'Everything goes along: the photos, what is known about them, the program and the Viewer. The copy is as good as this one.'), el('p', {}, 'To ', el('b', {}, folder), `. It needs about ${bytesText(d.used * 1.3 + d.program)}.`), field('Name of the copy', name), field('Who gets it', holder), field('Where it will be', where),
        el('div', { class: 'row' }, button('Make the copy', async () => { await ask('drives/copy', { folder, name: name.value.trim(), holder: holder.value.trim(), where: where.value.trim() }); close(); await live.look(); }, 'change'), button('Cancel', () => close()))];
    });
  }
  async function merge() {
    const folder = await other(); if (!folder) return;
    const m = await ask('drives/merge-look', { folder });
    await dialog(`Merge with ${m.name || 'the other drive'}`, (close) => {
      const own = el('input', { type: 'checkbox' });
      const go2 = button('Merge the two', async () => { if (!m.same_family && !own.checked) throw new Error('Tick the box first, if you are sure.'); await ask('drives/merge', { folder }); close(); await live.look(); }, 'change');
      return [el('p', {}, 'Afterwards both drives have everything: the photos and papers, and all names, dates, places and stories. Nothing is replaced: when they say something different, both answers stay until somebody settles it.'),
        el('ul', { class: 'mergeLook' }, el('li', {}, el('b', {}, m.only_there.toLocaleString()), ` only there: they come here${m.only_there ? ` (${bytesText(m.bytes_to_here)})` : ''}`), el('li', {}, el('b', {}, m.only_here.toLocaleString()), ` only here: they go there${m.only_here ? ` (${bytesText(m.bytes_to_there)})` : ''}`), el('li', {}, el('b', {}, m.both.toLocaleString()), ' on both')),
        m.same_family ? null : el('div', { class: 'note warn' }, pill('warn', '!', 'Another family\u2019s archive?'), ' These two never came from the same drive. After a merge everything is on both, and that can\u2019t be undone.', el('label', { class: 'row' }, own, 'Yes, these belong together')), m.room ? null : el('p', { class: 'error' }, 'There isn\u2019t enough room for this.'), el('div', { class: 'row' }, go2, button('Cancel', () => close()))];
    });
  }

  page('drives', {
    title: 'Drives',
    async draw(host, mine) {
      await live.ready();
      const d = await ask('drives/list'), v = await ask('viewer/state').catch((e) => ({ problem: e.message })); if (mine.gone) return undefined;
      const running = jobRows('bigJob', 'Leave the drives connected. You can go on using KinFolio.'), done = el('div', {}), back = el('textarea', { class: 'prose', rows: 4, 'aria-label': 'If found, please return to', placeholder: 'Ruth Vale\n1 Harbour Road, Penhallow' }, draft ?? d.return_to ?? '');
      const card = (c) => el('div', { class: `drive ${c.here ? 'here' : ''}` }, el('div', { class: 'row between' }, el('h2', {}, c.name || 'A copy'), c.here ? pill('ok', '\u25CF', 'this one') : null), el('p', {}, c.holder ? el('b', {}, c.holder) : el('span', { class: 'muted' }, 'Nobody said who has it'), c.where ? `, ${c.where}` : ''), c.note ? el('p', { class: 'muted' }, c.note) : null, el('p', {}, health(c.health)), el('p', { class: 'muted small' }, c.merged ? `Last merged ${day(c.merged.at)}` : c.made ? `Made ${day(c.made)}` : ''), button('Change', () => describe(c), 'small'));
      const deed = (title, words, ...acts) => el('section', { class: 'deed' }, el('h2', {}, title), el('p', {}, words), el('div', { class: 'row' }, acts));
      const last = d.last_check;
      host.append(head('Drives', 'Each copy holds the whole archive. Two or three, in different houses, keep the family\u2019s memory safe.'), running.node, done, el('div', { class: 'drives' }, d.copies.map(card)),
        d.copies.length < 2 ? el('div', { class: 'note warn' }, pill('warn', '!', 'The only copy'), ' If this drive breaks, everything is gone. Make a copy for somebody else in the family.') : '',
        el('div', { class: 'deeds' }, deed('Make a copy', `Another full drive, for somebody in the family. The photos and papers here take ${bytesText(d.used)}, the program and its tools ${bytesText(d.program)}.`, button('Make a copy', () => makeCopy(d), d.copies.length < 2 ? 'strong' : '')),
          deed('Merge', 'Connect another copy of KinFolio, and both end up with everything that either of them has.', button('Merge with another drive', merge)),
          deed('Check', last ? `Last checked ${day(last.finished)}: ${last.ok ? 'all good' : 'something was wrong'}. A full check reads every file; that can take hours on a large drive.` : 'Is every photo still here and unharmed? A full check reads every file; that can take hours on a large drive.', button('Full check', async () => { await ask('drives/check', { full: true }); await live.look(); }), button('Quick check', async () => { await ask('drives/check', { full: false }); await live.look(); }, 'quiet')),
          deed('Repair', 'Puts back what is missing or damaged here, from another copy.', button('Repair from another copy', async () => { const folder = await other(); if (folder && await sure('Repair this drive?', `What is missing or damaged here is taken from ${folder}. What is good stays as it is. What only that drive knows comes along.`, 'Repair')) { await ask('drives/repair', { folder }); await live.look(); } }))),
        el('div', { class: 'cols' }, el('section', {}, el('h2', {}, 'If found, please return to'), el('p', { class: 'muted' }, 'A text file in the root of the drive, for whoever finds it.'), back, el('div', { class: 'row' }, button('Save', async () => { await ask('drives/return', { text: back.value.trim() }); draft = null; d.return_to = back.value.trim(); undoNotice('Written on the drive'); }, 'change'))),
          el('section', {}, el('h2', {}, 'Start page and Viewer'), el('p', {}, 'For a Mac, Linux, or any computer where KinFolio can\u2019t run. The start page, START HERE, says how to open this drive. The Viewer shows the archive in any browser, to look only.'), v.written ? el('div', { class: 'row' }, button('Open the start page', () => ask('viewer/open', { page: 'start' })), button('Open the Viewer', () => ask('viewer/open', { page: 'viewer' }))) : null,
            el('p', {}, v.problem ? v.problem : v.written ? [v.changed ? pill('', '\u2013', 'your latest changes aren\u2019t in it yet') : pill('ok', '\u2713', 'up to date'), ` Written ${day(v.written)}, with ${many(v.items || 0, 'file')}. KinFolio keeps them up to date by itself, a few minutes after your last change.`] : pill('warn', '!', 'not written yet')), el('div', { class: 'row' }, button(v.written ? 'Write them again now' : 'Write them now', async () => { await ask('viewer/write'); await live.look(); }, v.written ? 'quiet small' : ''))),
          el('section', {}, el('h2', {}, 'If something looks wrong'), el('p', {}, 'Lists or counts that can\u2019t be right? The index can be made again from what is stored. Nothing is lost by it.'), button('Make the index again', async () => { await ask('drives/rebuild'); await live.look(); }))));
      draft = null; if (focusBack) { focusBack = false; back.focus(); }
      let state = null;
      const follows = (s) => {
        const mineJobs = (s.jobs || []).filter((j) => DO[j.kind]), now = mineJobs.filter((j) => ['waiting', 'running', 'stopping'].includes(j.state));
        running.set(now);
        const over = mineJobs.filter((j) => ['done', 'stopped'].includes(j.state)), mark2 = over.map((j) => j.id).join();
        if (state !== null && over.some((j) => !state.split(',').includes(j.id))) { draft = back.value !== (d.return_to || '') ? back.value : null; const typing = document.activeElement === back; readRoute(true); if (typing) focusBack = true; return; }     // the cards have changed as well
        if (state === null) done.replaceChildren(...over.filter((j) => j.kind !== 'viewer').reverse().filter((j, i, those) => those.findIndex((o) => o.kind === j.kind) === i && !(j.kind === 'check' && those.slice(0, i).some((o) => o.kind === 'repair'))).map(report));      // the last of each kind; a check from before a repair is no longer true
        state = mark2;
      };
      const off = live.on(follows); follows(live.now); live.look(); return off;
    },
  });
})();
