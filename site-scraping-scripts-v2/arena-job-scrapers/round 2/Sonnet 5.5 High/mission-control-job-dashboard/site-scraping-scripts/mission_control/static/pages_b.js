"use strict";
/* Pages: Triage, Applications, Employers, Sources, Insights, Tools */

/* ======================================================================= TRIAGE */
MC.pages.triage = async function (root, ctx) {
  let strongOnly = ctx.params.getAll("band").join() === "Strong";
  let newOnly = ctx.params.get("new") === "1";
  let queue = [], total = 0, i = 0;
  const undo = [], cache = {};
  const my = MC.state.loadId;
  const box = h("div", { class: "triage" });
  const head = h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Triage"), h("p", { class: "sub" }, "One job at a time. Save the good ones, dismiss the rest. Your best matches come first.")),
    h("label", { class: "chk" }, h("input", { type: "checkbox", checked: strongOnly, onchange: (e) => { strongOnly = e.target.checked; loadQueue(); } }), "Strong only"),
    h("label", { class: "chk" }, h("input", { type: "checkbox", checked: newOnly, onchange: (e) => { newOnly = e.target.checked; loadQueue(); } }), "New only"));
  root.append(head, box);

  const detail = (j) => {
    const k = j.src + "\u0000" + j.job_id;
    if (!cache[k]) cache[k] = api("/api/job?src=" + enc(j.src) + "&job_id=" + enc(j.job_id));
    return cache[k];
  };
  async function loadQueue() {
    const p = new URLSearchParams();
    if (strongOnly) p.append("band", "Strong");
    if (newOnly) p.set("new", "1");
    const r = await attempt(() => api("/api/triage?" + p));
    if (!r) return;
    queue = r.rows; total = r.total; i = 0; undo.length = 0;
    show();
  }
  async function next() { i++; show(); }
  async function show() {
    if (my !== MC.state.loadId) return;
    if (!queue.length || i >= queue.length) {
      box.replaceChildren(h("div", { class: "card" }, h("h2", {}, queue.length ? "End of this batch" : "All caught up 🎉"),
        h("p", { class: "muted" }, queue.length ? "You have gone through the first " + queue.length + " jobs." : "No undecided Strong/Possible open jobs are left. Re-scoring or a new scrape will bring more."),
        h("div", { class: "actionbar" }, queue.length ? h("button", { class: "btn primary", onclick: loadQueue }, "Load more") : null, h("a", { class: "btn", href: "#/home" }, "Back to Today"))));
      return;
    }
    const j = queue[i];
    if (queue[i + 1]) detail(queue[i + 1]);
    box.replaceChildren(h("div", { class: "card" }, h("p", { class: "muted" }, "Loading…")));
    const d = await attempt(() => detail(j));
    if (!d || my !== MC.state.loadId || queue[i] !== j) return;
    const topReasons = d.score ? d.score.reasons.slice().sort((a, b) => Math.abs(b.points) - Math.abs(a.points)).slice(0, 4) : [];
    const pct = Math.round((100 * i) / queue.length);
    const prog = h("i", {}); prog.style.width = pct + "%";
    const doSave = async (todo) => {
      if (!await attempt(() => api("/api/save", { src: j.src, job_id: j.job_id }))) return;
      if (todo) await attempt(() => api("/api/app", { src: j.src, job_id: j.job_id, status: "to do" }));
      undo.push({ type: "save", j, idx: i, was: d.saved !== null, todo });
      toast(todo ? "Saved and marked 'to do'" : "Saved"); next();
    };
    const doDismiss = async () => {
      if (!await attempt(() => api("/api/dismiss", { src: j.src, job_id: j.job_id }))) return;
      undo.push({ type: "dismiss", j, idx: i }); toast("Dismissed"); next();
    };
    const doUndo = async () => {
      const u = undo.pop();
      if (!u) { toast("Nothing to undo"); return; }
      if (u.type === "dismiss") await attempt(() => api("/api/dismiss", { src: u.j.src, job_id: u.j.job_id, undo: true }));
      else if (!u.was) await attempt(() => api("/api/unsave", { src: u.j.src, job_id: u.j.job_id }));
      delete cache[u.j.src + "\u0000" + u.j.job_id];
      i = u.idx; toast("Undone"); show();
    };
    const open = () => { if (d.job_url) window.open(d.job_url, "_blank", "noopener"); else toast("This job has no web link", true); };
    MC.pageKeys = (e) => {
      const k = e.key.toLowerCase();
      if (k === "s") doSave(false); else if (k === "a") doSave(true); else if (k === "x") doDismiss();
      else if (k === "j" || k === "arrowright" || k === " ") next(); else if (k === "k" || k === "arrowleft") { i = Math.max(0, i - 1); show(); }
      else if (k === "o") open(); else if (k === "u") doUndo(); else if (k === "enter") go(jobHref(j.src, j.job_id)); else return false;
      return true;
    };
    const warn = [];
    if (d.closed) warn.push(h("div", { class: "alert" }, "Counts as closed: " + d.closed_reasons.join(" ")));
    if (d.dupc) warn.push(h("div", { class: "alert warn" }, d.dupc + " other advert(s) repeat this one - they are hidden."));
    box.replaceChildren(h("div", { class: "progress" }, prog),
      h("div", { class: "card" },
        h("div", { class: "muted" }, plural(total - i, "job") + " left · " + d.source),
        h("h1", { class: "big-title" }, d.title || "(untitled)"),
        h("div", { class: "sub" }, [d.company, d.location, d.salary].filter(Boolean).join("  ·  ")),
        h("div", { class: "badges" }, d.closing ? badge("closes " + d.closing + " (" + daysText(d.days_left) + ")", d.days_left <= 3 ? "urgent" : d.days_left <= 14 ? "soon" : "") : badge("no closing date"),
          d.score && d.score.level ? badge(d.score.level) : null, d.score && d.score.sector ? badge(d.score.sector) : null, d.is_new ? badge("new", "new") : null,
          d.score && d.score.uk && d.score.uk !== "UK" ? badge(d.score.uk, "warn") : null, d.saved ? badge("already saved", "saved") : null),
        warn,
        h("div", { class: "job", style: null }, scorePill(d.score ? d.score.value : null, d.score ? d.score.band : null, true),
          h("div", { class: "job-main" }, h("b", {}, d.score ? d.score.band + " match" : "Not scored"),
            h("ul", { class: "reasons" }, topReasons.map((r) => h("li", {}, h("span", { class: "pts " + (r.points >= 0 ? "pos" : "neg") }, (r.points >= 0 ? "+" : "") + r.points), r.text))))),
        d.description_known ? h("div", { class: "excerpt" }, clip(d.description, 1800)) : h("p", { class: "muted" }, "No description saved by this source."),
        h("div", { class: "btns" },
          h("button", { class: "btn good", onclick: () => doSave(false) }, h("span", { class: "kbd" }, "S"), "Save"),
          h("button", { class: "btn primary", onclick: () => doSave(true) }, h("span", { class: "kbd" }, "A"), "Save + to do"),
          h("button", { class: "btn danger", onclick: doDismiss }, h("span", { class: "kbd" }, "X"), "Not interested"),
          h("button", { class: "btn", onclick: next }, h("span", { class: "kbd" }, "J"), "Skip for now"),
          h("button", { class: "btn", onclick: open }, h("span", { class: "kbd" }, "O"), "Open advert"),
          h("button", { class: "btn ghost", onclick: doUndo }, h("span", { class: "kbd" }, "U"), "Undo"),
          h("a", { class: "btn ghost", href: jobHref(j.src, j.job_id) }, h("span", { class: "kbd" }, "↵"), "Full page"))));
  }
  await loadQueue();
};

