// Adding a folder, and family trees. #add
'use strict';
(() => {
  const TYPE = { photo: ['photo', 'photos'], video: ['video', 'videos'], document: ['paper', 'papers'], sound: ['sound recording', 'sound recordings'], tree: ['family tree file', 'family tree files'] };
  const kinds = (t, trees) => ({ ...t, document: ((t || {}).document || 0) - (trees || 0), tree: trees });
  const byType = (t) => Object.entries(t || {}).filter(([, n]) => n).map(([k, n]) => many(n, ...(TYPE[k] || [k, k]))).join(', ');
  const bytes = (b) => (b >= 1e12 ? `${(b / 1e12).toFixed(1)} TB` : b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b >= 1e6 ? `${Math.round(b / 1e6)} MB` : `${Math.max(1, Math.round((b || 0) / 1e3))} KB`);
  window.bytesText = bytes;
  const problems = (those, title) => (those && those.length ? el('details', { open: those.length < 6 }, el('summary', {}, title), el('ul', { class: 'problems' }, those.slice(0, 200).map((p) => el('li', {}, el('b', {}, p.file || p.name || p.path || p.sha || ''), ` ${p.why || ''}`)))) : null);
  window.problemList = problems;

  const namesOf = (title, those) => el('details', {}, el('summary', {}, title), el('p', { class: 'muted small' }, those.slice(0, 300).map((p) => p.name || 'No name').join(', ') + (those.length > 300 ? ` and ${(those.length - 300).toLocaleString()} more` : '')));

  const missingFiles = (m) => (m && m.missing.length ? el('details', { open: m.missing.length < 6 }, el('summary', {}, `${many(m.missing.length, 'file')} can\u2019t be found`), el('p', { class: 'muted small' }, m.missing.join(', '))) : null);

  // First what would happen. t: { sha } in the archive, or { path } on this PC. Returns what to go on with, or nothing.
  async function bringDialog(t, into, folder) {
    const r = await (t.path ? ask('tree/open', { path: t.path, media: folder, into }) : ask('tree/look', { sha: t.sha, into })), other = !r.newer && r.trees[0], m = r.media;
    if (!r.newer && !other && !t.path) return {};
    const pictures = (close) => (m ? [m.found ? el('p', {}, el('b', {}, many(m.found, 'picture or paper', 'pictures and papers')), ` come along, ${bytes(m.bytes)}, about ${many(m.people, 'person', 'people')}. What is here already is skipped.`) : null,
      m.missing.length ? el('div', { class: 'note warn' }, pill('warn', '!', `${many(m.files - m.found, 'picture or paper', 'pictures and papers')} can\u2019t be found`), ' RootsMagic keeps them in a folder beside the tree file. ', missingFiles(m), button('Choose their folder', () => close('folder'))) : null] : []);
    const gone = r.dropped.length + r.left_out.length, numbers = r.newer && gone > r.before * .25 && r.new > r.people * .25;
    const most = r.newer && !numbers && r.dropped.length + r.left_out.length > r.before * .3, line = (n, words) => (n ? el('li', {}, el('b', {}, n.toLocaleString()), ` ${words}`) : null);
    const go = await dialog(r.newer ? 'Update your family tree?' : 'A new family tree?', (close) => (!r.newer && !other ? [el('p', {}, `This file has ${many(r.people, 'person', 'people')} and ${many(r.families, 'family', 'families')}.`), pictures(close), el('div', { class: 'row' }, button('Bring it in', () => close('yes'), 'change'), button('Cancel', () => close()))] : r.newer ? [
      el('p', {}, `This file has ${many(r.people, 'person', 'people')}. Your tree has ${r.before.toLocaleString()} from the earlier file.`),
      el('ul', {}, line(r.new, 'new'), line(r.changed, 'with changes'), line(r.dropped.length, 'dropped: not in this file any more'), line(r.left_out.length, 'not in this file any more, but you worked on them: you will be asked'), line(r.clashes, r.clashes === 1 ? 'answer that differs from yours: you will be asked' : 'answers that differ from yours: you will be asked')),
      r.dropped.length ? namesOf('Who is dropped?', r.dropped) : null,
      numbers ? el('div', { class: 'note warn' }, pill('warn', '!', 'Many people are both new and gone'), ' Perhaps the other program gave everybody a new number, and KinFolio doesn\u2019t know them again. Better cancel, and export from the same tree as before.') : null,
      most ? el('div', { class: 'note warn' }, pill('warn', '!', 'That is a large part of your tree'), ' Is this the whole family tree, and not only one branch?') : null,
      pictures(close), el('p', { class: 'muted' }, 'People you added yourself stay. You can take it all back afterwards.'), el('div', { class: 'row' }, button('Update the tree', () => close('yes'), 'change'), button('Cancel', () => close()))]
      : [el('p', {}, `KinFolio doesn\u2019t recognise this as a newer version of \u201C${other.name}\u201D: too few people are the same.`), pictures(close), el('div', { class: 'row' }, button('It replaces that one', () => close('into'), 'change'), button('It is another family', () => close('yes')), button('Cancel', () => close()))]));
    if (go === 'folder') { const got = await folderDialog('Where are the pictures?', { start: folder || t.path.replace(/[\\/][^\\/]*$/, '') }); return bringDialog(t, into, got || folder); }
    return go === 'into' ? bringDialog(t, other.id, folder) : go ? { into, media: folder } : undefined;
  }

  // What a family tree file changed, with its undo, and people who are now there twice
  function treeReport(r, done) {
    const m = r.media, box = el('div', { class: 'note ok' }, pill('ok', '\u2713', r.newer ? 'The newer family tree is in' : 'The family tree is in'), el('p', {}, [many(r.people, 'person', 'people'), many(r.families, 'family', 'families'), r.new ? `${r.new.toLocaleString()} new` : '', r.changed ? `${r.changed.toLocaleString()} changed` : ''].filter(Boolean).join(', '), '. Your tags and stories stayed as they were.'),
      m ? el('p', {}, `${many(m.linked, 'picture or paper', 'pictures and papers')} linked to the people they are about, ${m.added.toLocaleString()} of them new.`) : null, missingFiles(m), m ? problems(m.problems, `Left out or can\u2019t be shown: ${many(m.problems.length, 'file')}`) : null,
      r.dropped.length ? namesOf(`${many(r.dropped.length, 'person', 'people')} dropped: not in the newer file any more`, r.dropped) : null,
      r.left_out.length || r.clashes ? el('p', {}, el('b', {}, `${(r.left_out.length + r.clashes).toLocaleString()} to check`), ': you worked on these yourself. ', link('Check them', 'review', ['tree'], null, 'go')) : null,
      (r.same_name || []).map((s) => { const line = el('div', { class: 'row' }, el('span', {}, el('b', {}, s.name), ' is there twice: once made by hand, once from the file.'), button('The same person: join them', async () => { const done = await ask('person/join', { extra: s.extra, keep: s.keep }); line.replaceChildren(pill('ok', '\u2713', `${s.name} is one person now`)); undoNotice(`${s.name} is one person now`, done.batch); live.look(); }, 'change small'), button('Two people', () => line.remove(), 'small')); return line; }),
      el('div', { class: 'row' }, link('See the tree', 'tree', [], null, 'go'), r.batch ? button('Take it out again', async () => { await undoBatch(r.batch); box.replaceChildren(`The family tree was taken out again.${m ? ' The pictures themselves stay in the archive.' : ''}`); await done(); live.look(); }, 'undo') : null, button('Close', async () => { await done(); box.remove(); }, 'quiet')));
    return box;
  }

  page('add', {
    title: 'Add',
    async draw(host, mine) {
      await live.ready();
      const path = text('Folder', '', { placeholder: 'E:\\Photos', class: 'grow' }), seen = el('div', { role: 'status' }), running = jobRows('bigJob', 'You can go on using KinFolio meanwhile. After a stop, what was added stays.'), unfinished = el('div', {}), report = el('div', {}), nextUp = el('div', {}), brought = el('div', { 'aria-live': 'polite' }), trees = el('div', {}), before = el('div', {});
      const look = async () => {
        const f = await ask('import/look', { folder: path.value.trim() }); if (mine.gone) return;
        path.value = f.folder; const some = Object.values(f.by_type).reduce((s, n) => s + n, 0) + f.trees;
        seen.replaceChildren(f.kinfolio ? el('div', { class: 'note warn' }, pill('warn', '!', 'This is another KinFolio'), ' To bring two drives together, use Merge: then names and stories come along too. ', link('Drives', 'drives')) : '',
          some ? el('div', { class: 'found' }, el('p', { class: 'lead' }, el('b', {}, `${f.more ? 'More than ' : ''}${byType({ ...f.by_type, tree: f.trees })}`), `, ${bytes(f.bytes)}`), f.other ? el('details', { class: 'a-left' }, el('summary', {}, `${f.more ? 'At least ' : ''}${many(f.other, 'other file')} will be left out`), el('ul', { class: 'problems' }, f.left.map((p) => el('li', {}, el('b', {}, p.name), `: ${p.why}`))), f.more || f.other > f.left.length ? el('p', { class: 'muted small' }, f.more ? 'This is a large folder, so only a part was looked at. After the import you see all of them.' : `and ${(f.other - f.left.length).toLocaleString()} more`) : null) : null, el('div', { class: 'row' }, button('Import', () => start(f.folder), 'change big'), el('span', { class: 'hint' }, 'Copies are made. Nothing in that folder is changed. What is already here is skipped.')))
            : el('p', { class: 'empty' }, 'There are no photos, videos or papers in this folder.'));
      };
      const start = async (folder) => { await ask('import/start', { folder }); seen.replaceChildren(); path.value = ''; await live.look(); };
      path.addEventListener('keydown', (e) => { if (e.key === 'Enter') act(look)(e); });
      host.append(head('Add', 'Photos, videos, papers and family trees. The files are copied; what you have stays as it is.'),
        el('section', { id: 'addBox' }, el('h2', {}, 'What do you want to add?'), el('div', { class: 'row' }, path, button('Choose a folder', async () => { const got = await folderDialog('Which folder?', { start: path.value.trim() }); if (got) { path.value = got; await look(); } }, 'strong'), button('What is in it?', look)), seen, running.node, unfinished), report, nextUp, brought, trees, before);

      let state = '', stopped = '';
      function follows(s) {
        const jobs = (s.jobs || []).filter((j) => j.kind === 'import'), now = jobs.find((j) => ['waiting', 'running', 'stopping'].includes(j.state)), left = s.unfinished;
        running.set(now ? [now] : []);
        const is = JSON.stringify(now ? null : left);
        if (is !== stopped) {
          stopped = is;
          unfinished.replaceChildren(!now && left ? el('div', { class: 'note warn' }, pill('warn', '!', 'Not finished'), ` Adding ${left.name || left.folder} was stopped${left.there === false ? `. The folder ${left.folder} isn\u2019t there now: connect its drive to go on` : ''}.`, el('div', { class: 'row' }, left.there === false ? null : button('Go on', () => start(left.folder), 'change'), button('Leave it at this', async () => { await ask('import/forget'); await live.look(); }))) : '');
        }
        const taken = (s.jobs || []).filter((j) => j.kind === 'tree' && j.state === 'done' && j.result && j.result.people), tree = taken.at(-1);      // also when somebody was on another page meanwhile
        if (tree && brought.dataset.of !== tree.id) { brought.dataset.of = tree.id; brought.replaceChildren(treeReport(tree.result, () => Promise.all(taken.map((j) => ask('jobs/forget', { id: j.id }))))); }
        const last = jobs.filter((j) => j.state === 'done' && j.result).at(-1), mark2 = last ? last.id : '';
        if (last && last.result && report.dataset.of !== mark2) {
          const r = last.result; report.dataset.of = mark2;
          report.replaceChildren(el('section', {}, el('h2', {}, 'The folder is in'), el('p', { class: 'lead' }, pill('ok', '\u2713', many(r.added, 'new item')), r.by_type && r.added ? `: ${byType(kinds(r.by_type, r.trees_added || 0))}` : ''), r.known ? el('p', {}, `${many(r.known, 'file')} ${r.known === 1 ? 'was' : 'were'} already here, and skipped.`) : null, r.left ? el('p', { class: 'muted' }, `${many(r.left, 'other file')} left out: no photo, video or paper.`) : null, problems(r.problems, `What was left out or can\u2019t be shown, and why: ${many((r.problems || []).length, 'file')}`), el('div', { class: 'row' }, link('Look at them', 'photos', [], { f: JSON.stringify({ import: r.import, pairs: false }) }, 'go'), button('Close', async () => { await ask('jobs/forget', { id: last.id }); report.replaceChildren(); }, 'quiet'))));
        }
        const working2 = JSON.stringify((s.jobs || []).map((j) => [j.id, j.state]));
        if (working2 !== state) { state = working2; more().catch((e) => { if (!mine.gone) banner(e.message); }); }
      }
      const added = (i) => `Added ${day(i.at)}, ${many(i.added, 'file')}`;
      const TODO = { faces: ['face without a name', 'faces without a name', 'Name faces', 'faces'], dates: ['photo without a date', 'photos without a date', 'Date photos', 'dating'], events: ['group that looks like one event', 'groups that look like one event', 'Look at them', 'groups', { kind: 'event' }], alike: ['set of look-alikes with nothing said yet', 'sets of look-alikes with something still to say', 'Compare them', 'groups', { kind: 'alike' }] };
      const toDo = (i) => { const box = el('section', { class: 'a-todo' }, el('h2', {}, 'Still to do'), el('p', { class: 'muted' }, `${added(i)}. Nothing here has to be done now: the list stays, and the counts go down as you go.`), Object.keys(TODO).filter((n) => i.left[n]).map((n) => { const [one, them, words, name, query] = TODO[n]; const row = el('div', { class: 'item' }, el('div', { class: 'what' }, many(i.left[n], one, them)), link(words, name, [], query, 'go'), button('Done', async () => { await ask('import/done', { import: i.id, what: n }); row.remove(); if (!box.querySelector('.item')) box.remove(); }, 'quiet small', { title: 'Take this off the list' })); return row; })); return box; };
      async function more() {
        const [faces, files, old, todo] = await Promise.all([ask('faces/state'), ask('tree/files'), ask('import/list'), ask('import/todo')]); if (mine.gone) return;
        const c = live.now.counts || {}, card = (n, words, name, parts, go2) => (n ? el('a', { class: 'nextCard', href: address(name, parts) }, el('b', {}, n.toLocaleString()), el('span', {}, words), el('span', { class: 'go2' }, go2)) : null), offered = el('span', { class: 'hidden' });
        const cards = [card(faces.groups, faces.groups === 1 ? 'person to name' : 'people to name', 'faces', [], 'Who is this?'), card(faces.suggested, faces.suggested === 1 ? 'face to check' : 'faces to check', 'faces', ['check'], 'Is this them? Also the nearly sure ones'), card(c.review, 'guesses to answer', 'review', [], 'To Answer'), offered].filter(Boolean);
        nextUp.replaceChildren(...todo.imports.map(toDo), ...(c.items ? [el('h2', { class: 'part' }, 'In the whole archive'), el('div', { class: 'nextCards' }, cards)] : []));
        if (c.items) ask('groups/offers', { limit: 20 }).then((g) => { const it = card(g.groups.length, g.groups.length === 1 ? 'group to tag at once' : 'groups to tag at once', 'groups', [], 'Same day, place or folder'); if (it) offered.replaceWith(it); }).catch(() => {});
        const open = files.trees, tree = (t) => {
          const line = el('div', { class: 'item' }, el('div', { class: 'what' }, el('b', {}, t.name), el('p', { class: 'muted small' }, t.problem || [t.people ? many(t.people, 'person', 'people') : '', t.families ? many(t.families, 'family', 'families') : '', t.brought ? `in your tree since ${day(t.brought)}` : 'not in your tree yet'].filter(Boolean).join(', '))),
            t.problem ? pill('bad', '\u2715', 'can\u2019t be read') : button(t.brought ? 'Bring it in again' : 'Bring it in', async () => { const how = await bringDialog(t); if (!how) return; await follow(await ask('tree/bring', { sha: t.sha, into: how.into })); }, t.brought ? '' : 'change'));
          return line;
        };
        const fromPc = () => el('div', { class: 'row' }, button('Choose a family tree file', async () => { const got = await folderDialog('Which family tree file?', { trees: true }); if (!got) return; const how = await bringDialog({ path: got }); if (!how) return; await follow(await ask('tree/take', { path: got, ...how })); }, 'strong'), el('span', { class: 'hint' }, 'From RootsMagic (.rmtree), with its pictures and papers, or a GEDCOM file (.ged).'));
        if (open.some((t) => !t.brought && !t.problem)) nextUp.before(brought, trees);      // naming faces goes better with a tree: that comes first
        trees.replaceChildren(...(open.length ? [el('section', {}, el('h2', {}, 'Family trees'), el('p', { class: 'muted' }, 'A newer file from the same program brings the tree up to date. Who isn\u2019t in it any more is dropped; where you did something yourself, you are asked first.'), fromPc(), open.map(tree))] : [el('section', {}, el('h2', {}, 'Family trees'), el('p', {}, 'Have a tree in another program or on a website? Save it there as a GEDCOM file (.ged), or use your RootsMagic file: then its pictures and papers come along.'), fromPc())]));
        before.replaceChildren(...(old.imports.length ? [el('section', {}, el('h2', {}, 'Added earlier'), old.imports.map((i) => el('div', { class: 'item' }, el('div', { class: 'what' }, link(added(i), 'photos', [], { f: JSON.stringify({ import: i.id, pairs: false }) }), el('p', { class: 'muted small' }, [byType(i.by_type) || 'nothing new', i.by].filter(Boolean).join(', ')))))) ] : []));
      }
      const off = live.on(follows); follows(live.now); await live.look();
      return off;
    },
  });
})();
