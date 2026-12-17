"use strict";
/* Update-jobs panel: runs the site's own scraper through this finder's server and shows its progress.
   The same file in finder_prospects, finder_targetjobs and finder_milkround: every option in the form carries
   data-opt="<name>" and is sent as it is; ticked job types go as "types". */
(() => {
  const $ = (s) => document.querySelector(s);
  const modal = $("#scrapeModal");
  let timer = null, lines = [], runStarted = null;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  async function loadOptions() {
    const o = await (await fetch("/api/scrape/options")).json();
    const box = $("#scrapeTypes");
    if (box) {
      const was = new Set([...box.querySelectorAll("input:checked")].map((i) => i.value));
      box.innerHTML = (o.types || []).map((t) =>
        `<label class="check"><input type="checkbox" value="${esc(t.name)}"${was.has(t.name) ? " checked" : ""}><span>${esc(t.name)} <small>(${t.have.toLocaleString()} stored)</small></span></label>`).join("");
    }
    const full = o.last_full && o.last_full.date ? ` Last full update: ${o.last_full.date} (the site listed ${o.last_full.site_total.toLocaleString()}).` : " No full update from this page yet.";
    const need = o.need_details != null ? ` ${o.need_details.toLocaleString()} open jobs still need their full description.` : "";
    $("#haveLine").textContent = `${o.have.toLocaleString()} jobs stored, ${o.open.toLocaleString()} open` + (o.updated ? `; database last changed ${o.updated}.` : ".") + full + need;
  }
  const ticked = () => [...document.querySelectorAll("#scrapeTypes input:checked")].map((i) => i.value);

  function collect() {
    const body = { types: ticked() };
    document.querySelectorAll("#scrapeForm [data-opt]").forEach((el) => {
      const k = el.dataset.opt;
      if (el.type === "checkbox") body[k] = el.checked;
      else if (el.type === "radio") { if (el.checked) body[k] = el.value; }
      else if (el.type === "number") body[k] = +el.value;
      else body[k] = el.value;
    });
    return body;
  }

  function show(running) {
    $("#scrapeForm").hidden = running;
    $("#scrapeRun").hidden = !running;
  }
  async function open() {
    modal.hidden = false;
    loadOptions();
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
  async function start() {
    const r = await fetch("/api/scrape/start", { method: "POST", body: JSON.stringify(collect()) });
    const j = await r.json();
    if (!j.ok) { $("#formError").textContent = j.error || "Could not start."; return; }
    $("#formError").textContent = "";
    show(true); poll();
  }

  $("#scrapeOpen").onclick = open;
  $("#scrapeClose").onclick = close;
  modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  $("#scrapeGo").onclick = start;
  $("#scrapeStop").onclick = async () => { await fetch("/api/scrape/stop", { method: "POST", body: "{}" }); poll(); };
  $("#scrapeBack").onclick = () => { show(false); loadOptions(); };
  const all = $("#typesAll"), none = $("#typesNone");
  if (all) all.onclick = () => document.querySelectorAll("#scrapeTypes input").forEach((i) => (i.checked = true));
  if (none) none.onclick = () => document.querySelectorAll("#scrapeTypes input").forEach((i) => (i.checked = false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) close(); });
})();
