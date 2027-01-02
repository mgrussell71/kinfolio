// Help: a short walk through the app. Each step opens its place, dims the page except its areas (a ring round each) and explains
// them. It never starts by itself: Help in the top bar, or the welcome page.
'use strict';
const TOUR = [
  { on: 'home', at: ['#page'], title: 'The welcome page', text: 'Why this archive exists, in the words of whoever made it, and who you are. KinFolio, at the top left, always leads back here.' },
  { on: 'tree', at: ['#page'], title: 'The family tree', text: 'KinFolio keeps the family\u2019s photos, videos and papers on one drive. Here you start from a person. Press somebody to stand in the middle, and open their life from there.' },
  { on: 'chronicle', at: ['a.place[href="#chronicle"]', '#page'], title: 'The chronicle', text: 'The same family, by time. Open a decade, a year, a month or a day, and see what happened then.' },
  { on: 'events', at: ['a.place[href="#events"]', '#page'], title: 'Events', text: 'A wedding, a summer, a birthday: each has a page with its people, photos and stories. KinFolio also offers photos that are probably an event.' },
  { on: 'places', at: ['a.place[href="#places"]', '#page'], title: 'Places', text: 'Where the family lived and travelled, on a map. A spot with a question mark has photos, but no name yet.' },
  { on: 'dating', at: ['a.place[href="#dating"]', '#page'], title: 'Date Photos', text: 'Photos without a date, with what KinFolio can guess from what is around them. A year is worth a lot already.' },
  { on: 'tree', at: ['#goto'], title: 'Go to someone', text: 'Type a few letters of a name, from any page: a person, a place, an event or an album.' },
  { on: 'tree', at: ['#me'], title: 'Who are you?', text: 'KinFolio remembers who said what. And when it knows who you are in the tree, it says what everybody is to you: your aunt, your great-grandfather.' },
  { on: 'add', at: ['a.place[href="#add"]', '#addBox'], title: 'Add photos', text: 'Choose a folder. The files are copied, never changed, and what is here already is skipped. Afterwards you see what is still to do, such as faces without a name. A family tree file (.ged) can come along.' },
  { on: 'find', at: ['a.place[href="#find"]', '#page'], title: 'Find', text: 'Combine a word, a person, a year and a place, all together. To browse everything, or the albums, choose Photos and Papers. The / key goes to the words, and the ruler below shows the years. Tick many at once, and tag them together.' },
  { on: 'find', at: ['.f-quick', '#page'], title: 'Quick tags', text: 'Give a key a person, place, event, album or date. Then go through the photos with the arrow keys and press it to tag. Pressing it again takes the tag off.' },
  { on: 'faces', at: ['a.place[href="#faces"]', '#page'], title: 'Give faces a name', text: 'KinFolio finds the faces and puts those that look alike together. You say who it is, once. Every photo with a name becomes part of that person\u2019s life.' },
  { on: 'review', at: ['a.place[href="#review"]', '#page'], title: 'To Answer', text: 'Guesses wait here for your yes or no. When two people said something different, both answers are kept until somebody settles it.' },
  { on: 'stories', at: ['a.place[href="#stories"]', '#page'], title: 'Stories', text: 'Press Tell a story, choose a photo and write down what you remember. All stories and letters can be read here, like a book.' },
  { on: 'drives', at: ['a.place[href="#drives"]', '#page'], title: 'Drives', text: 'Make a full copy for somebody else in the family, and merge the two later: both then have everything. START HERE on the drive says how to open it, on any computer.' },
  { on: 'settings', at: ['#updatesBox'], title: 'Updates', text: 'New steps arrive as updates, and so do the parts that others made, such as the video tools. Nothing is fetched until you say so. The archive is never touched by an update.' },
  { on: 'settings', at: ['#looksBox'], title: 'Light or dark', text: 'Follow Windows, or choose light or dark yourself, each with its own palette.' },
  { on: 'tree', at: ['.topbar'], title: 'The top bar', text: 'Always in view: the PC and account KinFolio runs on, updates, Settings, Restart app and Quit. Help shows this tour again.' },
];
let tourAt = -1, tourFrom = '';

const tourAreas = () => TOUR[tourAt].at.map((s) => document.querySelector(s)).filter((e) => e && e.getClientRects().length);
const goTo = (place) => { history.replaceState(null, '', '#' + place); readRoute(true); };
function tourOpen(on) {
  show('tour', on);
  for (const e of [document.querySelector('.topbar'), $('banner'), $('app')]) e.inert = on;    // the page behind it can't be used meanwhile
}
function startTour() {
  if (tourAt >= 0) return;
  tourFrom = location.hash.slice(1) || HOME;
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
  const a = tourAreas()[0], seen = a && a.getBoundingClientRect();
  if (a && !a.closest('.topbar') && (seen.top > innerHeight - 60 || seen.bottom < 60)) a.scrollIntoView({ block: a.offsetHeight > innerHeight * 0.6 ? 'start' : 'center' });      // a page that filled itself pushed it out of sight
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
// Pages fill themselves a moment later: then the areas are somewhere else
for (const e of [$('page'), $('p-settings')]) new ResizeObserver(() => placeTour()).observe(e);
