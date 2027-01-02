// Settings, Software on this drive: the AI tools, and everything else that comes from others (in #parts). After update.js.
// It must also draw when the archive can't be opened: a part that isn't here may be why. So it asks only parts/..., never what needs the archive.
'use strict';
const partsList = (() => {
  const SAYS = { here: ['ok', '\u2713', 'here'], older: ['warn', '!', 'an older version is here'], newer: ['', '+', 'newer than KinFolio was tested with'], missing: ['bad', '\u2715', 'not on this drive'], 'after a restart': ['warn', '\u21BB', 'ready, after a restart'],
    'not checked': ['', '\u2013', 'not on this drive'], failed: ['bad', '\u2715', "the new version didn't work"], 'not known': ['warn', '?', 'which version is here isn\u2019t known'] };
  const size = (b) => window.bytesText(b), wants = (p) => p.checked && ['older', 'missing', 'not known', 'failed'].includes(p.state);
  const AI = { 'printed-text': 'text', handwriting: 'handwriting', speech: 'speech', 'speech-nvidia': '', pictures: 'describe', 'face-models': 'faces' };      // which job each AI part does
  let jobs = [], extra = () => [];      // from tools/status, when the archive is open
  let timer = 0, turn = 0, was = false, bar = null;

  // First what would be fetched, how large it is and from where. Only then a yes.
  async function get(those) {
    const near = those.every((p) => p.kept), again = those.length === 1 && those[0].state === 'here';
    const total = those.reduce((n, p) => n + p.bytes, 0);
    const yes = await dialog(again ? `Repair ${those[0].title}` : those.length === 1 ? `Get ${those[0].title}` : 'Get these parts', (close) => [el('p', {}, again ? 'KinFolio puts this part in again from the original file on this drive. Your photos and everything you added stay as they are. Restart KinFolio afterwards.' : near ? 'The original files are on this drive already, so nothing is fetched. Each one is checked before it is used.' : 'KinFolio fetches exactly these files. Nothing about you, this PC or the family is sent. Each file is checked before it is used, and the version you have now is kept.'),
      el('table', { class: 'w-list' }, el('tr', {}, el('th', {}, 'Part'), el('th', {}, 'Size'), el('th', {}, 'From')), those.map((p) => el('tr', {}, el('td', {}, `${p.title} ${p.tested}`), el('td', {}, size(p.bytes)), el('td', {}, p.from.join(', '))))),
      el('div', { class: 'row' }, button(again ? 'Repair' : near ? 'Put in' : `Fetch ${size(total)}`, () => close(true), 'change'), button('Cancel', () => close(false)))], 'wideBox');
    if (yes) { await ask('parts/get', { names: those.map((p) => p.name) }); await draw(); }
  }

  // The files as their makers gave them. With those on the drive, a part can be put in again without the internet, also when its maker is gone.
  async function keep(those) {
    const total = those.reduce((n, p) => n + p.bytes, 0);
    const yes = !those.length || await dialog('Keep the original files', (close) => [el('p', {}, 'KinFolio fetches the files below and keeps them on this drive, in tools\\originals. It can then repair a part without the internet, and every copy of this drive has them too. The parts you use now don\u2019t change.'),
      el('table', { class: 'w-list' }, el('tr', {}, el('th', {}, 'Part'), el('th', {}, 'Size'), el('th', {}, 'From')), those.map((p) => el('tr', {}, el('td', {}, `${p.title} ${p.tested}`), el('td', {}, size(p.bytes)), el('td', {}, p.from.join(', '))))),
      el('div', { class: 'row' }, button(`Fetch ${size(total)}`, () => close(true), 'change'), button('Cancel', () => close(false)))], 'wideBox');
    if (yes) { await ask('parts/keep'); await draw(); }
  }
  function originals(parts, busy) {
    const all = parts.filter((p) => p.checked && (p.needed || p.state !== 'missing')), gone = all.filter((p) => !p.kept);
    return el('div', { class: 'item', id: 'originals' }, el('div', { class: 'what' }, el('span', { class: 'h' }, 'Original files'), el('p', {}, 'For repairing a part, or setting up another drive, without the internet')),
      gone.length ? pill('warn', '!', `${all.length - gone.length} of ${all.length} kept`) : pill('ok', '\u2713', 'all kept on this drive'), button(gone.length ? 'Keep them' : 'Check them', () => keep(gone), gone.length ? '' : 'quiet', { disabled: busy, 'aria-label': gone.length ? 'Keep the original files' : 'Check the original files' }));
  }

  function row(p, busy) {
    const versions = [p.here ? `Version ${p.here}` : null, p.tested && p.tested !== p.here ? `KinFolio was tested with ${p.tested}` : null, p.next ? `${p.next} is ready` : null].filter(Boolean).join('. ');
    const job = p.state === 'here' && jobs.find((t) => t.job === AI[p.name]);
    return el('div', { class: 'item', 'data-part': p.name }, el('div', { class: 'what' }, el('span', { class: 'h' }, p.title), el('p', {}, p.for), el('p', { class: 'muted small' }, [versions, p.licence, p.source && p.source.replace(/^https:\/\/|\/$/g, '')].filter(Boolean).join('. ')),
      p.problem ? el('p', { class: 'error small' }, p.problem) : null, !p.checked && p.state !== 'here' ? el('p', { class: 'muted small' }, p.why_not) : null, job && job.waiting ? el('p', { class: 'small' }, `${many(job.waiting, 'item')} not done yet`) : null, job && job.tools.length > 1 ? el('p', { class: 'small' }, `There is more than one: ${named(job)}`) : null), pill(...(p.apart && p.state === 'missing' ? SAYS['not checked'] : SAYS[p.state] || SAYS['not known'])),
    job ? extra(job) : null,
    wants(p) ? button(p.state === 'missing' ? 'Get it' : p.state === 'failed' ? 'Try again' : 'Update', () => get([p]), '', { disabled: busy, 'aria-label': `${p.state === 'missing' ? 'Get' : 'Update'} ${p.title}` }) : null,
    p.state === 'here' && p.kept && !p.next ? button('Repair', () => get([p]), 'quiet', { disabled: busy, 'aria-label': `Repair ${p.title}` }) : null,
    p.next ? button('Don\u2019t use it', async () => { await ask('parts/back', { name: p.name }); await draw(); }, 'quiet', { disabled: busy, 'aria-label': `Don\u2019t use the new ${p.title}` })
      : p.before ? button(`Back to ${p.before}`, async () => { await ask('parts/back', { name: p.name }); await draw(); }, 'quiet', { disabled: busy, 'aria-label': `${p.title}: back to ${p.before}` }) : null);
  }

  const named = (t) => t.tools.map((x) => [x.name, x.version, x.licence, x.online ? 'uses the internet' : ''].filter(Boolean).join(', ')).join('; ');
  // What KinFolio does without a part of its own, and a tool that somebody added by hand
  const jobRow = (t) => el('div', { class: 'item', 'data-job': t.job }, el('div', { class: 'what' }, el('span', { class: 'h' }, t.title), el('p', { class: 'muted small' }, t.tools.length ? named(t) : t.why), t.waiting ? el('p', { class: 'small' }, `${many(t.waiting, 'item')} not done yet`) : null),
    t.state === 'ready' ? pill('ok', '\u2713', 'ready') : pill('', '\u2013', t.state), extra(t));
  const ai = (parts, busy) => {
    const mine = parts.filter((p) => p.name in AI), shown = new Set(mine.filter((p) => p.state === 'here').map((p) => AI[p.name]));
    return [...mine.map((p) => row(p, busy)), ...jobs.filter((t) => !shown.has(t.job) && (t.state !== 'not on this drive' || !mine.some((p) => AI[p.name] === t.job))).map(jobRow)];
  };

  async function draw() {
    const mine = ++turn; clearTimeout(timer);
    let now; try { now = await ask('parts/list'); } catch (e) { if (mine === turn) $('parts').replaceChildren(el('p', { class: 'error' }, e.message)); return; }
    if (mine !== turn) return;
    const { work, parts } = now, them = parts.filter((p) => wants(p) && !(p.apart && p.state === 'missing')), needed = them.filter((p) => p.needed && p.state === 'missing');
    if (work && bar && bar.node.isConnected) bar.set(work);         // the same nodes stay, so that a press on Stop is never lost
    else {
      bar = work ? working(work) : null;
      $('parts').replaceChildren(el('p', { class: 'muted' }, 'Programs and data that others made and share freely. They are on the drive, so it works without the internet. Only versions that KinFolio was tested with are offered, and nothing is fetched until you say so.'),
        ...[bar && bar.node, now.restart && !work ? el('div', { class: 'w-work row' }, pill('warn', '\u21BB', 'Ready'), el('span', { class: 'grow' }, 'New parts are put in their place when KinFolio starts again.'), button('Restart now', () => restartServer(), 'strong')) : null,
          them.length > 1 && !work ? el('div', { class: 'row' }, button(needed.length === them.length ? `Get the ${many(them.length, 'missing part')}` : `Update all ${them.length}`, () => get(them), 'strong')) : null].filter(Boolean),
        el('h3', {}, 'AI tools'), el('p', { class: 'muted' }, 'What they find is only ever a suggestion: people decide.'), ...ai(parts, !!work),
        el('h3', {}, 'Everything else'), ...parts.filter((p) => !(p.name in AI)).map((p) => row(p, !!work)), originals(parts, !!work));
    }
    if (was && !work) live.look();      // the strip may have nothing more to say
    was = !!work;
    if (work) timer = setTimeout(() => { if (route.name === 'settings') draw(); }, 500);        // Settings draws again when somebody comes back
  }
  function working(first) {
    const line = el('span', { role: 'status' }), p = el('progress', { 'aria-label': 'Getting parts' }), far = el('span', { class: 'muted' });
    const it = { node: el('div', { class: 'w-work' }, el('p', {}, line, ' ', far), p, el('div', { class: 'row' }, button('Stop', async () => { await ask('parts/stop'); await draw(); }), el('span', { class: 'hint' }, 'What was fetched is kept. You can use KinFolio meanwhile.'))),
      set(w) { if (line.textContent !== w.text) line.textContent = w.text; far.textContent = w.total ? `${size(w.done)} of ${size(w.total)}` : ''; if (w.total) { p.max = w.total; p.value = Math.min(w.done, w.total); } else p.removeAttribute('value'); } };
    it.set(first); return it;
  }
  return { draw, tools(list, fn) { jobs = list; extra = fn; return draw(); } };
})();
