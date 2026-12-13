"use strict";
/* Job Finder (all sites): a tab bar. Each tab shows that site's own finder page (served by the site's own server);
   this page only starts them, shows their live counts and switches between them. */
const $ = (s) => document.querySelector(s);
const panes = {};              // key -> { pane, frame, down, wasUp }
let sites = [], active = null;

const fmt = (n) => (n == null ? "–" : n.toLocaleString());
const base = (s) => `http://${location.hostname}:${s.port}/`;

function pickInitial() {
  const want = decodeURIComponent(location.hash.slice(1));   // no #tab in the address = the first tab, All Jobs
  return sites.some((s) => s.key === want) ? want : sites[0] && sites[0].key;
}

function ensurePane(s) {
  if (panes[s.key]) return panes[s.key];
  const pane = document.createElement("div"); pane.className = "pane"; pane.hidden = true;
  const frame = document.createElement("iframe"); frame.title = s.label + " jobs";
  const down = document.createElement("div"); down.className = "down"; down.hidden = true;
  down.innerHTML = `<h2>${s.label} isn't running</h2><p>Its finder (port ${s.port}) is not answering. Starting it takes a couple of seconds.</p><button class="btn" type="button">Start ${s.label}</button>`;
  down.querySelector("button").onclick = async (e) => {
    e.currentTarget.disabled = true; e.currentTarget.textContent = "Starting…";
    await fetch("/api/sites/start", { method: "POST", body: JSON.stringify({ key: s.key }) });
    refresh();
  };
  pane.append(frame, down);
  $("#stage").appendChild(pane);
  return (panes[s.key] = { pane, frame, down, wasUp: false });
}

function renderTabs() {
  const bar = $("#tabs");
  bar.onwheel = (e) => { if (e.deltaX === 0) bar.scrollLeft += e.deltaY; };
  bar.innerHTML = "";
  for (const s of sites) {
    const b = document.createElement("button");
    b.className = "tab" + (s.up ? " up" : ""); b.role = "tab"; b.dataset.key = s.key;
    b.setAttribute("aria-selected", s.key === active);
    b.title = s.up ? `${fmt(s.open)} open · ${fmt(s.all)} stored` : "not running";
    b.innerHTML = `<span class="dot"></span><span>${s.label}</span><span class="count">${s.up ? fmt(s.open) : "off"}</span>`;
    b.onclick = () => select(s.key);
    bar.appendChild(b);
  }
}

function syncPanes() {
  for (const s of sites) {
    const p = ensurePane(s);
    const loaded = !!p.frame.getAttribute("src");
    if (s.up && !p.wasUp && loaded) p.frame.src = base(s);                      // it was down and came back: reload its page
    if (s.up && s.key === active && !loaded) p.frame.src = base(s);             // a tab loads the first time it is opened
    p.wasUp = s.up;
    p.down.hidden = s.up;
    p.frame.hidden = !s.up;
    p.pane.hidden = s.key !== active;
  }
}

function select(key) {
  active = key;
  localStorage.setItem("finder.tab", key);
  history.replaceState(null, "", "#" + encodeURIComponent(key));
  renderTabs(); syncPanes();
}

async function refresh() {
  try { sites = await (await fetch("/api/sites")).json(); } catch { return; }
  if (!active) active = pickInitial();
  renderTabs(); syncPanes();
  const down = sites.filter((s) => !s.up).length;
  $("#note").textContent = down ? `${down} site${down > 1 ? "s" : ""} not running` : "";
}

refresh();
setInterval(refresh, 5000);          // keeps the counts live: an update in a site's own page shows here within seconds

/* reload by itself when this server restarts or a page file changes */
(() => {
  let seen = null;
  setInterval(async () => {
    try {
      const v = (await (await fetch("/api/version", { cache: "no-store" })).json()).v;
      if (seen === null) seen = v; else if (v !== seen) location.reload();
    } catch (e) { /* restarting: keep trying */ }
  }, 1500);
})();
