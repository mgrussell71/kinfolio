// Updates of the app itself: the button in the top bar, and Settings, Updates. GitHub is asked when a button is pressed, and
// by itself once each time the app starts. Nothing is ever installed by itself. As in Lab Configurator.
'use strict';
let about = {}, updates = null, updateWork = '', updateNote = '', updateAt = 0;

const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const versionText = (v) => (v ? `${v.number ? `Release ${v.number}` : v.commit.slice(0, 7)}, ${isoDay(new Date(v.date))}: ${v.title}` : 'Not known: this copy has not been updated before.');
const clock = () => `${isoDay(new Date(updateAt)) === isoDay(new Date()) ? '' : isoDay(new Date(updateAt)) + ' '}${new Date(updateAt).toTimeString().slice(0, 8)}`;
// warn: there is one. ok: the server said so, less than a day ago. Anything else is not known, and never green.
const updateState = () => (!updates ? '' : updates.newer ? 'warn' : updates.current && Date.now() - updateAt < 86400000 ? 'ok' : '');

function drawUpdates() {
  const b = $('updateButton'), s = updateWork ? '' : updateState();
  if (about.checkout) {
    b.textContent = 'Development copy'; b.title = 'The copy the program is made in: it never updates itself';
    $('updates').replaceChildren(formRow('This version', el('p', { id: 'appVersion' }, 'The copy the program is made in'), 'It is updated with git, not from here.'));
    return;
  }
  b.className = `small ${s}`;
  b.replaceChildren(s === 'warn' ? pill('warn', '!', 'Update available') : s === 'ok' ? pill('ok', '\u2713', 'Up to date') : updateWork || 'Check for updates');
  b.title = updateNote || (updateAt ? `Checked at ${clock()}` : 'Not checked yet');
  const busy = !!updateWork, list = updates && updates.newer ? updates.changes : [];
  const says = updateNote || (updateWork === 'Checking' ? 'Asking GitHub.' : !updates ? 'Not checked yet.'
    : updates.current ? (updateState() ? [pill('ok', '\u2713', 'Up to date'), el('span', { class: 'muted' }, ` Checked at ${clock()}`)] : `Not checked since ${clock()}.`)
    : !updates.newer ? updates.message
    : updates.more ? 'A newer version is ready. The latest changes:' : `${plural(list.length, 'change')} since this version:`);
  $('updates').replaceChildren(formRow('This version', el('div', {},
    el('p', { id: 'appVersion' }, versionText(about.version)),
    el('div', { class: 'row' }, el('button', { id: 'updateCheck', disabled: busy, onclick: checkUpdates }, updateWork === 'Checking' ? 'Checking' : 'Check for updates')),
    el('p', { id: 'updateNote', role: 'status' }, says),
    list.length ? [el('ul', { id: 'updateList' }, list.map((c) => el('li', {}, `${isoDay(new Date(c.date))}  ${c.title}`))),
      el('button', { id: 'updateNow', class: 'strong', disabled: busy, onclick: installUpdate }, updateWork === 'Updating' ? 'Updating, then restarting' : 'Update now')] : null),
  'The archive is never touched by an update. The version you have now is kept in the backups folder, and KinFolio restarts by itself.'));
}

async function askGitHub(auto) {
  updateWork = 'Checking'; updateNote = ''; updates = null; drawUpdates();
  try { updates = await api('POST', '/api/update/check', { auto }); }
  catch (e) { updateNote = `The check failed: ${e.message}`; }
  finally { updateAt = Date.now(); updateWork = ''; drawUpdates(); }
}
async function checkUpdates() { if (!updateWork) await askGitHub(false); }
const installUpdate = guard(async () => {
  updateWork = 'Updating'; drawUpdates();
  try {
    await api('POST', '/api/update/install', { sha: updates.changes[0].sha });
    await restartServer();
  } catch (e) { updateWork = ''; drawUpdates(); throw e; }
});
// Stays where you are, unless there is something to show
$('updateButton').addEventListener('click', async () => {
  if (updateWork) return;
  if (!about.checkout && updateState() !== 'warn') await checkUpdates();
  if (about.checkout || updateNote || (updates && !updates.current)) location.hash = 'settings';
});
function startUpdates(app) { about = app; drawUpdates(); if (app.checkDue) askGitHub(true); }
