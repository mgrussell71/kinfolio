// One photo, video or paper, and everybody in it. #item/<item>
'use strict';

// A picture before and after, with a slider between them
function compare(before, after, words = ['As it was', 'Improved']) {
  const top = el('img', { src: after, alt: words[1] }), box = el('div', { class: 'compare' }, el('img', { src: before, alt: words[0] }), top, el('i', {}));
  const slide = el('input', { type: 'range', min: 0, max: 100, value: 50, class: 'wide', 'aria-label': `From ${words[0].toLowerCase()} to ${words[1].toLowerCase()}`, oninput: () => set() }), set = () => { top.style.clipPath = `inset(0 0 0 ${slide.value}%)`; box.lastChild.style.left = `${slide.value}%`; };
  set(); return el('div', {}, box, slide, el('div', { class: 'row between small muted' }, el('span', {}, words[0]), el('span', {}, words[1])));
}

// Who is this? For one face of an item. Returns true when something was said.
function faceDialog(i, f) {
  const it = [{ sha: i.sha, face: f.face }], named = f.who && f.who !== 'stranger' && ['confirmed', 'stated', 'probably'].includes(f.status);
  return dialog(named ? f.name : 'Who is this?', (close) => {
    const say = async (what, words) => { const done = await ask('faces/name', { faces: it, ...what }); close(true); undoNotice(words, done.batch); live.look(); };
    const pick = picker({ kinds: ['person'], label: named ? 'It is somebody else' : 'Find someone in the family, or add a new person', make: true, onpick: (p) => say(p.id ? { person: p.id } : { name: p.name, ...p.place }, `This is ${p.name}`) });
    return [el('div', { class: 'faceAsk' }, el('img', { class: 'bigFace', src: pic.face(i.sha, f.face, i.turn), alt: 'The face' }), el('div', { class: 'grow' },
      f.who && f.who !== 'stranger' && f.status !== 'confirmed' ? el('div', { class: 'guess' }, el('p', {}, 'Is this ', el('b', {}, f.name), '? ', el('span', { class: 'muted small' }, percent(f.sure))), el('div', { class: 'row' }, button(`Yes, ${f.name.split(' ')[0]}`, () => say({ person: f.who }, `This is ${f.name}`), 'change'), button('No', async () => { const done = await ask('faces/refuse', { faces: it, person: f.who }); close(true); undoNotice(`This is not ${f.name}`, done.batch); }))) : null,
      pick.node, el('div', { class: 'row' }, named ? [link(`See ${f.name.split(' ')[0]}\u2019s life`, 'person', [f.who], null, 'small'), button('Show this face in the tree', async () => { await ask('person/portrait', { person: f.who, sha: i.sha, face: f.face }); close(true); undoNotice(`This is now the picture of ${f.name}`); }, 'small'), f.status === 'confirmed' ? button(`Not ${f.name.split(' ')[0]}`, async () => { const done = await ask('faces/refuse', { faces: it, person: f.who }); close(true); undoNotice(`This is not ${f.name}`, done.batch); }, 'small') : null] : null,
        f.who === 'stranger' ? null : button('Somebody we don\u2019t know', () => say({ person: 'stranger' }, 'Marked as somebody we don\u2019t know'), 'small'), button('This is no face', async () => { const done = await ask('faces/none', { sha: i.sha, face: f.face }); close(true); undoNotice('That is no face', done.batch); }, 'small'))))];
  }, 'wideBox');
}

