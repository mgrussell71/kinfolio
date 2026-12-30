// Help: a short walk through the app. Each step opens its place, dims the page except its areas (a ring round each) and explains
// them. It starts by itself once, the first time this browser opens KinFolio. The same as in Workstation Configurator.
'use strict';
const TOUR = [
  { on: 'start', at: ['#p-start section'], title: 'Welcome to KinFolio', text: 'KinFolio keeps the family\u2019s photos, videos and documents on one drive. It is being rebuilt in small steps: this page always says what works now and what comes next.' },
  { on: 'settings', at: ['#updatesBox'], title: 'Updates', text: 'New steps arrive as updates. KinFolio looks for one each time it opens, and nothing is installed until you choose Update now. The archive is never touched by an update.' },
  { on: 'settings', at: ['#looksBox'], title: 'Light or dark', text: 'Follow Windows, or choose light or dark yourself, each with its own palette.' },
  { on: 'start', at: ['.topbar'], title: 'The top bar', text: 'Always in view: the PC and account KinFolio runs on, updates, Settings, Restart app and Quit. Help shows this tour again.' },
];
let tourAt = -1, tourFrom = '';

const tourAreas = () => TOUR[tourAt].at.map((s) => document.querySelector(s)).filter((e) => e && e.getClientRects().length);
const goTo = (place) => { history.replaceState(null, '', '#' + place); readRoute(); };
function tourOpen(on) {
  show('tour', on);
  for (const e of [document.querySelector('.topbar'), $('banner'), $('app')]) e.inert = on;    // the page behind it can't be used meanwhile
}
function startTour() {
  if (tourAt >= 0) return;
  tourFrom = location.hash.slice(1) || 'start';
  prefs.set('tourSeen', 1);
  tourOpen(true); tourStep(0);
}
function endTour() {
  if (tourAt < 0) return;
  tourAt = -1; tourOpen(false); goTo(tourFrom); $('help').focus();
}
function tourStep(i) {
  if (i >= TOUR.length) { endTour(); return; }
  tourAt = i;
  const step = TOUR[i];
  goTo(step.on);
  const [first] = tourAreas();
  if (first) first.scrollIntoView({ block: first.offsetHeight > innerHeight * 0.6 ? 'start' : 'center' });
  $('tourCount').textContent = `Step ${i + 1} of ${TOUR.length}`;
  $('tourTitle').textContent = step.title; $('tourText').textContent = step.text;
  $('tourBack').disabled = i === 0; $('tourNext').textContent = i === TOUR.length - 1 ? 'Done' : 'Next';
  placeTour(); $('tourNext').focus();
}
// The card goes below the areas, above them, or in the corner when they fill the window
function placeTour() {
  if (tourAt < 0) return;
  const W = innerWidth, H = innerHeight, card = $('tourCard'), w = card.offsetWidth, h = card.offsetHeight;
  const boxes = tourAreas().map((e) => e.getBoundingClientRect()).map((r) => ({ l: Math.max(4, r.left - 6), t: Math.max(4, r.top - 6), r: Math.min(W - 4, r.right + 6), b: Math.min(H - 4, r.bottom + 6) })).filter((r) => r.r > r.l && r.b > r.t);
  const place = (e, r) => { for (const [k, v] of Object.entries({ x: r.l, y: r.t, width: r.r - r.l, height: r.b - r.t })) e.setAttribute(k, v); return e; };
  $('tourHoles').replaceChildren(...boxes.map((r) => { const e = place(document.createElementNS('http://www.w3.org/2000/svg', 'rect'), r); e.setAttribute('rx', 8); return e; }));
  $('tourRings').replaceChildren(...boxes.map((r) => { const e = el('div', {}); Object.assign(e.style, { left: r.l + 'px', top: r.t + 'px', width: r.r - r.l + 'px', height: r.b - r.t + 'px' }); return e; }));
  let left = (W - w) / 2, top = (H - h) / 2;
  if (boxes.length) {
    const t = Math.min(...boxes.map((r) => r.t)), b = Math.max(...boxes.map((r) => r.b));
    left = Math.max(8, Math.min(Math.max(16, Math.min(...boxes.map((r) => r.l))), W - w - 16));
    if (b + 14 + h <= H - 8) top = b + 14; else if (t - 14 - h >= 8) top = t - 14 - h; else { left = W - w - 24; top = H - h - 24; }
  }
  card.style.left = Math.max(8, left) + 'px'; card.style.top = Math.max(8, top) + 'px';
}

$('help').addEventListener('click', startTour);
$('tourNext').addEventListener('click', () => tourStep(tourAt + 1));
$('tourBack').addEventListener('click', () => tourStep(tourAt - 1));
$('tourClose').addEventListener('click', endTour);
document.addEventListener('keydown', (e) => {
  if (tourAt < 0) return;
  if (e.key === 'Escape') { e.preventDefault(); endTour(); }
  else if (e.key === 'ArrowRight') tourStep(tourAt + 1);
  else if (e.key === 'ArrowLeft' && tourAt > 0) tourStep(tourAt - 1);
});
window.addEventListener('resize', placeTour);
