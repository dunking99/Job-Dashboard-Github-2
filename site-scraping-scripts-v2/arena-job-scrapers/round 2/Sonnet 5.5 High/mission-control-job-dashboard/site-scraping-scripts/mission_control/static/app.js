"use strict";
/* Mission Control - shell, router, command palette, keyboard shortcuts. */

const NAV = [["home", "🏠", "Today"], ["triage", "⚡", "Triage"], ["search", "🔎", "Search"], ["applications", "📋", "Applications"],
  ["employers", "🏢", "Employers"], ["insights", "📈", "Insights"], ["sources", "🩺", "Data health"], ["tools", "🧰", "Tools"]];
MC.state.navId = 0;
let mainEl = null, bannerEl = null, sideDyn = null, wasRunning = false;

function parseRoute() {
  const raw = location.hash.replace(/^#\/?/, "");
  const q = raw.indexOf("?");
  const path = q >= 0 ? raw.slice(0, q) : raw;
  const params = new URLSearchParams(q >= 0 ? raw.slice(q + 1) : "");
  const parts = path.split("/").filter(Boolean);
  return { page: parts[0] || "home", parts: parts.slice(1), params };
}

MC.render = async function (opts) {
  opts = opts || {};
  const y = window.scrollY;
  const r = parseRoute();
  const nav = ++MC.state.navId;
  MC.state.loadId++;
  MC.pageKeys = null;
  MC.currentJob = null;
  document.querySelectorAll(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === r.page || (r.page === "job" && a.dataset.page === "search")));
  if (!opts.keepScroll) mainEl.replaceChildren(h("p", { class: "muted" }, "Loading…"));
  const root = h("div", { class: "page" });
  try {
    await (MC.pages[r.page] || MC.pages.home)(root, { parts: r.parts, params: r.params });
  } catch (e) {
    root.replaceChildren(h("div", { class: "card" }, h("h2", {}, "That did not load"), h("p", {}, e.message), h("button", { class: "btn", onclick: () => MC.render() }, "Try again")));
  }
  if (nav !== MC.state.navId) return;
  mainEl.replaceChildren(root);
  if (opts.keepScroll) window.scrollTo(0, y); else window.scrollTo(0, 0);
  if (r.page === "search") { const q = document.getElementById("q"); if (q && !q.value) q.focus(); }
};

