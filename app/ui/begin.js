// Loaded last: every page is known now. Asks how the archive is, then shows the first page.
'use strict';
sayPage(true);
readRoute(true);
guard(async () => {
  const app = await api('GET', '/api/app');
  drawMachine(app);
  startUpdates(app);
  await live.look();
})();
