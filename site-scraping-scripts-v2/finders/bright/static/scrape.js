"use strict";
/* Update-jobs panel: runs brightnetwork.py through the finder server and shows its progress. */
(() => {
  const $ = (s) => document.querySelector(s);
  const modal = $("#scrapeModal");
  let timer = null, typesLoaded = false, lines = [], runStarted = null;
  const radio = (name) => (document.querySelector(`input[name=${name}]:checked`) || {}).value;
  const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

  async function loadTypes() {
    const o = await (await fetch("/api/scrape/options")).json();
    const box = $("#scrapeTypes");
    box.innerHTML = o.types.map((t) =>
      `<label class="check"><input type="checkbox" value="${esc(t.name)}"><span>${esc(t.name)} <small>(${t.have.toLocaleString()} stored)</small></span></label>`).join("");
    typesLoaded = true;
  }
  const ticked = () => [...document.querySelectorAll("#scrapeTypes input:checked")].map((i) => i.value);

  function show(running) {
    $("#scrapeForm").hidden = running;
    $("#scrapeRun").hidden = !running;
  }
  async function open() {
    modal.hidden = false;
    if (!typesLoaded) await loadTypes();
    lines = [];
    const s = await (await fetch("/api/scrape/status")).json();
    if (s.running || s.finished) { show(true); render(s); poll(); } else show(false);
  }
  const close = () => { modal.hidden = true; clearTimeout(timer); };

  function render(s) {
    $("#runStep").textContent = s.running ? (s.stopping ? "Stopping..." : s.step || "Working") : (s.result || "Done");
    $("#runProgress").textContent = [s.progress, (s.new || s.refreshed) ? `${s.new} new · ${s.refreshed} refreshed` : ""].filter(Boolean).join(" · ");
    const secs = Math.round(((s.finished || Date.now() / 1000) - s.started));
    $("#runTime").textContent = s.started ? `· ${Math.floor(secs / 60)}m ${secs % 60}s` : "";
    const m = (s.progress || "").match(/(\d+) of (\d+)/);
    const track = $(".bar-track");
    track.classList.toggle("busy", s.running && !m);
    $("#runBar").style.width = m ? (100 * m[1] / Math.max(1, m[2])) + "%" : (s.running ? "" : "100%");
    const log = $("#runLog"), atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
    if (s.started !== runStarted) { runStarted = s.started; lines = []; }   // a different run: start the log again
    lines = lines.concat(s.log || []);
    log.textContent = lines.join("\n");
    if (atEnd) log.scrollTop = log.scrollHeight;
    $("#runResult").textContent = s.running ? "" : s.result;
    $("#scrapeStop").hidden = !s.running;
    $("#scrapeBack").hidden = s.running;
  }
  async function poll() {
    clearTimeout(timer);
    let s;
    try { s = await (await fetch("/api/scrape/status?since=" + lines.length)).json(); } catch { timer = setTimeout(poll, 3000); return; }
    render(s);
    if (s.running) timer = setTimeout(poll, 1500);
    else if (typeof load === "function") load(true);   // refresh the job list in the page
  }
  async function start(plan) {
    const body = { types: ticked(), depth: radio("depth"), scope: radio("scope"), pages: +$("#pages").value, limit: +$("#limit").value,
      sort: $("#sortBy").value, keyword: $("#keyword").value, delay: +$("#delay").value,
      backup: $("#optBackup").checked, logos: $("#optLogos").checked, auto_click: $("#optAutoClick").checked, plan };
    const r = await fetch("/api/scrape/start", { method: "POST", body: JSON.stringify(body) });
    const j = await r.json();
    if (!j.ok) { alert(j.error || "Could not start."); return; }
    show(true); poll();
  }

  $("#scrapeOpen").onclick = open;
  $("#scrapeClose").onclick = close;
  modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  $("#scrapeGo").onclick = () => start(false);
  $("#scrapePlan").onclick = () => start(true);
  $("#scrapeStop").onclick = async () => { await fetch("/api/scrape/stop", { method: "POST", body: "{}" }); poll(); };
  $("#scrapeBack").onclick = () => show(false);
  $("#typesAll").onclick = () => document.querySelectorAll("#scrapeTypes input").forEach((i) => (i.checked = true));
  $("#typesNone").onclick = () => document.querySelectorAll("#scrapeTypes input").forEach((i) => (i.checked = false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) close(); });
})();
