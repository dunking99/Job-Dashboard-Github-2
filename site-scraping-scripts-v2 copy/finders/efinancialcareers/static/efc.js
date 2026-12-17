"use strict";
/* eFinancialCareers only: fills the time estimates and the backup size note in the Update panel. */
(() => {
  const fill = async () => {
    const o = await (await fetch("/api/scrape/options")).json();
    document.querySelectorAll("[data-est]").forEach((el) => { el.textContent = "Takes " + ((o.estimates || {})[el.dataset.est] || "?") + "."; });
    const note = document.querySelector("#backupNote");
    if (note) note.textContent = `(copies ${(o.db_mb / 1000).toFixed(1)} GB; ${(o.free_mb / 1000).toFixed(1)} GB free now. Skipped by itself if that would leave under 2 GB.)`;
  };
  document.querySelector("#scrapeOpen").addEventListener("click", fill);
})();