(() => {
  const byPlace = (a, b) => (a.at || 0) - (b.at || 0) || a.box[0] - b.box[0];
  const known = (f) => f.who && f.who !== 'stranger' && f.status !== 'suggested';

  // The picture, as large as it can be, with the faces on it. Everything in the frame is in parts of the picture, so boxes stay in place when it is zoomed.
  function stage(i, { onface, ondraw }) {
    const boxes = el('div', { class: 'boxes' }), video = i.type === 'video', frame = el('div', { class: 'frame' }), node = el('div', { class: 'viewer' }, frame), at = { k: 1, x: 0, y: 0 }; let ratio = i.width && i.height ? (i.turn % 180 ? i.height / i.width : i.width / i.height) : 4 / 3, drawing = null, moved = false;
    const media = video ? el('video', { src: pic.view(i), controls: true, preload: 'metadata', poster: pic.thumb(i) }) : el('img', { src: pic.view(i), alt: (i.title && i.title.value) || i.describe && i.describe.value || i.name, draggable: 'false' });
    frame.append(media, boxes);
    const size = () => { const full = document.fullscreenElement === node, w = node.clientWidth; node.style.height = full ? '' : `${Math.min(innerHeight * .72, w / ratio)}px`; const h = node.clientHeight, fw = Math.min(w, h * ratio); frame.style.width = `${fw}px`; frame.style.height = `${fw / ratio}px`; frame.style.left = `${(w - fw) / 2}px`; frame.style.top = `${(h - fw / ratio) / 2}px`; };
    media.addEventListener(video ? 'loadedmetadata' : 'load', () => { const w = media.videoWidth || media.naturalWidth, h = media.videoHeight || media.naturalHeight; if (w && h) { ratio = w / h; size(); } });
    media.addEventListener('error', () => { if (!node.querySelector('.cantShow')) { frame.classList.add('hidden'); node.append(el('div', { class: 'cantShow' }, el('img', { src: pic.thumb(i), alt: '' }), el('p', {}, `This ${video ? 'video' : 'picture'} can\u2019t be shown here. The original is kept as it is.`))); } });
    const put = () => { const w = node.clientWidth * (at.k - 1) / 2, h = node.clientHeight * (at.k - 1) / 2; at.x = Math.max(-w, Math.min(w, at.x)); at.y = Math.max(-h, Math.min(h, at.y)); frame.style.transform = `translate(${at.x}px, ${at.y}px) scale(${at.k})`; node.classList.toggle('zoomed', at.k > 1); };
    const zoom = (by) => { const k = Math.min(8, Math.max(1, at.k * by)); at.x *= k / at.k; at.y *= k / at.k; at.k = by ? k : 1; if (!by) { at.x = 0; at.y = 0; } put(); };
    const point = (e) => { const r = frame.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))]; };
    node.addEventListener('pointerdown', (e) => {
      if (e.button || e.target.closest('button')) return;
      const sx = e.clientX, sy = e.clientY; moved = false;
      if (drawing) {
        e.preventDefault(); const [ax, ay] = point(e), box = el('div', { class: 'faceBox new' }); boxes.append(box); let b = null;
        const move = (m) => { const [x, y] = point(m); b = [Math.min(ax, x), Math.min(ay, y), Math.abs(x - ax), Math.abs(y - ay)]; lay(box, b); };
        const end = () => { removeEventListener('pointermove', move); const done = drawing; draw(false); if (b && b[2] > .01 && b[3] > .01) done(b.map((n) => Math.round(n * 10000) / 10000), video ? media.currentTime : null, box); else box.remove(); };
        addEventListener('pointermove', move); addEventListener('pointerup', end, { once: true });
      } else if (at.k > 1 && !video) {
        e.preventDefault(); const x = at.x, y = at.y, move = (m) => { moved = true; at.x = x + m.clientX - sx; at.y = y + m.clientY - sy; put(); };
        addEventListener('pointermove', move); addEventListener('pointerup', () => removeEventListener('pointermove', move), { once: true });
      }
    });
    node.addEventListener('dblclick', (e) => { if (!video && !e.target.closest('button')) zoom(at.k > 1 ? 0 : 2.5); });
    node.addEventListener('wheel', (e) => { if (e.ctrlKey && !video) { e.preventDefault(); zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2); } }, { passive: false });
    const lay = (e, b) => { ['left', 'top', 'width', 'height'].forEach((n, j) => { e.style[n] = `${b[j] * 100}%`; }); };
    const draw = (on) => { drawing = on ? ondraw : null; node.classList.toggle('drawing', on); if (on && video) media.pause(); };
    const near = () => { for (const b of boxes.querySelectorAll('.faceBox[data-at]')) b.classList.toggle('away', Math.abs(media.currentTime - Number(b.dataset.at)) > .7); };
    if (video) { media.addEventListener('timeupdate', near); media.addEventListener('seeked', near); }
    new ResizeObserver(size).observe(node);
    return { node, media, zoom, draw, get drawing() { return !!drawing; }, light: (id, on) => { const b = boxes.querySelector(`[data-face="${id}"]`); if (b) b.classList.toggle('lit', on); },
      faces(all) { boxes.replaceChildren(...all.map((f) => { const b = el('button', { type: 'button', class: `faceBox ${known(f) ? '' : 'open'}`, 'data-face': f.face, 'data-at': f.at, 'aria-label': known(f) ? f.name : 'Who is this?', onclick: () => { if (!moved) onface(f); }, onpointerenter: () => light(f.face, true), onpointerleave: () => light(f.face, false) }, el('span', {}, known(f) ? f.name : f.who === 'stranger' ? 'not known' : 'Who is this?')); lay(b, f.box); return b; })); if (video) near(); } };
  }
  let light = () => {};

  page('item', {
    title: 'One item', place: 'photos',
    async draw(host, mine) {
      await live.ready();
      const sha = mine.parts[0], way = trail.now, listed = !!(way && way.filters && way.shas.includes(sha)); let i, spot = null;
      [i, spot] = await Promise.all([ask('item/get', { sha }), listed ? ask('find/position', { sha, filters: way.filters, sort: way.sort }).catch(() => null) : null]);
      if (mine.gone) return undefined;
      const paperish = i.type === 'document' || i.type === 'sound', people = el('div', { class: 'inIt' }), info = el('div', { class: 'info' }), below = el('div', { class: 'below' }), show = el('div', {}), off = [];
      const name = () => (i.title && i.title.value) || i.name;
      const refresh = async () => { const got = await ask('item/get', { sha }); if (mine.gone) { if (route.name === 'item' && route.parts[0] === sha) readRoute(true); return; } i = got; drawPeople(); drawInfo(); live.look(); };
      const say = async (kind, value) => { const done = await ask('item/say', { sha, kind, value, replace: true }); await refresh(); if (done.batch) undoNotice(kind === 'date' ? `The date is ${done.answer.when || value} now` : 'That is kept', done.batch, () => (mine.gone ? readRoute(true) : refresh())); };

      // ---- previous and next in the list you came from
      // A list by filters knows its neighbours, however long it is. An item that has left the list since ("no place", and now it has one) goes by what was loaded.
      const at = way ? way.shas.indexOf(sha) : -1, inList = spot && spot.position !== null, before = inList ? spot.before : at > 0 ? way.shas[at - 1] : null, after = inList ? spot.after : at >= 0 ? way.shas[at + 1] : null, step = async (by) => {
        const next = by < 0 ? before : after; if (!next) return;
        if (!way.shas.includes(next)) { way.shas.splice(by < 0 ? at : at + 1, 0, next); trail.note({ shas: way.shas }); }
        history.replaceState(null, '', address('item', [next])); readRoute(true);
      };
      if (at >= 0) trail.note({ at: sha });
      const bar = el('div', { class: 'itemBar' }, at >= 0 ? el('a', { href: way.back, class: 'small' }, `\u2190 ${way.title || 'Back to the list'}`) : link('\u2190 Photos and Papers', 'photos', [], null, 'small'), el('span', { class: 'gap' }),
        at >= 0 ? [el('span', { class: 'muted small' }, inList ? `${(spot.position + 1).toLocaleString()} of ${spot.total.toLocaleString()}` : `${(at + 1).toLocaleString()} of ${way.shas.length.toLocaleString()}`), button('\u2039 Previous', () => step(-1), 'small', { disabled: !before }), button('Next \u203A', () => step(1), 'small', { disabled: !after })] : null);

      // ---- the picture, video or paper
      let s = null; const seeing = i.type === 'photo' || i.type === 'video';
      if (seeing) {
        s = stage(i, { onface: (f) => who(f), ondraw: async (box, second, mark) => {
          drawn.setAttribute('aria-pressed', 'false');
          const told = await dialog('Who is this?', (close) => { const send = async (what) => { await ask('faces/mark', { sha, box, ...(second != null ? { at: second } : {}), ...what }); close(true); }; return [picker({ kinds: ['person'], label: 'Find someone in the family, or add a new person', make: true, onpick: (p) => send(p.id ? { person: p.id } : { name: p.name, ...p.place }) }).node, el('div', { class: 'row' }, button('I don\u2019t know yet', () => send({})), button('Cancel', () => close()))]; });
          mark.remove(); if (told) await refresh();
        } });
        const turn = (by) => act(async () => { await ask('item/turn', { sha, turn: (((i.turn || 0) + by) % 360 + 360) % 360 }); readRoute(true); }), names = button('Names', () => { s.node.classList.toggle('noNames'); names.setAttribute('aria-pressed', String(!s.node.classList.contains('noNames'))); }, 'small', { 'aria-pressed': 'true', title: 'Show who is who on the picture' });
        const drawn = button('Mark a face', () => { const on = !s.drawing; s.draw(on); drawn.setAttribute('aria-pressed', String(on)); }, 'small', { 'aria-pressed': 'false', title: 'Draw a box around a face that was missed' });
        light = (id, on) => { s.light(id, on); const c = people.querySelector(`[data-face="${id}"]`); if (c) c.classList.toggle('lit', on); };
        show.append(s.node, el('div', { class: 'tools' }, i.type === 'photo' ? [button('\u2212', () => s.zoom(1 / 1.4), 'small', { 'aria-label': 'Smaller' }), button('+', () => s.zoom(1.4), 'small', { 'aria-label': 'Larger' }), el('button', { type: 'button', class: 'small', onclick: turn(-90) }, '\u21B6 Turn left'), el('button', { type: 'button', class: 'small', onclick: turn(90) }, 'Turn right \u21B7')] : null,
          names, drawn, button('Whole screen', () => s.node.requestFullscreen(), 'small'), el('span', { class: 'gap' }), i.type === 'photo' ? button('Improve', () => improve(), 'small') : null));
      }
      if (!i.there) show.prepend(el('div', { class: 'note warn' }, pill('warn', '!', 'The original is not on this drive.'), ' Another copy can put it back: ', link('Drives', 'drives'), '.'));

      // ---- who is in it
      async function who(f) { if (await faceDialog(i, f)) await refresh(); }
      function drawPeople() {
        if (s) s.faces(i.faces);
        const linked = Object.fromEntries(i.links.filter((l) => l.kind === 'person' && l.role === 'in').map((l) => [l.id, l])), withFace = new Set(i.faces.filter(known).map((f) => f.who)), card = (f) => {
          const l = linked[f.who], yes = known(f), guess = f.who && f.who !== 'stranger' && !yes;
          return el('li', { class: `inOne ${yes ? '' : 'open'}`, 'data-face': f.face, onpointerenter: () => light(f.face, true), onpointerleave: () => light(f.face, false) },
            el('button', { type: 'button', class: 'faceButton', 'aria-label': yes ? `${f.name}: change` : 'Who is this?', onclick: act(() => who(f)), onfocus: () => light(f.face, true), onblur: () => light(f.face, false) }, el('span', { class: 'face' }, el('img', { src: pic.face(sha, f.face, i.turn), alt: '' }))),
            yes ? el('a', { class: 'name', href: address('person', [f.who]) }, f.name) : f.who === 'stranger' ? el('span', { class: 'muted' }, 'Nobody we know') : el('span', { class: 'name' }, guess ? `Is this ${f.name}?` : button('Who is this?', () => who(f), 'small')),
            yes && l ? el('span', { class: 'small muted' }, [l.word ? yours(l) : '', l.age != null ? `${l.age} years old` : ''].filter(Boolean).join(', ')) : null, yes ? mark(f.status) : null,
            guess || (yes && f.status === 'probably') ? el('span', { class: 'row tight' }, button('Yes', async () => { const d = await ask('faces/name', { faces: [{ sha, face: f.face }], person: f.who }); undoNotice(`This is ${f.name}`, d.batch); await refresh(); }, 'small'), button('No', async () => { const d = await ask('faces/refuse', { faces: [{ sha, face: f.face }], person: f.who }); undoNotice(`This is not ${f.name}`, d.batch); await refresh(); }, 'small')) : null,
            f.at != null && s ? button(`at ${clockText(f.at)}`, () => { s.media.currentTime = f.at; s.media.pause(); s.node.scrollIntoView({ block: 'nearest' }); }, 'quiet small') : null);
        };
        const others = Object.values(linked).filter((l) => !withFace.has(l.id));
        people.replaceChildren(el('h2', {}, i.faces.length || others.length ? 'In it' : seeing ? 'Who is in it?' : 'Whose is it?'), el('ul', {}, [...i.faces].sort(byPlace).map(card), others.map((l) => el('li', { class: 'inOne' }, el('a', { href: address('person', [l.id]), tabindex: -1, 'aria-hidden': 'true' }, face({ ...l, portrait: true })), el('a', { class: 'name', href: address('person', [l.id]) }, l.name), el('span', { class: 'small muted' }, [l.word ? yours(l) : '', l.age != null ? `${l.age} years old` : ''].filter(Boolean).join(', ')), mark(l.status), button('Take off', async () => { await ask('item/unlink', { sha, kind: 'person', id: l.id, role: 'in' }); await refresh(); }, 'quiet small'))),
          el('li', { class: 'inAdd' }, picker({ kinds: ['person'], label: seeing ? 'Somebody else is in it' : 'Somebody it belongs with', make: true, onpick: (p) => tie('person', p, 'in') }).node)));
        for (const img of people.querySelectorAll('.inOne > a .face img')) img.addEventListener('error', () => { const n = img.closest('.inOne').querySelector('.name').textContent; img.replaceWith(initials(n)); }, { once: true });
      }
      const tie = async (kind, it, role) => { await ask('item/link', { sha, kind, ...(it.id ? { id: it.id } : { name: it.name, ...it.place }), ...(role ? { role } : {}) }); await refresh(); };

      // ---- what is known about it
      function fact(label, kind, a, { shown, edit, big, hint } = {}) {
        const box = el('div', { class: `fact ${big ? 'bigFact' : ''}` }), value = a ? (shown ? shown(a) : a.when || String(a.value)) : null;
        const change = () => { const input = kind === 'note' || kind === 'describe' ? el('textarea', { class: 'prose', rows: 3 }, value || '') : text(label, value || '', { placeholder: hint || '' }), done = act(async () => { await say(kind, input.value.trim()); });
          input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && input.tagName === 'INPUT') { e.preventDefault(); done(e); } if (e.key === 'Escape') { e.preventDefault(); drawInfo(); } });
          box.replaceChildren(field(label, input, hint), el('div', { class: 'row tight' }, button('Save', async () => say(kind, input.value.trim()), 'change small'), button('Cancel', () => drawInfo(), 'quiet small'))); input.focus(); input.select(); };
        const settle = a && a.status === 'to be settled', maybe = a && ['probably', 'suggested'].includes(a.status);
        box.append(...[big && !value ? null : el('div', { class: 'factLine' }, el('span', { class: 'factName' }, label), el(big ? 'h1' : 'span', { class: `factValue ${kind === 'note' || kind === 'describe' ? 'prose' : ''}` }, value || el('span', { class: 'muted' }, 'not known'), a && a.status !== 'to be settled' ? [' ', mark(a.status)] : null), edit === false ? null : button(value ? 'Correct' : 'Add', change, 'quiet small', { 'aria-label': `${value ? 'Correct' : 'Add'}: ${label}` })),
          a && !settle ? el('p', { class: 'hint' }, source(a)) : null,
          maybe ? el('div', { class: 'row tight' }, button('Yes, that\u2019s right', async () => { await ask('item/confirm', { sha, kind }); await refresh(); }, 'small'), button('No', async () => { await ask('item/reject', { sha, kind }); await refresh(); }, 'small')) : null,
          settle ? el('div', { class: 'settle' }, el('p', {}, mark('to be settled'), ' Which one is right?'), a.choices.map((c) => button(`${c.when || c.value}${c.by ? `, says ${c.by}` : ''}`, async () => { await ask('item/settle', { sha, kind, value: c.value, no: c.no || undefined }); await refresh(); }))) : null].filter(Boolean));
        return box;
      }
      function tied(label, kind, make = true) {
        const those = i.links.filter((l) => l.kind === kind), page2 = (l) => address('thing', [l.id]);
        const add = el('div', { class: 'addTo hidden' }, picker({ kinds: [kind], label: `Which ${THING[kind][0]}?`, make, onpick: (it) => tie(kind, it) }).node), open = button(those.length && kind !== 'group' ? 'Another' : 'Add', () => { add.classList.remove('hidden'); add.querySelector('input').focus(); }, 'quiet small', { 'aria-label': `Add: ${label}` });
        return el('div', { class: 'fact' }, el('div', { class: 'factLine' }, el('span', { class: 'factName' }, label), el('span', { class: 'factValue' }, those.length ? those.map((l) => el('span', { class: 'tied' }, el('a', { href: page2(l) }, l.name), mark(l.status), l.status === 'probably' || l.status === 'suggested' ? button('Yes', async () => { await ask('item/confirm', { sha, kind, key: l.id }); await refresh(); }, 'small', { 'aria-label': `Yes, ${l.name}` }) : null,
          button('\u2715', async () => { await ask('item/unlink', { sha, kind, id: l.id }); await refresh(); }, 'quiet small', { 'aria-label': `Take off ${l.name}` }))) : el('span', { class: 'muted' }, 'none')), open), add);
      }
      function roles(role, label) {
        const those = i.links.filter((l) => l.kind === 'person' && l.role === role), add = el('div', { class: 'addTo hidden' }, picker({ kinds: ['person'], label: role === 'wrote' ? 'Who wrote it?' : 'Who is it about?', make: true, onpick: (it) => tie('person', it, role) }).node);
        return el('div', { class: 'fact' }, el('div', { class: 'factLine' }, el('span', { class: 'factName' }, label), el('span', { class: 'factValue' }, those.length ? those.map((l) => el('span', { class: 'tied' }, link(l.name, 'person', [l.id]), l.word ? el('span', { class: 'muted small' }, yours(l)) : null, mark(l.status), button('\u2715', async () => { await ask('item/unlink', { sha, kind: 'person', id: l.id, role }); await refresh(); }, 'quiet small', { 'aria-label': `Take off ${l.name}` }))) : el('span', { class: 'muted' }, role === 'wrote' ? 'not said' : 'nobody')), button('Add', () => { add.classList.remove('hidden'); add.querySelector('input').focus(); }, 'quiet small', { 'aria-label': `Add: ${label}` })), add);
      }
      function storiesOf() {
        const box = el('section', { class: 'plain stories' }, el('h2', {}, 'Stories')), tell = (s2) => {
          const area = el('textarea', { class: 'prose', rows: 3, 'aria-label': 'The story', placeholder: 'What do you remember? Who took it, what happened just before, why is somebody laughing?' }, s2 ? s2.value : ''), id = `story/${sha}/${s2 ? s2.key : ''}`, kept = drafts.box(id, area, 'Your story'), form = el('div', { class: 'tell' }, area, el('div', { class: 'row tight' }, button(s2 ? 'Save' : 'Keep this story', async () => { if (!s2 && !area.value.trim()) throw new Error('Write something first.'); await ask('item/story', { sha, text: area.value.trim(), key: s2 ? s2.key : undefined }); drafts.done(id); await refresh(); if (!s2) undoNotice('Your story is kept'); }, 'change small'), el('span', { class: 'hint' }, live.now.by ? `As ${live.now.by}` : 'KinFolio will ask who you are.'), s2 ? button('Cancel', () => { drafts.done(id); drawInfo(); }, 'quiet small') : null, kept));
          return form;
        };
        box.append(...i.stories.map((s2) => { const one = el('div', { class: 'story' }, el('p', { class: 'prose' }, s2.value), el('div', { class: 'row tight' }, el('span', { class: 'hint' }, `Told by ${s2.by || s2.tool || 'somebody'}${s2.at ? `, ${day(s2.at)}` : ''}`), mark(s2.status), button('Change', () => one.replaceChildren(tell(s2)), 'quiet small'), button('Take away', async () => { if (await sure('Take this story away?', 'It stays in the history, so it can be brought back.', 'Take away')) { await ask('item/story', { sha, text: '', key: s2.key }); await refresh(); } }, 'quiet small'))); return one; }), tell());
        return box;
      }
      function file() {
        const size = (b) => (b > 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`), where = el('div', {});
        const d = el('details', { ontoggle: async () => { if (!d.open || where.childElementCount) return; try { const f = await ask('item/file', { sha }); where.append(el('p', { class: 'path' }, f.path || 'Not on this drive'), f.also && f.also.length > 1 ? el('p', { class: 'hint' }, `Also seen as ${f.also.slice(0, 6).join(', ')}`) : null, el('div', { class: 'row tight' }, f.exists ? button('Show it in File Explorer', async () => ask('item/show-file', { sha }), 'small') : null, i.there ? el('a', { class: 'small', href: pic.original(i), download: '' }, 'Save a copy') : null)); } catch (e) { where.append(el('p', { class: 'error' }, e.message)); } } },
          el('summary', {}, 'The file'), el('dl', { class: 'pairs' }, [['Name', i.name], ['Where it came from', i.folder], ['Size', [size(i.size || 0), i.width ? `${i.width} \u00D7 ${i.height}` : '', i.seconds ? clockText(i.seconds) : '', i.pages > 1 ? many(i.pages, 'page') : ''].filter(Boolean).join(', ')], ['Camera', i.camera], ['Position', i.lat != null ? `${i.lat.toFixed(4)}, ${i.lon.toFixed(4)}` : ''], ['Added', day(i.added)]].filter(([, v]) => v).map(([k, v]) => [el('dt', {}, k), el('dd', {}, v)])), where);
        return d;
      }
      function past() {
        const list = el('ol', { class: 'history' }), d = el('details', { ontoggle: async () => { if (!d.open || list.childElementCount) return; try {
          const { facts } = await ask('item/history', { sha });
          list.replaceChildren(...facts.map((f) => el('li', { class: f.state === 'counts' ? '' : 'over' }, el('span', { class: 'grow' }, f.says, el('span', { class: 'hint' }, [f.by || f.tool, day(f.at), f.state === 'counts' ? '' : f.state].filter(Boolean).join(', '))), f.back ? button('Take back', async () => { await ask('item/take-back', { sha, fact: f.id }); await refresh(); }, 'quiet small') : null)));
        } catch (e) { list.append(el('li', { class: 'error' }, e.message)); } } }, el('summary', {}, 'Who said what'), list);
        return d;
      }
      // What can be seen in a photo: typed, or by the tool that describes pictures. Whether that tool is here is known a moment later, with the text
      const seenIn = el('div', {});
      function drawSeen() {
        if (!i.describe && i.type !== 'photo') { seenIn.replaceChildren(); return; }
        const tool = !i.describe && paperThere && paperThere.tools && paperThere.tools.describe;
        seenIn.replaceChildren(fact('Seen in it', 'describe', i.describe), tool ? el('div', { class: 'row tight' }, button('Describe this picture', async () => {
          const how = await online('describe'); if (!how) return; const j = await follow(await ask('tools/run', { job: 'describe', items: [sha], ...how }));
          if (j && j.result && !j.result.suggestions) undoNotice(j.result.problems.length ? `It didn\u2019t work: ${j.result.problems[0].why}` : j.result.items ? 'The tool had nothing to say' : 'The tool has done this one before'); await refresh(); }, 'small')) : '');
      }
      function drawInfo() {
        heading(name());
        const then = chron.homeOf({ date: i.date && i.date.value });
        const nodes = [fact('Title', 'title', i.title, { big: true }), i.title ? null : el('div', { class: 'fact' }, el('div', { class: 'factLine' }, el('h1', { class: 'untitled' }, paperish ? i.name : i.when && i.when !== 'Date not known' ? `${KIND[i.type][1]}, ${i.when}` : `${KIND[i.type][1]} without a date`), button('Give it a title', () => { const t = fact('Title', 'title', null, {}); info.firstChild.replaceWith(t); t.querySelector('button').click(); }, 'quiet small'))),
          paperish ? paper : null, fact('Date', 'date', i.date, { hint: DATES }), then ? el('p', { class: 'small' }, link('What else happened then', 'time', [then])) : null, storiesOf(), el('section', { class: 'plain' }, tied('Place', 'place'), tied('Event', 'event'), tied('Albums', 'group'), i.type === 'photo' && !i.links.some((l) => l.role === 'wrote' || l.role === 'about') ? el('details', {}, el('summary', {}, 'It is a letter, or about somebody'), roles('wrote', 'Written by'), roles('about', 'About')) : [roles('wrote', 'Written by'), roles('about', 'About')],
            seenIn, fact('Note', 'note', i.note)), paperish ? null : paper, file(), past()].filter(Boolean);
        info.replaceChildren(...nodes); drawSeen();
      }

      // ---- what is written on it
      const paper = el(paperish ? 'div' : 'details', { class: 'paper' }), treeFile = () => /\.(ged|gedcom|rmtree)$/i.test(i.name); let paperThere = null;
      async function loadPaper() {
        const p = await ask('paper/get', { sha }); if (mine.gone) return; paperThere = p; const a = p.text, heard = i.type === 'video' || i.type === 'sound';
        const area = el('textarea', { class: 'prose', rows: paperish ? 14 : 7, 'aria-label': heard ? 'What is said in it' : 'What is written on it' }, a ? a.value : p.own || ''), kept = drafts.box(`text/${sha}`, area, 'What you typed'), draft = a && a.status !== 'confirmed' && a.status !== 'stated';
        const read = (job, words) => (p.tools && p.tools[job] ? button(words, async () => { const how = await online(job); if (!how) return; const j = await follow(await ask('tools/run', { job, items: [sha], ...how })); if (j && j.result && !j.result.suggestions) undoNotice(heard ? 'The tool heard nobody speak' : 'The tool found nothing to read'); await loadPaper(); }, 'small') : null), reads = (heard ? [read('speech', 'Write down what is said')] : [read('text', 'Read the printed text'), read('handwriting', 'Read the handwriting')]).filter(Boolean);
        if (treeFile()) { paper.replaceChildren(); return; }
        paper.replaceChildren(el(paperish ? 'h2' : 'summary', {}, heard ? 'What is said' : 'What is written'), el('div', {}, draft ? el('div', { class: 'note warn' }, pill('warn', '\u270E', 'a draft'), ` ${a.tool ? `${heard ? 'written down' : 'read'} by a tool${a.sure ? `, ${percent(a.sure)}` : ''}. ` : ''}${heard ? 'Listen and compare, above all the names' : `Compare it with the ${i.type === 'document' ? 'page' : 'picture'}`}, correct it and save. `, el('div', { class: 'row tight' }, button('It is right as it is', async () => { await ask('paper/confirm', { sha }); await loadPaper(); live.look(); }, 'small'), button('Throw it away', async () => { await ask('paper/reject', { sha }); await loadPaper(); live.look(); }, 'small'))) : null, area,
          el('div', { class: 'row tight' }, button('Save the text', async () => { await ask('paper/save', { sha, text: area.value }); drafts.done(`text/${sha}`); await loadPaper(); undoNotice('The text is saved'); }, 'change small'), kept, reads, el('span', { class: 'hint' }, a && !draft ? source(a) : !a && p.own ? 'This text is inside the file itself.' : '')),
          heard ? (reads.length ? null : el('p', { class: 'hint' }, 'The tool that writes down what is said is not on this drive. Typing always works. ', link('Get it', 'settings', ['parts']))) : reads.length < 2 ? el('p', { class: 'hint' }, `${reads.length ? 'The tool that reads handwriting is' : 'The tools that read print and handwriting are'} not on this drive. Typing always works. `, link('About these tools', 'settings')) : null));
      }
      // A tool on the internet is only used after a yes, for this one item. {} for a tool on this drive, null for a no.
      async function online(job) {
        const row = (await ask('tools/status')).tools.find((t) => t.job === job), tool = row && row.tools[0]; if (!tool || !tool.online) return {};
        const { items } = await ask('tools/will-send', { items: [sha] });
        const yes = await dialog('This tool uses the internet', (close) => [el('p', {}, `${tool.name} sends this file to another computer, and nothing else:`), el('ul', { class: 'dots' }, items.map((x) => el('li', {}, x.name, el('span', { class: 'muted' }, `, ${bytesText(x.bytes)}`)))), el('div', { class: 'row' }, button('Send it, this once', () => close(true), 'change'), button('Don\u2019t send anything', () => close()))]);
        return yes ? { name: tool.name, online: true } : null;
      }
      async function drawPaper() {
        const p = paperThere, sheet = el('div', { class: 'sheetOfPaper' });
        if (i.type === 'sound') sheet.append(el('audio', { src: pic.view(i), controls: true, class: 'wide' }));
        else if (p.show === 'pdf') sheet.append(el('iframe', { src: `${pic.view(i)}#view=FitH&navpanes=0`, title: name(), class: 'pdf' }));
        else if (p.show === 'text') sheet.append(el('pre', { class: 'prose paperText' }, p.own || (p.text && p.text.value) || ''));
        else if (p.show === 'pages') for (let n = 1; n <= Math.min(p.pages || 1, 200); n++) sheet.append(el('img', { src: pic.view(i, n), alt: `Page ${n}`, loading: 'lazy' }));
        else if (treeFile()) sheet.append(el('div', { class: 'note' }, 'This is a family tree file. The people in it are in the ', link('family tree', 'tree'), ' once it is brought in. ', link('Bring it in, or bring it up to date', 'add')));
        else if (p.show === 'picture') sheet.append(el('img', { src: pic.thumb(i), alt: name() }));
        else sheet.append(nothing('This kind of file can\u2019t be shown here. It is kept as it is: save a copy to open it with its own program.'));
        show.prepend(sheet);
      }

      // ---- improved versions
      const better = el('div', {});
      async function improve() {
        const { steps } = await ask('improve/steps');
        await dialog('Improve this photo', (close) => {
          const chosen = new Set(), seen = el('div', { class: 'tryBox' }, el('p', { class: 'muted' }, 'Choose what to do, and look at the difference.')), keep = button('Keep this version', async () => { await ask('improve/make', { sha, steps: [...chosen] }); close(); await refresh(); drawBetter(); }, 'change', { disabled: true });
          let turn = 0; const look = async () => { const mineTry = ++turn; keep.disabled = !chosen.size; if (!chosen.size) return; seen.classList.add('waiting'); const got = await ask('improve/try', { sha, steps: [...chosen] }); if (mineTry !== turn) return; seen.classList.remove('waiting'); seen.replaceChildren(compare(pic.view(i), pic.at(...got.file.split('/')))); };
          const own = text('Its place on this PC', '', { placeholder: 'E:\\Improved\\photo.jpg' });
          return [el('p', {}, 'The original is never changed. An improved version is kept beside it.'), el('div', { class: 'row' }, steps.map((t) => el('label', { class: 'chip pad' }, el('input', { type: 'checkbox', onchange: (e) => { if (e.target.checked) chosen.add(t.key); else chosen.delete(t.key); look().catch((x) => { seen.classList.remove('waiting'); banner(x.message); }); } }), t.title))), seen, el('div', { class: 'row' }, keep, button('Cancel', () => close())),
            el('details', {}, el('summary', {}, 'I improved it with another program'), field('Its place on this PC', own), button('Keep that file beside the original', async () => { await ask('improve/keep', { sha, path: own.value.trim(), note: '' }); close(); await refresh(); drawBetter(); }))];
        }, 'wideBox');
      }
      function drawBetter() {
        better.replaceChildren(...(i.better && i.better.length ? [el('h2', {}, 'Improved versions'), ...i.better.map((b) => el('div', { class: 'betterOne' }, compare(pic.view(i), pic.better(sha, b.key)), el('div', { class: 'row tight' }, el('span', { class: 'hint' }, [Array.isArray(b.steps) ? b.steps.join(', ') : b.steps, b.by, day(b.at)].filter(Boolean).join(', ')), button('Remove this version', async () => { if (await sure('Remove this version?', 'The original stays. This version can be made again.', 'Remove')) { await ask('improve/drop', { sha, key: b.key }); await refresh(); drawBetter(); } }, 'quiet small'))))] : []));
      }

      // ---- what belongs with it
      async function near() {
        const n = await ask('item/near', { sha }); if (mine.gone) return;
        const part = (title, rows, more) => (rows && rows.length ? [el('h2', {}, title), more || null, shelf(rows, { title: name() })] : []);
        below.append(...[part(i.pair_is === 'back' ? 'The back of it' : i.pair_is === 'front' ? 'The front of it' : i.pair_is === 'live' ? 'The few seconds around it' : 'The photo it belongs to', n.pair ? [n.pair] : []), part('Taken around the same time', n.around), part('Look-alikes', n.alike, el('p', { class: 'hint' }, 'Nearly the same picture. All of them are kept.')), part('The same scene, it seems', n.similar)].flat().filter(Boolean));
      }

      // Sorting one by one, large: the keys 1 to 9 work here too, for who came from Photos and Papers
      const rack = way && at >= 0 && /^#(find|photos)/.test(way.back) ? rackBar({ item: () => sha, after: () => (mine.gone ? null : refresh()) }) : null; if (rack) off.push(rack.off);
      host.append(bar, rack ? rack.node : '', el('div', { class: `one ${paperish ? 'paperOne' : ''}` }, el('div', { class: 'seen' }, show, people, better, below), info));
      drawPeople(); drawInfo(); drawBetter();
      if (mine.query.tell) { const area = info.querySelector('.tell textarea'); area.scrollIntoView({ block: 'center' }); area.focus({ preventScroll: true }); }
      loadPaper().then(() => { if (mine.gone) return; if (paperish) drawPaper(); if (!seenIn.querySelector('textarea')) drawSeen(); }).catch((e) => { paper.append(el('summary', {}, 'What is written'), el('p', { class: 'muted' }, e.message)); });
      near().catch((e) => { if (!mine.gone) below.append(el('p', { class: 'muted' }, e.message)); });
      off.push(keys((e) => {
        if (e.key === 'ArrowLeft') step(-1).catch((x) => banner(x.message)); else if (e.key === 'ArrowRight') step(1).catch((x) => banner(x.message));
        else if (s && (e.key === '+' || e.key === '=')) s.zoom(1.4); else if (s && e.key === '-') s.zoom(1 / 1.4); else if (s && e.key === '0') s.zoom(0); else if (s && s.drawing && e.key === 'Escape') s.draw(false);
      }));
      return () => { off.forEach((f) => f()); light = () => {}; if (at >= 0) trail.note({ left: Date.now() }); };
    },
  });
})();