/* ======================================================================= APPLICATIONS */
MC.pages.applications = async function (root) {
  const d = await api("/api/applications");
  const cols = [["saved", "Saved · decide"], ["to do", "To do"], ["ready", "Ready"], ["applied", "Applied"], ["interview", "Interview"], ["offer", "Offer"], ["closed", "Rejected / skipped"]];
  const colOf = (i) => (i.stage === "saved" || i.stage === "new" ? "saved" : (i.stage === "rejected" || i.stage === "skip") ? "closed" : i.stage);
  const card = (i) => {
    const key = i.src ? jobHref(i.src, i.job_id) : null;
    return h("div", { class: "kcard" },
      h("div", { class: "t" }, key ? h("a", { href: key }, i.title || i.job_id) : (i.title || i.job_id)),
      h("div", { class: "job-meta" }, [i.company, i.source].filter(Boolean).join(" · ")),
      h("div", { class: "badges" }, i.closing ? badge("closes " + i.closing + (i.days_left !== null ? " (" + daysText(i.days_left) + ")" : ""), i.days_left !== null && i.days_left <= 3 && i.days_left >= 0 ? "urgent" : i.days_left !== null && i.days_left <= 7 ? "soon" : "") : null,
        i.band ? badge(i.band + " " + i.score) : null, i.closed ? badge("closed", "closed") : null),
      i.next ? h("div", { class: "next" }, "→ " + i.next) : null,
      i.note ? h("div", { class: "job-meta" }, "📝 " + clip(i.note, 90)) : null,
      i.src ? selectBox([["", "Move to…"], ["to do", "to do"], ["ready", "ready"], ["applied", "applied"], ["interview", "interview"], ["offer", "offer"], ["rejected", "rejected"], ["skip", "skip"]], "",
        async (v) => { if (v && await attempt(() => api("/api/app", { src: i.src, job_id: i.job_id, status: v }))) { toast("Moved to " + v); MC.render({ keepScroll: true }); } }) : null);
  };
  const board = h("div", { class: "board" }, cols.map(([k, label]) => {
    const items = d.items.filter((i) => colOf(i) === k);
    return h("div", { class: "col" }, h("h3", {}, h("span", {}, label), h("span", {}, items.length)), items.length ? items.map(card) : h("p", { class: "muted" }, "–"));
  }));
  root.append(h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Applications"), h("p", { class: "sub" }, "Everything you saved or are tracking, and what needs doing next."))),
    d.attention.length ? h("div", { class: "card" }, h("h2", {}, "Needs attention"), d.attention.map((i) => h("div", { class: "job" },
      h("span", { class: "score " + (i.days_left !== null && i.days_left <= 3 ? "strong" : "possible") }, i.days_left !== null && i.days_left >= 0 ? i.days_left + "d" : "!"),
      h("div", { class: "job-main" }, h("a", { class: "job-title", href: jobHref(i.src, i.job_id) }, i.title), h("div", { class: "job-meta" }, i.company || ""), h("div", { class: "next muted" }, "→ " + i.next))))) : null,
    d.items.length ? board : h("div", { class: "card" }, h("p", { class: "empty" }, "Nothing saved or tracked yet. Press ☆ on any job, or use Triage.")));
};

