"use strict";
/* Update-jobs panel (UniHub). UniHub needs the student's login, so the reading happens in the user's own logged-in
   browser tab: this panel starts a run, hands over the script to paste there, and shows the progress it reports. */
(() => {
  const $ = (s) => document.querySelector(s);
  const modal = $("#scrapeModal");
  let timer = null, lines = [], runStarted = null, scriptFor = null;
  const radio = (name) => (document.querySelector(`input[name=${name}]:checked`) || {}).value;

  function show(running) {
    $("#scrapeForm").hidden = running;
    $("#scrapeRun").hidden = !running;
  }
  async function loadHave() {
    try {
      const o = await (await fetch("/api/scrape/options")).json();
      $("#haveLine").textContent = `${o.have.toLocaleString()} UniHub jobs stored` + (o.updated ? ` · database last changed ${o.updated}` : "") + ".";
    } catch { /* leave the line empty */ }
  }
  async function open() {
    modal.hidden = false;
    lines = [];
    loadHave();
    const s = await (await fetch("/api/scrape/status")).json();
    if (s.running || s.finished) { show(true); render(s); poll(); } else show(false);
  }
  const close = () => { modal.hidden = true; clearTimeout(timer); };

  /* the script that goes into the UniHub tab's console; each run has its own */
  async function loadScript(autoCopy) {
    const r = await fetch("/api/unihub/script");
    if (!r.ok) return;
    const text = await r.text();
    $("#scriptText").value = text;
    scriptFor = runStarted;
    if (autoCopy) await copy(true);
  }
  async function copy(quiet) {
    const text = $("#scriptText").value;
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch {
      const t = $("#scriptText"); t.closest("details").open = true; t.focus(); t.select();
      try { ok = document.execCommand("copy"); } catch { ok = false; }
    }
    $("#copyNote").textContent = ok ? "Copied. Paste it in the UniHub console." : "Could not copy by itself: the script is selected below, press Cmd/Ctrl+C.";
    return ok;
  }

  function render(s) {
    $("#runStep").textContent = s.running ? (s.step || "Working") : (s.result || "Done");
    $("#runProgress").textContent = [s.progress, (s.new || s.refreshed) ? `${s.new} new · ${s.refreshed} refreshed` : ""].filter(Boolean).join(" · ");
    const secs = Math.round(((s.finished || Date.now() / 1000) - s.started));
    $("#runTime").textContent = s.started ? `· ${Math.floor(secs / 60)}m ${secs % 60}s` : "";
    const m = (s.progress || "").match(/(\d+) of (\d+)/);
    const track = $(".bar-track");
    track.classList.toggle("busy", s.running && !m);
    $("#runBar").style.width = m ? (100 * m[1] / Math.max(1, m[2])) + "%" : (s.running ? "" : "100%");
    const log = $("#runLog"), atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
    if (s.started !== runStarted) { runStarted = s.started; lines = []; scriptFor = null; }   // a different run: start the log again
    lines = lines.concat(s.log || []);
    log.textContent = lines.join("\n");
    if (atEnd) log.scrollTop = log.scrollHeight;
    $("#runResult").textContent = s.running ? "" : s.result;
    $("#runWait").hidden = !(s.running && !s.contacted);
    if (s.running && !s.contacted && scriptFor !== runStarted) loadScript(false);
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
    const body = { mode: radio("mode"), delay: +$("#delay").value, backup: $("#optBackup").checked };
    const r = await fetch("/api/scrape/start", { method: "POST", body: JSON.stringify(body) });
    const j = await r.json();
    if (!j.ok) { alert(j.error || "Could not start."); return; }
    lines = [];
    show(true);
    const s = await (await fetch("/api/scrape/status")).json();
    runStarted = s.started;
    await loadScript(true);
    render(s); poll();
  }

  $("#scrapeOpen").onclick = open;
  $("#scrapeClose").onclick = close;
  modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  $("#scrapeGo").onclick = start;
  $("#copyScript").onclick = () => copy(false);
  $("#scrapeStop").onclick = async () => { await fetch("/api/scrape/stop", { method: "POST", body: "{}" }); poll(); };
  $("#scrapeBack").onclick = () => show(false);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) close(); });
})();
