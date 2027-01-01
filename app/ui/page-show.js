// The slideshow, for the whole family on a sofa. #show?f=<filters as JSON>, &from=<item>. It fills the window; the buttons come when the mouse moves or a key is pressed.
'use strict';
(() => {
  const SPEEDS = [['10', 'Slow'], ['6', 'Normal'], ['3', 'Quick']], LONGEST = 700;
  let cameFrom = false;      // whether there is a page of KinFolio to go back to
  window.addEventListener('hashchange', (e) => { const old = new URL(e.oldURL).hash; if (/^#show/.test(location.hash) && !/^#show/.test(old)) cameFrom = old.length > 1; });

  page('show', { title: 'Slideshow', ruler: true, bare: true, async draw(host, mine) {
    host.append(el('h1', { class: 'skip' }, 'Slideshow'));
    const strip_ = $('ruler'); strip_.classList.add('t-show');
    const PART = Number(mine.query.part) || 60; let run = 0;      // run: which start this is. What was asked for an earlier one comes too late
    let filters = {}; try { filters = JSON.parse(mine.query.f || '{}') || {}; } catch (e) { /* everything */ }
    let slides = [], lo = 0, hi = 0, total = 0, at = -1, timer = 0, hide = 0, playing = true, loading = null, lock = null, shown = null, over = false, seconds = prefs.get('showSeconds', '6'), words = prefs.get('showWords', '1') !== '0';
    const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches, leave = () => { clearTimeout(timer); clearTimeout(hide); strip_.classList.remove('t-show', 't-awake'); host.querySelectorAll('video, audio').forEach((f) => f.pause()); if (lock) lock.release().catch(() => {}); if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); };
    const close = () => { if (cameFrom) history.back(); else go('chronicle'); };
    const get = (more) => ask('show/slides', { filters, limit: PART, ...more });
    try { await live.ready(); } catch (e) { leave(); throw e; }
    if (mine.gone) { leave(); return undefined; }

    const stage = el('div', { class: 't-stage' }), says = el('p', { class: 'skip', role: 'status' }), where = el('span', { class: 'small', role: 'status' }), line = el('i', {});
    const icon = (label, sign, fn) => el('button', { type: 'button', 'aria-label': label, title: label, onclick: fn }, sign), stop = icon('Pause', '\u275A\u275A', () => pause()), wordsOn = el('button', { type: 'button', 'aria-pressed': String(words), onclick: () => { words = !words; prefs.set('showWords', words ? '1' : '0'); wordsOn.setAttribute('aria-pressed', String(words)); host.classList.toggle('t-quiet', !words); } }, 'Words');
    const full = () => { (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {}); };
    const bar = el('div', { class: 't-bar', role: 'group', 'aria-label': 'The slideshow' }, icon('The one before', '\u2039', () => step(-1)), stop, icon('The next one', '\u203A', () => step(1)), where, el('span', { class: 'gap' }), seg('How fast', SPEEDS, seconds, (v) => { seconds = v; prefs.set('showSeconds', v); document.activeElement.blur(); clock(); }), wordsOn, el('button', { type: 'button', onclick: full }, 'Full screen'), el('button', { type: 'button', onclick: close }, 'Close'));
    host.append(stage, says, bar, el('div', { class: 't-line', 'aria-hidden': 'true' }, line)); host.classList.toggle('t-quiet', !words);
    const wake = () => { host.classList.add('t-awake'); strip_.classList.add('t-awake'); clearTimeout(hide); hide = setTimeout(() => { if (playing && !bar.contains(document.activeElement) && !strip_.contains(document.activeElement) && !bar.matches(':hover') && !strip_.matches(':hover')) { host.classList.remove('t-awake'); strip_.classList.remove('t-awake'); } else if (playing) wake(); }, 3200); };

    // ---- one slide
    const names = (list) => (list.length > 2 ? `${list.slice(0, -1).join(', ')} and ${list.at(-1)}` : list.join(' and '));
    const story = (s) => (s.stories && s.stories[0] ? chron.shorter(s.stories[0].text, LONGEST) : '');
    function draw(slide) {
      const box = el('div', { class: `t-slide ${slide.card ? `t-card ${slide.card}` : ''}` }); let film = null;
      if (slide.card) { box.append(el('div', {}, slide.when ? el('p', { class: 'muted' }, slide.when) : null, el('p', { class: 't-cardTitle' }, slide.title), slide.text ? el('p', { class: 't-cardText' }, chron.shorter(slide.text, LONGEST)) : null)); return { box, film }; }
      const { row } = slide;
      if (row.type === 'video' && !slide.broken) { film = el('video', { src: pic.view(row), poster: pic.thumb(row), playsinline: true }); box.append(film); }
      else if (row.type === 'sound') { film = el('audio', { src: pic.view(row) }); box.append(el('div', { class: 't-sound' }, el('p', { class: 't-cardTitle' }, `\u266A ${row.title || row.name}`)), film); }
      else box.append(el('img', { class: slide.broken ? 't-lost' : '', src: slide.broken ? pic.thumb(row) : pic.view(row), alt: row.title || row.name }));
      const said = story(slide), below = [row.date ? `${whenText(row)[0].toUpperCase()}${whenText(row).slice(1)}` : '', slide.place, names(slide.people)].filter(Boolean).join(' \u00B7 ');
      box.append(el('div', { class: 't-words' }, row.title && row.title_status !== 'suggested' ? el('p', { class: 't-title' }, row.title) : null, said ? el('p', { class: 't-said' }, `\u201C${said}\u201D`, el('span', { class: 'muted' }, ` ${slide.stories[0].by || ''}`)) : null, below ? el('p', {}, below) : null));
      return { box, film };
    }
    // How long it stays: a story takes time to read, a card less than a picture
    const stay = (slide) => { const base = Number(seconds), text_ = slide.card ? slide.text || '' : words ? story(slide) : ''; return slide.card ? Math.max(base * .6, Math.min(30, 2.5 + text_.length / 15)) : Math.max(base, text_ ? Math.min(50, text_.length / 14 + 3) : 0); };
    function clock() {
      clearTimeout(timer); if (!playing || !shown || mine.gone) return;
      const { film, slide } = shown;
      if (film) { film.play().catch(() => { film.muted = true; film.play().catch(() => { if (shown && shown.film === film && playing && !mine.gone) timer = setTimeout(() => step(1), Number(seconds) * 1000); }); }); return; }
      timer = setTimeout(() => step(1), stay(slide) * 1000);
    }
    const clear = () => { for (const old of [...stage.children]) { old.querySelectorAll('video, audio').forEach((f) => f.pause()); if (smooth) { old.classList.add('t-gone'); setTimeout(() => old.remove(), 800); } else old.remove(); } };
    function display() {
      const slide = slides[at], { box, film } = draw(slide); clearTimeout(timer); clear(); over = false; stage.append(box); shown = { slide, film };
      if (film) { film.onended = () => { if (playing && shown && shown.film === film) step(1); }; film.onerror = () => { if (playing && shown && shown.film === film) { clearTimeout(timer); timer = setTimeout(() => step(1), 2000); } }; }
      const nth = lo + slides.slice(0, at + 1).filter((s) => s.row).length || 1; where.textContent = `${nth.toLocaleString()} of ${total.toLocaleString()}`; line.style.width = `${(100 * nth) / Math.max(1, total)}%`;
      ruler.at(/^\d{3}[\dX]/.test(slide.home) ? slide.home : ''); if (!playing) says.textContent = slide.card ? slide.title : `${slide.row.title || slide.row.name}, ${whenText(slide.row)}`;
      const next = slides.slice(at + 1, at + 4).find((s) => s.row && s.row.type === 'photo' && !s.broken); if (next) new Image().src = pic.view(next.row);
      if (slides.length - at < 15) more(); clock();
    }
    const more = () => { if (loading || hi >= total) return loading; const mine_ = run; loading = get({ offset: hi }).then((got) => { if (mine_ !== run) return; slides.push(...got.slides); hi = Math.min(total, hi + PART); }).catch((e) => banner(e.message)).finally(() => { if (mine_ === run) loading = null; }); return loading; };
    let stepping = false;
    async function step(by) {
      if (stepping || mine.gone) return; stepping = true;
      try {
        if (over) { if (by < 0) { over = false; at = slides.length - 1; display(); } return; }
        const mine_ = run; while (at + by >= slides.length && hi < total) { const before = hi; await more(); if (mine_ !== run) return; if (mine.gone || hi === before) break; }
        if (at + by < 0 && lo > 0) { const from = Math.max(0, lo - PART), got = await get({ offset: from, limit: lo - from }); if (mine.gone || mine_ !== run) return; slides.unshift(...got.slides); at += got.slides.length; lo = from; }
        if (mine.gone || at + by < 0) return;
        if (at + by >= slides.length) finish(); else { at += by; display(); }
      } finally { stepping = false; }
    }
    async function begin(what) { clearTimeout(timer); const mine_ = ++run; loading = null; const got = await get(what); if (mine.gone || mine_ !== run) return; slides = got.slides; total = got.total; lo = got.offset; hi = Math.min(total, lo + PART); at = 0; if (slides.length) display(); }
    function finish() {
      clearTimeout(timer); clear(); shown = null; over = true; at = slides.length; line.style.width = '100%';
      stage.append(el('div', { class: 't-slide t-card' }, el('div', {}, el('p', { class: 't-cardTitle' }, 'To be continued'), el('p', { class: 'row centre' }, button('Play again', () => { if (!playing) pause(); return begin({ offset: 0 }); }, 'strong'), button('Close', close))))); wake();
    }
    function pause() { playing = !playing; stop.textContent = playing ? '\u275A\u275A' : '\u25B6'; stop.setAttribute('aria-label', playing ? 'Pause' : 'Play'); stop.title = playing ? 'Pause' : 'Play'; if (!playing) { clearTimeout(timer); if (shown && shown.film) shown.film.pause(); } else if (over) begin({ offset: 0 }).catch((e) => banner(e.message)); else clock(); wake(); }

    host.addEventListener('mousemove', wake); host.addEventListener('focusin', wake); host.addEventListener('touchstart', wake, { passive: true }); strip_.addEventListener('mousemove', wake); strip_.addEventListener('focusin', wake);
    stage.addEventListener('click', (e) => { if (!e.target.closest('button')) pause(); });
    const off = keys((e) => { const what = { ArrowRight: () => step(1), ArrowLeft: () => step(-1), ' ': pause, Escape: close, f: full, w: () => wordsOn.click() }[e.key]; if (what) { e.preventDefault(); Promise.resolve(what()).catch((x) => banner(x.message)); } });
    ruler.filter(filters); ruler.choose((year) => begin({ year: Number(year) }).catch((e) => banner(e.message)), { quiet: true });
    if (navigator.wakeLock) navigator.wakeLock.request('screen').then((l) => { if (mine.gone) l.release(); else lock = l; }).catch(() => {});
    const end = () => { off(); strip_.removeEventListener('mousemove', wake); strip_.removeEventListener('focusin', wake); leave(); };
    try { await begin(mine.query.from ? { from: mine.query.from } : { offset: 0 }); } catch (e) { if (mine.gone) { end(); return undefined; } stage.append(el('div', { class: 't-slide t-card' }, el('div', {}, el('p', { class: 't-cardText' }, e.message), el('p', { class: 'row centre' }, button('Close', close))))); return end; }
    if (!mine.gone && !total) { stage.append(el('div', { class: 't-slide t-card' }, el('div', {}, el('p', { class: 't-cardTitle' }, 'Nothing to show yet'), el('p', { class: 't-cardText' }, 'There are no photos or films in this choice.'), el('p', { class: 'row centre' }, button('Close', close, 'strong'))))); where.textContent = ''; }
    wake(); return end;
  } });
})();