/* ======================================================================= EMPLOYERS */
MC.pages.employers = async function (root, ctx) {
  const st = stateFromParams(ctx.params);
  if (!st.band.length) st.band = ["Strong", "Possible"];
  const results = h("div", {});
  const set = (k) => (v) => { st[k] = v; st.page = 1; load(); };
  const meta = MC.state.meta;
  root.append(h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Employers"), h("p", { class: "sub" }, "Jobs grouped by employer: who is hiring for the kind of role you want."))),
    h("div", { class: "filters" },
      h("input", { type: "search", class: "wide", placeholder: "Keywords (e.g. graduate, policy)…", value: st.q, oninput: debounce((e) => { st.q = e.target.value; st.page = 1; load(); }, 250) }),
      multiSelect("Score", ["Strong", "Possible", "Weak", "No"], st.band, set("band")),
      multiSelect("Source", meta.sources.map((s) => ({ value: s.key, label: s.label })), st.src, set("src")),
      multiSelect("UK", ["UK", "Unclear", "Not UK"], st.uk, set("uk"))), results);
  async function load() {
    const my = ++MC.state.loadId;
    const p = paramsFromState(st, true);
    history.replaceState(null, "", "#/employers?" + p);
    const r = await attempt(() => api("/api/employers?" + p));
    if (!r || my !== MC.state.loadId) return;
    const lp = (name) => { const q = paramsFromState(st); q.set("company", name); return "#/search?" + q; };
    results.replaceChildren(h("div", { class: "card" }, h("p", { class: "muted" }, r.total.toLocaleString() + " employers"),
      h("table", {}, h("thead", {}, h("tr", {}, ["Employer", "Strong", "Possible", "Jobs", "Best", "Closes first", "Sources"].map((x) => h("th", {}, x)))),
        h("tbody", {}, r.rows.map((e) => h("tr", { class: "click", onclick: () => go(lp(e.name)) },
          h("td", {}, h("a", { href: lp(e.name) }, e.name)), h("td", {}, e.strong || 0), h("td", {}, e.possible || 0), h("td", {}, e.n), h("td", {}, e.best == null ? "–" : e.best), h("td", {}, e.soonest || "–"), h("td", {}, e.sources)))))),
      r.pages > 1 ? h("div", { class: "pager" }, h("button", { class: "btn", disabled: r.page <= 1, onclick: () => { st.page = r.page - 1; load(); } }, "← Previous"),
        h("span", { class: "muted" }, "Page " + r.page + " of " + r.pages), h("button", { class: "btn", disabled: r.page >= r.pages, onclick: () => { st.page = r.page + 1; load(); } }, "Next →")) : null);
  }
  await load();
};

