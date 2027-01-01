// Who are you? On the welcome page, and as a dialog: ask() in parts.js calls whoDialog() by itself when a change needs a name, and does the change afterwards.
'use strict';

// Choosing yourself, or adding yourself.  whoPanel({ list, people, chosen(batch), looking, isNew })
// list: the answer of who/list. people: some cards to choose from. chosen: called when it is done. looking: offer "Just looking" too. isNew: begin with "I'm not there yet"; in an empty archive: the family tree begins with this person. Else only the name is kept, for whoever just adds photos.
const whoPanel = (() => {
  const AS = [['child', 'child of'], ['partner', 'married to, or partner of'], ['parent', 'parent of'], ['sibling', 'brother or sister of'], ['', 'not family: only my name']];

  function panel({ list, people, total, chosen, looking, isNew }) {
    const node = el('div', { class: 'w-who' }), mine = el('div', { class: 'w-chosen', role: 'status' });
    const done = async (what, call = 'who/set') => { const r = await ask(call, what); await chosen(r.batch, r); };

    // somebody who is in the tree already
    function pick(it) {
      const name = text('Your name', it.name, { maxlength: 60 });
      const yes = button('This is me', () => done({ by: name.value, me: it.id }), 'change');
      name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); yes.click(); } });
      mine.replaceChildren(face(it, 'big'), el('div', { class: 'grow' }, el('b', { class: 'w-name' }, it.name), it.years ? el('span', { class: 'muted' }, ` ${it.years}`) : null,
        field('Your name', name, 'As the family calls you. What you say is kept under this name.'), el('div', { class: 'row' }, yes, button('Somebody else', () => { mine.replaceChildren(); finder.focus(); }, 'quiet'))));
      mine.scrollIntoView({ block: 'nearest' }); yes.focus({ preventScroll: true });
    }
    const finder = picker({ kinds: ['person'], label: 'Find yourself in the family tree', placeholder: 'Type your name', onpick: pick });

    // somebody who isn't
    const name = text('Your own name', '', { maxlength: 60 }), born = text('Born', '', { placeholder: '1987' }), how = el('select', { 'aria-label': 'How you are related' }, AS.map(([v, t]) => el('option', { value: v }, t)));
    let other = null, sex = ''; const whose = el('div', {}), found = el('div', { role: 'status' });
    const related = picker({ kinds: ['person'], label: 'To whom?', placeholder: 'Type a name', onpick(it) { other = it; whom(); } });
    function whom() {
      whose.replaceChildren(...(how.value === '' ? [] : other ? [el('span', { class: 'row tight' }, face(other, 'tiny'), el('b', {}, other.name), el('span', { class: 'muted small' }, other.years || ''), button('Change', () => { other = null; whom(); related.focus(); }, 'quiet small'))] : [related.node]));
    }
    how.addEventListener('change', whom); whom();
    async function add(sureOfIt) {
      if (!name.value.trim()) { name.focus(); throw new Error('Type your name.'); }
      if (total && how.value && !other) { related.focus(); throw new Error('Choose who you are related to, so that you get your place in the family.'); }
      if (total && !sureOfIt) {        // nobody should be there twice
        const { names } = await ask('find/names', { words: name.value, kinds: ['person'], near: true, limit: 4 });
        if (names.length) {
          found.replaceChildren(el('p', {}, el('b', {}, `${names.length === 1 ? 'Somebody' : 'Some'} by ${names[0].near ? 'almost that' : 'that'} name ${names.length === 1 ? 'is' : 'are'} in the family tree already. Is this you?`)),
            el('div', { class: 'w-faces' }, names.map((p) => faceButton(p))), el('div', { class: 'row' }, button(how.value ? 'No, add me' : 'No, go on with only my name', () => add(true))));
          found.scrollIntoView({ block: 'nearest' }); return;
        }
      }
      if (total ? !how.value : !isNew) await done({ by: name.value, me: null });
      else await done({ name: name.value, born: born.value, sex, ...(total ? { as: how.value, other: other.id } : {}) }, 'who/add');
    }
    const faceButton = (p) => el('button', { type: 'button', class: 'w-face', onclick: () => pick(p) }, face(p), el('span', { class: 'w-name' }, p.name), el('span', { class: 'muted small' }, p.years || ''));
    name.addEventListener('input', () => found.replaceChildren());
    const sexes = seg('Woman or man', [['F', 'Woman'], ['M', 'Man'], ['', 'Not said']], '', (v) => { sex = v; });
    const form = el('div', { class: 'w-new' }, field('Your name', name, total ? null : isNew ? 'You are the first one in this family tree.' : 'What you say is kept under this name. You can put yourself in the family tree whenever you like.'),
      total ? el('div', { class: 'field' }, el('span', {}, 'I am the'), el('div', { class: 'w-related' }, how, whose)) : null,
      total || isNew ? el('div', { class: 'two' }, field('Born', born, 'If you like. A year is enough.'), field('Woman or man', sexes)) : null, found, el('div', { class: 'row' }, button(total ? 'Add me' : 'This is me', () => add(false), 'change')));

    const before = list.known.filter((w) => w.by !== list.by);
    node.append(...[
      before.length ? el('div', { class: 'row' }, el('span', { class: 'muted' }, 'On this PC before:'), before.map((w) => button(w.by, () => done(w)))) : null,
      total ? field('Find yourself in the family tree', finder.node) : null,
      total && people.length ? el('div', { class: 'w-faces' }, people.map(faceButton)) : null,
      total ? mine : null,
      total ? el('details', { class: 'w-not', open: isNew }, el('summary', {}, 'I\u2019m not there yet: add me'), form) : form,
      looking ? el('div', { class: 'row' }, button('Just looking', () => done({ looking: true })), el('span', { class: 'hint' }, 'You can see everything. When you want to change something, KinFolio asks who you are.')) : null,
    ].filter(Boolean));
    node.first = total ? finder : name;
    return node;
  }
  // Those who are most likely here: with the most photos, and not known to have died
  panel.load = async () => {
    const [list, all] = await Promise.all([ask('who/list'), ask('tree/list', { sort: 'count', limit: 60 })]);
    return { list, total: all.total, people: all.people.filter((p) => !p.died).slice(0, 12) };
  };
  return panel;
})();

// Who is speaking? Returns true when somebody was chosen. looking: "Just looking" can be chosen too, and is no answer to who is speaking.
async function whoDialog(isNew, looking) {
  const known = await whoPanel.load();
  let batch, who;
  const done = await dialog('Who are you?', (close) => [el('p', {}, 'KinFolio remembers who said what, so the family can always ask you. It is kept on this PC, and nothing goes to the internet.'),
    whoPanel({ ...known, isNew: isNew === true, looking: looking === true, chosen(b, r) { batch = b; who = r; close(true); } })], 'wideBox');
  if (done) { await live.look(); readRoute(true); if (batch) undoNotice(`${who.by} is in the family tree`, batch); }
  return !!done && !who.looking;
}