/* ---------- theme ---------- */
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("mc-theme", t); } catch (e) { /* private mode */ }
}
function toggleTheme() { applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"); }

/* ---------- sidebar ---------- */
MC.refreshSidebar = async function () {
  const [f, s] = await Promise.all([api("/api/features").catch(() => ({ features: [] })), api("/api/saved_searches?counts=0").catch(() => ({ searches: [] }))]);
  MC.state.features = f.features;
  const kids = [];
  if (s.searches.length) {
    kids.push(h("h4", {}, "Saved searches"));
    s.searches.forEach((x) => kids.push(h("div", { class: "nav small", style: null },
      h("a", { href: "#/search?" + paramsFromState(stateFromObject(x.params)).toString(), title: "Open this search" }, h("span", { class: "ico" }, "🔖"), clip(x.name, 24),
        h("button", { class: "icon-btn", style: null, title: "Delete this saved search", onclick: async (e) => { e.preventDefault(); e.stopPropagation(); if (await attempt(() => api("/api/search/delete", { id: x.id }))) { toast("Deleted"); MC.refreshSidebar(); } } }, "×")))));
  }
  const okf = f.features.filter((x) => x.ok);
  if (f.features.length) {
    kids.push(h("h4", {}, "Plug-ins"));
    f.features.forEach((x) => kids.push(h("div", { class: "nav small" }, x.ok
      ? h("a", { href: "/go/feature?" + new URLSearchParams({ key: x.key, kind: "card", path: "/" }), title: x.state }, h("span", { class: "dot " + x.state }), clip(x.label, 24))
      : h("a", { href: "#/tools", title: x.error || "broken" }, h("span", { class: "dot broken" }), clip(x.label, 24)))));
  }
  sideDyn.replaceChildren(...kids);
  return okf;
};

function buildShell() {
  mainEl = h("div", { class: "main-inner" });
  bannerEl = h("div", {});
  sideDyn = h("div", {});
  const nav = h("nav", { class: "nav" }, NAV.map(([k, ico, label]) => h("a", { href: "#/" + k, "data-page": k }, h("span", { class: "ico" }, ico), label)));
  const side = h("aside", { class: "side" }, h("div", { class: "brand" }, h("img", { src: "/static/icon.svg", alt: "" }), "Mission Control"), nav, sideDyn,
    h("h4", {}, "Display"), h("div", { class: "nav small" }, h("a", { href: "#/tools", onclick: (e) => { e.preventDefault(); toggleTheme(); } }, h("span", { class: "ico" }, "🌓"), "Light / dark")));
  const top = h("div", { class: "topbar" }, h("button", { class: "cmdbtn", onclick: openPalette }, "🔍 Jump to anything…", h("span", { class: "grow" }), h("span", { class: "kbd" }, navigator.platform.includes("Mac") ? "⌘K" : "Ctrl K")),
    h("span", { class: "grow" }), h("span", { class: "muted" }, "press ? for help"));
  document.getElementById("app").replaceChildren(h("div", { class: "shell" }, side, h("main", { class: "main" }, top, bannerEl, mainEl)));
}

/* ---------- background index progress ---------- */
async function pollIndex() {
  let delay = 6000;
  try {
    const ix = await api("/api/index/status");
    if (ix.running) {
      delay = 1500;
      const pct = ix.total ? Math.round((100 * ix.done) / ix.total) : 5;
      const fill = h("i", {}); fill.style.width = Math.max(4, pct) + "%";
      bannerEl.replaceChildren(h("div", { class: "banner" }, h("b", {}, ix.first_build ? "Building the search index for the first time… " : "Refreshing the index… "),
        ix.phase + "  (" + ix.done + " of " + ix.total + " sources, " + ix.rows.toLocaleString() + " jobs read)",
        h("div", { class: "muted" }, ix.first_build ? "One-off, takes a minute or two. You can already browse what is ready; it only reads your databases, never changes them." : "You can keep working; results update when it finishes."),
        h("div", { class: "bar" }, fill)));
    } else {
      bannerEl.replaceChildren();
      if (wasRunning) {
        try { MC.state.meta = await api("/api/meta"); } catch (e) { /* keep old filter lists */ }
        const p = parseRoute().page;
        if (["home", "search", "applications", "sources", "employers", "insights"].includes(p) && !document.querySelector(".overlay")) MC.render({ keepScroll: true });
        else toast("Fresh data has been indexed");
      }
    }
    wasRunning = ix.running;
  } catch (e) { /* server restarting - try again */ }
  setTimeout(pollIndex, delay);
}

/* ---------- command palette ---------- */
function openPalette() {
  if (document.querySelector(".overlay")) { closeOverlay(); return; }
  const base = [
    ...NAV.map(([k, ico, label]) => ({ label: "Go to " + label, ico, run: () => go("#/" + k), words: label })),
    { label: "Search jobs", ico: "🔎", run: () => go("#/search"), words: "find" },
    { label: "Show Strong matches", ico: "⭐", run: () => go("#/search?band=Strong"), words: "best strong" },
    { label: "Show jobs closing this week", ico: "⏰", run: () => go("#/search?closing=7&band=Strong&band=Possible&sort=closing"), words: "deadline" },
    { label: "Show new jobs since my last visit", ico: "🆕", run: () => go("#/search?new=1&band=Strong&band=Possible"), words: "new" },
    { label: "Show jobs I saved", ico: "★", run: () => go("#/search?saved=yes&state=all"), words: "shortlist" },
    { label: "Re-score all jobs", ico: "▶", run: async () => { if (await attempt(() => api("/api/run/start", { key: "score" }))) go("#/tools"); }, words: "relevance" },
    { label: "Recompute open / closed", ico: "▶", run: async () => { if (await attempt(() => api("/api/run/start", { key: "lifecycle" }))) go("#/tools"); }, words: "lifecycle" },
    { label: "Mark everything as seen", ico: "✓", run: async () => { await attempt(() => api("/api/mark_seen", {})); toast("Marked as seen"); MC.render({ keepScroll: true }); }, words: "new" },
    { label: "Switch light / dark", ico: "🌓", run: toggleTheme, words: "theme" },
    { label: "Open the application desk", ico: "📝", run: () => window.open("/go/tool?key=desk", "_blank", "noopener"), words: "apply cv" },
    { label: "Open the per-site dashboards", ico: "🗂", run: () => window.open("/go/tool?key=finder_all", "_blank", "noopener"), words: "finder" },
    { label: "Open the score viewer", ico: "🎯", run: () => window.open("/go/tool?key=relevance", "_blank", "noopener"), words: "relevance" },
  ];
  (MC.state.features || []).filter((f) => f.ok).forEach((f) => base.push({ label: "Open " + f.label, ico: "🧩", run: () => window.open("/go/feature?" + new URLSearchParams({ key: f.key, kind: "card", path: "/" }), "_blank", "noopener"), words: "plugin" }));
  let jobs = [], sel = 0;
  const input = h("input", { type: "text", placeholder: "Type a page, an action, or a job to find…", autocomplete: "off" });
  const list = h("div", { class: "cmdlist" });
  const items = () => {
    const t = input.value.trim().toLowerCase();
    const cmds = base.filter((c) => !t || (c.label + " " + c.words).toLowerCase().includes(t)).slice(0, 8);
    const out = [];
    if (t) out.push({ label: "Search all jobs for “" + input.value.trim() + "”", ico: "🔎", run: () => go("#/search?q=" + enc(input.value.trim())) });
    jobs.forEach((j) => out.push({ label: j.title || "(untitled)", sub: [j.company, j.source].filter(Boolean).join(" · "), ico: j.score == null ? "–" : String(j.score), run: () => go(jobHref(j.src, j.job_id)), hint: "job" }));
    return out.concat(cmds);
  };
  const draw = () => {
    const its = items();
    sel = Math.min(sel, Math.max(0, its.length - 1));
    list.replaceChildren(...its.map((c, i) => h("div", { class: "cmd" + (i === sel ? " sel" : ""), onclick: () => { closeOverlay(); c.run(); } },
      h("span", {}, c.ico), h("span", {}, c.label, c.sub ? h("span", { class: "muted" }, "  " + c.sub) : null), c.hint ? h("span", { class: "hint" }, c.hint) : null)));
    return its;
  };
  const fetchJobs = debounce(async () => {
    const t = input.value.trim();
    if (t.length < 2) { jobs = []; draw(); return; }
    try { const r = await api("/api/search?per=6&state=all&q=" + enc(t)); if (input.value.trim() === t) { jobs = r.rows; draw(); } } catch (e) { /* ignore */ }
  }, 160);
  input.addEventListener("input", () => { sel = 0; draw(); fetchJobs(); });
  input.addEventListener("keydown", (e) => {
    const its = items();
    if (e.key === "ArrowDown") { e.preventDefault(); sel = (sel + 1) % its.length; draw(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = (sel - 1 + its.length) % its.length; draw(); }
    else if (e.key === "Enter") { e.preventDefault(); const c = its[sel]; if (c) { closeOverlay(); c.run(); } }
    else if (e.key === "Escape") closeOverlay();
  });
  const ov = h("div", { class: "overlay", onclick: (e) => { if (e.target === ov) closeOverlay(); } }, h("div", { class: "modal" }, input, list));
  document.body.append(ov);
  draw();
  input.focus();
}

/* ---------- keyboard ---------- */
let pendingG = false;
document.addEventListener("keydown", async (e) => {
  const t = e.target;
  const typing = t && (["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || t.isContentEditable);
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); return; }
  if (e.key === "Escape") { closeOverlay(); return; }
  if (typing || e.metaKey || e.ctrlKey || e.altKey || document.querySelector(".overlay")) return;
  if (MC.pageKeys && MC.pageKeys(e)) { e.preventDefault(); return; }
  const k = e.key;
  if (pendingG) {
    pendingG = false;
    const map = { h: "home", s: "search", t: "triage", a: "applications", e: "employers", d: "sources", i: "insights", o: "tools" };
    if (map[k.toLowerCase()]) { e.preventDefault(); go("#/" + map[k.toLowerCase()]); }
    return;
  }
  if (k === "g") { pendingG = true; setTimeout(() => { pendingG = false; }, 1000); return; }
  if (k === "/") { e.preventDefault(); go("#/search"); return; }
  if (k === "?") { go("#/tools"); return; }
  const d = MC.currentJob;
  if (d && parseRoute().page === "job") {
    if (k === "s") { if (await attempt(() => api(d.saved ? "/api/unsave" : "/api/save", { src: d.src, job_id: d.job_id }))) { toast(d.saved ? "Removed from shortlist" : "Saved"); MC.render({ keepScroll: true }); } }
    else if (k === "x") { if (await attempt(() => api("/api/dismiss", { src: d.src, job_id: d.job_id, undo: d.dismissed }))) { toast(d.dismissed ? "Restored" : "Dismissed"); MC.render({ keepScroll: true }); } }
    else if (k === "o") { if (d.job_url) window.open(d.job_url, "_blank", "noopener"); }
  }
});

window.addEventListener("hashchange", () => MC.render());

/* ---------- start ---------- */
(async function boot() {
  let theme = null;
  try { theme = localStorage.getItem("mc-theme"); } catch (e) { /* ignore */ }
  applyTheme(theme || (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  try {
    MC.state.meta = await api("/api/meta");
  } catch (e) {
    document.getElementById("app").replaceChildren(h("p", { class: "boot" }, "Mission Control cannot be reached: " + e.message));
    return;
  }
  buildShell();
  MC.refreshSidebar();
  setInterval(() => MC.refreshSidebar(), 20000);
  pollIndex();
  MC.render();
})();