/* ======================================================================= SOURCES */
MC.pages.sources = async function (root) {
  const r = await api("/api/sources");
  const o = r.overview;
  const ix = o.index;
  const diskPct = Math.min(100, (100 * o.disk_mb) / o.disk_limit_mb);
  const diskFill = h("i", {}); diskFill.style.width = Math.max(1, diskPct) + "%";
  const overview = h("div", { class: "card" }, h("h2", {}, "Data health"),
    h("div", { class: "tiles" },
      h("div", { class: "tile" }, h("b", {}, o.sources_ok + "/" + o.sources_total), h("span", {}, "sources readable")),
      h("div", { class: "tile" }, h("b", {}, o.jobs.toLocaleString()), h("span", {}, "jobs indexed")),
      h("div", { class: "tile" }, h("b", {}, o.scored_pct + "%"), h("span", {}, "have a score")),
      h("div", { class: "tile" }, h("b", {}, o.scored_at ? o.scored_at.slice(5, 10) : "–"), h("span", {}, "last scored")),
      h("div", { class: "tile" }, h("b", {}, o.lifecycle_time ? o.lifecycle_time.slice(5, 10) : "–"), h("span", {}, "open/closed run"))),
    o.warnings.length ? h("ul", { class: "warnlist" }, o.warnings.map((w) => h("li", { class: w.level }, w.text))) : h("p", { class: "muted" }, "✓ Scores and open/closed data look up to date."),
    h("p", { class: "muted" }, "Mission Control uses " + o.disk_mb + " MB of its " + o.disk_limit_mb + " MB limit."), h("div", { class: "track" }, diskFill),
    h("div", { class: "actionbar" }, h("button", { class: "btn", onclick: async () => { await attempt(() => api("/api/index/refresh", { force: true })); toast("Re-reading every database in the background"); } }, "↻ Re-read all sources"),
      h("a", { class: "btn", href: "#/tools" }, "Re-score / recompute →")));
  const fieldNames = [["title", "title"], ["company", "company"], ["location", "location"], ["salary", "salary"], ["description", "description"], ["posted", "posted date"], ["closing", "closing date"], ["first_seen", "first seen"]];
  const cards = r.sources.map((s) => {
    const fields = s.status === "ok" ? fieldNames.map(([k, l]) => {
      const fill = h("i", {}); fill.style.width = (s.fields[k] || 0) + "%";
      return h("div", { class: "mini" }, h("span", {}, l), h("div", { class: "track" }, fill), h("span", {}, Math.round(s.fields[k] || 0) + "%"));
    }) : [];
    const lc = s.lc ? ["open", "stale", "missing", "unknown", "none"].filter((k) => s.lc[k]).map((k) => k + " " + s.lc[k]).join(" · ") : "";
    return h("div", { class: "card" },
      h("h2", {}, h("span", { class: "dot " + (s.status === "ok" ? "ok" : s.status === "error" ? "error" : "") }), s.label,
        h("span", { class: "muted" }, s.status === "ok" ? plural(s.n, "job") : s.status === "missing" ? "not found" : s.status)),
      s.status === "ok" ? h("dl", { class: "facts" },
        h("dt", {}, "Database changed"), h("dd", {}, ageText(s.file_time) + " · " + s.size_mb + " MB"),
        h("dt", {}, "Newest first seen"), h("dd", {}, s.newest_first_seen || (s.has_first_seen === false ? "this database has no first_seen" : "–")),
        h("dt", {}, "Newest last seen"), h("dd", {}, s.newest_last_seen || "–"),
        h("dt", {}, "Newest posted"), h("dd", {}, s.newest_posted || "–"),
        h("dt", {}, "Scored"), h("dd", {}, s.scored + " of " + s.n + " (" + (s.n ? Math.round((100 * s.scored) / s.n) : 0) + "%) · " + s.strong + " strong"),
        h("dt", {}, "Closed"), h("dd", {}, s.closed + " (by any rule)"), h("dt", {}, "Tracker"), h("dd", {}, lc || "–")) : h("p", { class: "muted" }, s.path),
      fields.length ? h("details", {}, h("summary", { class: "muted" }, "How complete are the fields?"), h("div", {}, fields)) : null,
      s.warnings.length ? h("ul", { class: "warnlist" }, s.warnings.map((w) => h("li", { class: w.level }, w.text))) : null,
      s.status === "ok" ? h("div", { class: "actionbar" }, h("a", { class: "btn sm", href: "#/search?src=" + enc(s.key) }, "Browse")) : null);
  });
  root.append(h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Sources & data health"), h("p", { class: "sub" }, "Is the data fresh, complete and scored? Index: " + (ix.fts ? "fast full-text search" : "basic search (this Python has no FTS5)") + "."))),
    overview, h("div", { class: "src" }, cards));
};

