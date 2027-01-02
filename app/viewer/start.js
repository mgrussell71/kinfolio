// START HERE.html: which way in suits this computer, and what the archive holds. The page is complete without this.
'use strict';
(() => {
  const $ = (id) => document.getElementById(id), many = (n, one, more = `${one}s`) => `${n.toLocaleString('en-US')} ${n === 1 ? one : more}`;
  const make = (tag, text) => { const e = document.createElement(tag); e.textContent = text; return e; };

  // Windows 10 and 11 both call themselves 10
  const says = navigator.userAgent, windows = /Windows NT (\d+)/.exec(says), able = !!windows && Number(windows[1]) >= 10;
  const name = windows ? (able ? 'Windows' : 'an older Windows') : /iPhone|iPad|iPod/.test(says) ? 'iPhone or iPad software' : /Android/.test(says) ? 'Android' : /CrOS/.test(says) ? 'ChromeOS' : /Mac OS X|Macintosh/.test(says) ? 'macOS' : /Linux|X11/.test(says) ? 'Linux' : '';
  if (name) $('best').textContent = able ? 'This computer runs Windows, so both work here. Choose KinFolio to do everything, or the Viewer for a quick look.'
    : windows ? 'This computer runs an older Windows. KinFolio needs Windows 10 or 11, so use the Viewer here.' : `This computer runs ${name}. KinFolio itself needs Windows, so use the Viewer here.`;
  $(able || !name ? 'app' : 'viewer').classList.add(name ? 'best' : 'either');

  // viewer/data/about.js, the next script on the page, calls this
  window.KF = { about(a) {
    const t = a.types || {}, those = [t.photo && many(t.photo, 'photo'), t.video && many(t.video, 'film'), t.sound && many(t.sound, 'recording'), t.document && many(t.document, 'paper'), a.people && many(a.people, 'person', 'people')].filter(Boolean);
    const years = a.years && a.years.length ? [a.years[0][0], a.years[a.years.length - 1][0]] : null, when = new Date(a.written);
    $('inside').textContent = [those.join(', '), years && (years[0] === years[1] ? `from ${years[0]}` : `from ${years[0]} to ${years[1]}`), !Number.isNaN(when.getTime()) && `last updated ${when.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}`].filter(Boolean).join(' \u00B7 ');
    if (a.welcome && a.welcome.length) {
      for (const [by, text] of a.welcome) {
        const long = text.length > 700, box = make('div', long ? `${text.slice(0, 600).replace(/\s+\S*$/, '')}\u2026` : text); box.className = 'prose'; $('words').append(box);
        if (by) { const p = make('p', by); p.className = 'muted'; $('words').append(p); }
        if (long) { const more = make('a', 'Read it all in the Viewer'); more.href = 'KinFolio%20Viewer.html#welcome'; const p = make('p', ''); p.append(more); $('words').append(p); }
      }
      $('words').classList.remove('hidden');
    }
    if (a.return_to) { $('found').querySelector('p').textContent = a.return_to; $('found').classList.remove('hidden'); }
  } };
})();
