// UniHub scraper: paste into Chrome DevTools > Console while logged in to
// https://unihub.bath.ac.uk (any page). Start receiver.py first (python3 receiver.py).
// Plain GETs only: it does NOT send the "viewed" request that opening a job page sends.
// TYPE_OF_WORK = null scrapes ALL opportunity types (no filter). Set a number (1323 = Graduate roles - immediate start) to filter.
(async () => {
  const TYPE_OF_WORK = null, SITE = 2, SIZE = 20, DELAY_MS = 400;
  const RECEIVER = 'http://127.0.0.1:61641/';
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  let saved = 0, failed = 0, page = 0, totalPages = 1, stop = false;
  const skipped = [];
  while (page < totalPages && !stop) {
    const r = await fetch(`/services/students/jobs/search?studentSiteId=${SITE}${TYPE_OF_WORK ? '&typeOfWork=' + TYPE_OF_WORK : ''}&pageIndex=${page}&pageSize=${SIZE}&saveAsRecent=false`);
    if (!r.ok) { console.error('Stopping: list page', page, 'returned', r.status); break; }
    const j = (await r.json()).items;
    totalPages = j.totalPages;
    for (const item of j.items) {
      await sleep(DELAY_MS);
      const d = await fetch(`/services/students/jobs/${item.id}?studentSiteId=${SITE}`);
      if (d.status === 404) { skipped.push(item.id); console.warn('Skipping job', item.id, '(404, probably withdrawn)'); continue; }
      if (!d.ok) { console.error('Stopping: job', item.id, 'returned', d.status); stop = true; break; }
      const detail = await d.json();
      const p = await fetch(RECEIVER, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ item, detail }) });
      p.ok ? saved++ : failed++;
    }
    console.log(`page ${page + 1}/${totalPages} done. saved=${saved} failed=${failed}`);
    page++;
  }
  console.log(`${stop ? 'STOPPED EARLY' : 'FINISHED'}. saved=${saved} failed=${failed} skipped(404)=${skipped.length}`, skipped);
})();