/* ======================================================================= INSIGHTS */
function dayChart(days) {
  const W = 640, H = 170, pad = 24, bw = (W - pad) / days.length;
  const max = Math.max(4, ...days.map((d) => d.all));
  const svg = svgEl("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", "aria-label": "New jobs per day" });
  days.forEach((d, i) => {
    const x = pad + i * bw + 1, base = H - 18;
    const parts = [[d.strong, "var(--strong)"], [d.possible, "var(--possible)"], [Math.max(0, d.all - d.strong - d.possible), "var(--no)"]];
    let y = base;
    parts.forEach(([n, c]) => { const hh = (n / max) * (H - 36); if (hh > 0) { y -= hh; svg.append(svgEl("rect", { x, y, width: Math.max(2, bw - 3), height: hh, fill: c, rx: 2 }, svgEl("title", {}, d.date + ": " + d.all + " new"))); } });
    if (i % 5 === 0) svg.append(svgEl("text", { x, y: H - 4 }, d.date.slice(5)));
  });
  svg.append(svgEl("text", { x: 0, y: 12 }, String(max)));
  return svg;
}

MC.pages.insights = async function (root) {
  const d = await api("/api/insights");
  const wk = d.closing_weeks.map((n, i) => ({ label: i === 0 ? "this week" : i === 1 ? "next week" : "in " + (i + 1) + " weeks", n }));
  root.append(h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Insights"), h("p", { class: "sub" }, "The shape of the market, and of your own search."))),
    h("div", { class: "card" }, h("h2", {}, "New jobs per day · last 30 days", h("span", { class: "muted" }, "green = Strong, orange = Possible")), dayChart(d.perday)),
    h("div", { class: "grid2" },
      h("div", {}, h("div", { class: "card" }, h("h2", {}, "Good jobs closing, next 8 weeks"), bars(wk, { color: "var(--possible)" })),
        h("div", { class: "card" }, h("h2", {}, "Employers with the most Strong jobs"), bars(d.employers, { href: (i) => "#/search?company=" + enc(i.label) + "&band=Strong" })),
        h("div", { class: "card" }, h("h2", {}, "Good jobs by source"), bars(d.by_source))),
      h("div", {}, h("div", { class: "card" }, h("h2", {}, "Open jobs by score band"), bars(d.bands, {})),
        h("div", { class: "card" }, h("h2", {}, "Good jobs by level"), bars(d.levels, { color: "var(--strong)" })),
        h("div", { class: "card" }, h("h2", {}, "Good jobs by sector"), bars(d.sectors, { color: "var(--strong)" })),
        h("div", { class: "card" }, h("h2", {}, "My funnel"), bars(d.funnel, { color: "var(--brand)" })))));
};

/* ======================================================================= TOOLS */
MC.pages.tools = async function (root) {
  const my = MC.state.loadId;
  const [tools, feats, ix] = await Promise.all([api("/api/tools"), api("/api/features"), api("/api/index/status")]);
  const log = h("pre", { class: "log", hidden: true });
  const runBox = h("div", { class: "card" }, h("h2", {}, "Refresh the data"), h("p", { class: "muted" }, "These rewrite their own databases. Mission Control keeps showing the old data until they finish, then updates by itself. One at a time."));
  const btns = h("div", { class: "actionbar" });
  runBox.append(btns, log);
  let since = 0;
  async function poll() {
    if (my !== MC.state.loadId) return;
    const s = await attempt(() => api("/api/run/status?since=" + since));
    if (!s) return;
    btns.replaceChildren(...s.jobs.map((j) => h("button", { class: "btn primary", disabled: s.running || !j.installed, title: j.note, onclick: async () => { since = 0; log.textContent = ""; if (await attempt(() => api("/api/run/start", { key: j.key }))) poll(); } },
      (s.running && s.label === j.label ? "⏳ " : "▶ ") + j.label + (j.installed ? "" : " (not found)"))));
    if (s.lines.length) { log.hidden = false; log.textContent += s.lines.join("\n") + "\n"; log.scrollTop = log.scrollHeight; }
    since = s.next;
    if (s.running) setTimeout(poll, 1000);
    else if (s.exit !== null && s.exit !== undefined && log.textContent) { btns.append(h("span", { class: s.exit === 0 ? "muted" : "badge closed" }, s.exit === 0 ? "✓ finished" : "finished with errors (exit " + s.exit + ")")); }
  }
  poll();

  const toolCard = (t) => h("div", { class: "card" }, h("h2", {}, t.icon + " " + t.label, h("span", { class: "dot " + (t.state === "running" ? "running" : "") })),
    h("p", { class: "muted" }, t.note + " · " + t.state), h("a", { class: "btn primary", href: "/go/tool?key=" + enc(t.key) }, t.state === "running" ? "Open" : "Start & open"));
  const featRows = feats.features.length ? feats.features.map((f) => h("tr", {}, h("td", {}, h("span", { class: "dot " + f.state }), " " + f.label), h("td", {}, f.state), h("td", { class: "muted" }, f.detail ? clip(f.detail, 160) : f.folder),
    h("td", {}, f.ok ? [h("button", { class: "btn sm", onclick: async () => { await attempt(() => api("/api/features/start", { key: f.key })); toast("Starting " + f.label + "…"); setTimeout(() => MC.render({ keepScroll: true }), 2500); } }, "Start"), " ",
      h("a", { class: "btn sm", href: "/go/feature?" + new URLSearchParams({ key: f.key, kind: "card", path: "/" }) }, "Open")] : null)))
    : [h("tr", {}, h("td", { colspan: "4", class: "muted" }, "No plug-ins installed. A plug-in is a folder next to this one containing feature.json - see the README."))];

  const keys = [["⌘/Ctrl K", "Command palette: jump anywhere, search, run things"], ["/", "Search"], ["g h", "Go to Today"], ["g s", "Search"], ["g t", "Triage"], ["g a", "Applications"], ["g e", "Employers"], ["g d", "Data health (Sources)"], ["g i", "Insights"],
    ["", "In triage:"], ["S", "save"], ["A", "save + mark to do"], ["X", "not interested"], ["J / →", "skip for now"], ["K / ←", "previous"], ["O", "open advert"], ["U", "undo"], ["Enter", "full job page"],
    ["", "On a job page:"], ["s", "save / unsave"], ["x", "dismiss / restore"], ["o", "open advert"]];
  root.append(h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Tools & plug-ins"), h("p", { class: "sub" }, "Your other tools, one click away - started for you when they are not running."))),
    runBox,
    h("div", { class: "grid3" }, tools.tools.map(toolCard)),
    h("div", { class: "card" }, h("h2", {}, "🧩 Plug-ins"), h("table", {}, h("tbody", {}, featRows))),
    h("div", { class: "card" }, h("h2", {}, "Index"), h("p", { class: "muted" }, (ix.running ? ix.phase + " …" : "Idle") + " · " + ix.size_mb + " MB · " + (ix.fts ? "FTS5 search" : "basic search") + (ix.last_finished ? " · last update " + when(ix.last_finished) + " (" + ix.last_seconds + " s)" : "")),
      h("button", { class: "btn", onclick: async () => { await attempt(() => api("/api/index/refresh", { force: true })); toast("Re-reading every database in the background"); } }, "↻ Rebuild index")),
    h("div", { class: "card" }, h("h2", {}, "Keyboard shortcuts"), h("div", { class: "helpgrid" }, keys.map(([k, v]) => k ? [h("span", { class: "kbd" }, k), h("span", {}, v)] : [h("b", {}, v), h("span", {})]))));
};
