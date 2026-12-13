"use strict";
/* Pages: Home (today), Search, Job view */

function debounce(fn, ms) { let t = null; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

/* ======================================================================= HOME */
MC.pages.home = async function (root) {
  const d = await api("/api/home");
  const hr = new Date().getHours();
  const greet = hr < 12 ? "Good morning" : hr < 18 ? "Good afternoon" : "Good evening";
  const dateText = new Date(d.today + "T12:00:00").toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });

  const hero = h("div", { class: "hero" },
    h("h1", {}, greet + "."),
    h("div", {}, dateText + " · here is your briefing"),
    h("ul", {}, d.briefing.map((l) => h("li", { class: l.warn ? "warn" : "" }, "▸", h("a", { href: l.href }, l.text)))),
    h("div", { class: "actions" },
      h("a", { class: "btn", href: "#/triage" }, "⚡ Start triage"),
      h("a", { class: "btn", href: "#/search?band=Strong&band=Possible" }, "🔎 Browse good jobs"),
      d.new_all ? h("button", { class: "btn", onclick: async () => { await attempt(() => api("/api/mark_seen", {})); toast("Marked everything as seen"); MC.render(); } }, "✓ Mark all as seen") : null));

  const hv = d.health;
  const chips = [
    h("a", { class: "chip", href: "#/sources" }, h("span", { class: "dot " + (hv.sources_ok ? "ok" : "error") }), hv.sources_ok + " of " + hv.sources_total + " sources ok" + (hv.sources_missing ? " (" + hv.sources_missing + " not found)" : "")),
    h("a", { class: "chip", href: "#/sources" }, plural(hv.jobs, "job") + " indexed"),
    h("a", { class: "chip " + (hv.scored_at ? "" : "warn"), href: "#/sources" }, "scores: " + hv.scored_pct + "% covered" + (hv.scored_at ? ", " + hv.scored_at.slice(0, 10) : "")),
    h("a", { class: "chip", href: "#/sources" }, "open/closed: " + (hv.lifecycle_time ? hv.lifecycle_time.slice(0, 10) : "none")),
    h("a", { class: "chip", href: "#/tools", title: "Everything Mission Control stores, against its 600 MB limit" }, "disk " + hv.disk_mb + " / " + hv.disk_limit_mb + " MB"),
  ];
  hv.warnings.forEach((w) => chips.push(h("a", { class: "chip " + w.level, href: "#/sources" }, "⚠ " + w.text)));

  const picks = h("div", { class: "card" },
    h("h2", {}, "Today's picks", h("span", { class: "muted" }, "· " + d.picks_total + " strong open"), h("a", { class: "more", href: "#/triage" }, "Triage one by one →")),
    d.picks.length ? d.picks.map((j) => jobCard(j)) : h("p", { class: "empty" }, "No strong, open, undecided jobs right now. Check 'Browse good jobs', or re-score on the Tools page."));
  const fresh = h("div", { class: "card" },
    h("h2", {}, "New since your last visit", h("span", { class: "muted" }, "· " + d.new_all + " in total, " + d.new_good + " worth a look"),
      h("a", { class: "more", href: "#/search?new=1&band=Strong&band=Possible" }, "See all →")),
    d.new.length ? d.new.map((j) => jobCard(j)) : h("p", { class: "empty" }, "Nothing new and good since " + d.baseline.slice(0, 16) + "."));

  const wk = ["S", "M", "T", "W", "T", "F", "S"];
  const timeline = h("div", { class: "timeline" }, d.timeline.map((day, i) => {
    const dt = new Date(day.date + "T12:00:00");
    const pips = day.items.slice(0, 6).map((it) => h("span", { class: "pip" + (it.days_left <= 3 ? " hot" : "") }));
    return h("div", { class: "tday" + (i === 0 ? " today" : "") + ([0, 6].includes(dt.getDay()) ? " weekend" : ""),
      title: day.items.length ? day.date + ":\n" + day.items.map((it) => "• " + it.title).join("\n") : day.date }, wk[dt.getDay()], h("b", {}, dt.getDate()), pips);
  }));
  const deadlines = h("div", { class: "card" },
    h("h2", {}, "Deadlines · next 14 days", h("a", { class: "more", href: "#/applications" }, "Applications →")),
    timeline,
    d.deadlines.length ? d.deadlines.map((i) => h("div", { class: "job" },
      h("span", { class: "score " + (i.days_left <= 3 ? "strong" : "possible"), title: i.closing }, i.days_left === 0 ? "0d" : i.days_left + "d"),
      h("div", { class: "job-main" }, h("a", { class: "job-title", href: jobHref(i.src, i.job_id) }, i.title), h("div", { class: "job-meta" }, (i.company || "") + " · closes " + i.closing),
        h("div", { class: "badges" }, badge(i.stage, "app"))))) : h("p", { class: "empty" }, "No deadlines on your saved or tracked jobs in the next 14 days."),
    d.expired_on_list ? h("p", { class: "muted" }, plural(d.expired_on_list, "job") + " on your list " + (d.expired_on_list === 1 ? "has" : "have") + " already expired.") : null);

  const tiles = [["to do", "To do"], ["ready", "Ready"], ["applied", "Applied"], ["interview", "Interview"], ["offer", "Offer"], ["rejected", "Rejected"]];
  const appCard = h("div", { class: "card" }, h("h2", {}, "Applications", h("a", { class: "more", href: "#/applications" }, "Open board →")),
    h("div", { class: "tiles" },
      h("a", { class: "tile", href: "#/applications" }, h("b", {}, d.saved_only), h("span", {}, "saved, undecided")),
      tiles.map(([k, l]) => h("a", { class: "tile", href: "#/search?state=all&app=" + enc(k) }, h("b", {}, d.app_counts[k]), h("span", {}, l)))),
    d.applied_week ? h("p", { class: "muted" }, "You applied to " + plural(d.applied_week, "job") + " this week. 👏") : null);

  const closing = h("div", { class: "card" }, h("h2", {}, "Closing within a week · not on your list yet"),
    d.closing_soon.length ? d.closing_soon.map((j) => jobCard(j)) : h("p", { class: "empty" }, "No good jobs are about to close that you have not already saved."));

  const featBox = h("div", { class: "card", hidden: true }, h("h2", {}, "Plug-ins"), h("div", { class: "grid3" }));
  const searchBox = h("div", { class: "card", hidden: true }, h("h2", {}, "Saved searches"), h("div", {}));

  root.append(hero, h("div", { class: "strip" }, chips), h("div", { class: "grid2" }, h("div", {}, picks, fresh), h("div", {}, deadlines, appCard, closing, searchBox, featBox)));

  // loaded afterwards so they can never slow the page down
  api("/api/features/cards").then((r) => {
    if (!r.features.length) return;
    const grid = featBox.lastChild;
    for (const f of r.features) {
      if (f.state === "running" && f.cards.length) {
        f.cards.forEach((c) => grid.append(h("a", { class: "fcard", href: "/go/feature?" + new URLSearchParams({ key: f.key, kind: "card", path: c.path || "/" }) },
          h("span", { class: "muted" }, c.title), h("b", {}, c.value), h("span", { class: "muted" }, c.detail))));
      } else {
        grid.append(h("div", { class: "fcard" }, h("b", {}, f.label), h("span", { class: "muted" }, f.state === "running" ? "running" : f.state),
          f.state === "running" ? null : h("a", { class: "btn sm", href: "/go/feature?" + new URLSearchParams({ key: f.key, kind: "card", path: "/" }) }, "Start & open")));
      }
    }
    featBox.hidden = false;
  }).catch(() => {});
  api("/api/saved_searches").then((r) => {
    if (!r.searches.length) return;
    r.searches.forEach((s) => searchBox.lastChild.append(h("div", { class: "job" },
      h("div", { class: "job-main" }, h("a", { class: "job-title", href: "#/search?" + paramsFromState(stateFromObject(s.params)).toString() }, s.name),
        h("div", { class: "job-meta" }, s.total === null ? "" : plural(s.total, "match", "matches")), ),
      s.new ? badge(s.new + " new", "new") : null)));
    searchBox.hidden = false;
  }).catch(() => {});
};

/* ======================================================================= SEARCH */
const MULTI = ["src", "band", "uk", "level", "sector"];
const SINGLE = ["q", "state", "closing", "saved", "app", "rating", "sort", "min_score", "company"];
const FLAGS = ["desc", "dups", "new"];

function stateFromParams(p) {
  const st = { page: parseInt(p.get("page") || "1", 10) || 1 };
  MULTI.forEach((m) => { st[m] = p.getAll(m); });
  SINGLE.forEach((s) => { st[s] = p.get(s) || ""; });
  FLAGS.forEach((f) => { st[f] = p.get(f) === "1"; });
  return st;
}
function stateFromObject(o) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(o || {})) (Array.isArray(v) ? v : [v]).forEach((x) => p.append(k, x));
  return stateFromParams(p);
}
function paramsFromState(st, withPage) {
  const p = new URLSearchParams();
  MULTI.forEach((m) => (st[m] || []).forEach((v) => p.append(m, v)));
  SINGLE.forEach((s) => { if (st[s] && !(s === "state" && st[s] === "live") && !(s === "sort" && st[s] === "best")) p.set(s, st[s]); });
  FLAGS.forEach((f) => { if (st[f]) p.set(f, "1"); });
  if (withPage && st.page > 1) p.set("page", st.page);
  return p;
}

MC.pages.search = async function (root, ctx) {
  const st = stateFromParams(ctx.params);
  const meta = MC.state.meta, fac = meta.facets;
  const results = h("div", {});
  const note = h("p", { class: "muted" });

  const qInput = h("input", { type: "search", class: "wide", id: "q", placeholder: "Search titles, employers and places…  try:  graduate  \"policy lab\"  -senior  analyst OR researcher",
    value: st.q, oninput: debounce((e) => { st.q = e.target.value; st.page = 1; load(); }, 220) });
  const set = (k) => (v) => { st[k] = v; st.page = 1; load(); };
  const flag = (k, label, tip) => h("label", { class: "chk", title: tip || "" }, h("input", { type: "checkbox", checked: st[k], onchange: (e) => { st[k] = e.target.checked; st.page = 1; load(); } }), label);
  const bandOpts = [{ value: "Strong", label: "Strong (70+)", n: fac.bands.Strong }, { value: "Possible", label: "Possible (50–69)", n: fac.bands.Possible },
    { value: "Weak", label: "Weak (30–49)", n: fac.bands.Weak }, { value: "No", label: "No match", n: fac.bands.No }, { value: "unscored", label: "Not scored", n: fac.bands.unscored }];
  const opts = (list) => list.map((o) => ({ value: o.value, label: o.value, n: o.n }));

  const bar = h("div", { class: "filters" },
    qInput,
    selectBox([["best", "Best match first"], ["newest", "Newest first"], ["closing", "Closing soonest"], ["company", "Employer A–Z"], ["title", "Title A–Z"]], st.sort || "best", set("sort")),
  );
  const bar2 = h("div", { class: "filters" },
    multiSelect("Source", meta.sources.map((s) => ({ value: s.key, label: s.label })), st.src, set("src")),
    multiSelect("Score", bandOpts, st.band, set("band")),
    multiSelect("UK", [{ value: "UK", label: "UK" }, { value: "Unclear", label: "Unclear" }, { value: "Not UK", label: "Not UK" }], st.uk, set("uk")),
    multiSelect("Level", [{ value: "(none)", label: "(not stated)" }].concat(opts(fac.level)), st.level, set("level")),
    multiSelect("Sector", [{ value: "(none)", label: "(not stated)" }].concat(opts(fac.sector)), st.sector, set("sector")),
    selectBox([["live", "Not closed"], ["closed", "Closed only"], ["all", "Open + closed"], ["lc:open", "Tracker: open"], ["lc:stale", "Tracker: stale"], ["lc:missing", "Tracker: missing"], ["lc:unknown", "Tracker: unknown"]], st.state || "live", set("state")),
    selectBox([["", "Any closing date"], ["7", "Closes within 7 days"], ["14", "Within 14 days"], ["30", "Within 30 days"], ["any", "Has a closing date"], ["none", "No closing date"]], st.closing, set("closing")),
    selectBox([["", "Saved or not"], ["yes", "Saved only"], ["no", "Not saved"]], st.saved, set("saved")),
    selectBox([["", "Any application status"], ["tracked", "Any status"], ["untracked", "Untracked"], ["to do", "to do"], ["ready", "ready"], ["applied", "applied"], ["interview", "interview"], ["offer", "offer"], ["rejected", "rejected"], ["skip", "skip"]], st.app, set("app")),
    selectBox([["", "Any rating"], ["love", "♥ love"], ["okay", "okay"], ["no", "no"], ["unrated", "unrated"]], st.rating, set("rating")),
    flag("desc", "include description text", "Searches the first ~300 characters of each description too"),
    flag("dups", "show duplicates", "Repeats of other adverts are hidden by default"),
    flag("new", "new since last visit"),
  );
  const empLink = h("a", { class: "btn", href: "#/employers" }, "🏢 Group by employer");
  const tools = h("div", { class: "filters" },
    h("button", { class: "btn", onclick: async () => {
      const name = await ask("Save this search", "Name, e.g. Graduate finance London", "");
      if (!name) return;
      const obj = {};
      const p = paramsFromState(st);
      for (const k of new Set(p.keys())) obj[k] = p.getAll(k);
      if (await attempt(() => api("/api/search/save", { name, params: obj }))) { toast("Search saved"); MC.refreshSidebar(); }
    } }, "💾 Save search"),
    empLink,
    h("button", { class: "btn ghost", onclick: () => go("#/search") }, "Clear all"),
    st.company ? badge("employer: " + st.company, "app") : null);

  root.append(h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Search every job"), h("p", { class: "sub" }, "One search over every source. Closed jobs and duplicates are hidden unless you ask."))),
    bar, bar2, tools, note, results);

  async function load() {
    const my = ++MC.state.loadId;
    const p = paramsFromState(st, true);
    history.replaceState(null, "", "#/search" + (p.toString() ? "?" + p : ""));
    empLink.setAttribute("href", "#/employers" + (paramsFromState(st).toString() ? "?" + paramsFromState(st) : ""));
    const r = await attempt(() => api("/api/search?" + p));
    if (!r || my !== MC.state.loadId) return;
    note.textContent = r.total.toLocaleString() + " job" + (r.total === 1 ? "" : "s") + " found in " + r.ms + " ms";
    results.replaceChildren(h("div", { class: "card" }, r.rows.length ? r.rows.map((j) => jobCard(j, { onChange: () => {} })) : h("p", { class: "empty" }, "Nothing matches. Try fewer filters" + (st.state === "live" ? ", or switch 'Not closed' to 'Open + closed'." : "."))),
      r.pages > 1 ? h("div", { class: "pager" },
        h("button", { class: "btn", disabled: r.page <= 1, onclick: () => { st.page = r.page - 1; load(); window.scrollTo(0, 0); } }, "← Previous"),
        h("span", { class: "muted" }, "Page " + r.page + " of " + r.pages.toLocaleString()),
        h("button", { class: "btn", disabled: r.page >= r.pages, onclick: () => { st.page = r.page + 1; load(); window.scrollTo(0, 0); } }, "Next →")) : null);
  }
  await load();
};

/* ======================================================================= JOB VIEW */
MC.pages.job = async function (root, ctx) {
  const src = decodeURIComponent(ctx.parts[0] || ""), id = decodeURIComponent(ctx.parts.slice(1).join("/") || "");
  const d = await api("/api/job?src=" + enc(src) + "&job_id=" + enc(id));
  MC.currentJob = d;
  const again = () => MC.render({ keepScroll: true });
  const act = (path, body, msg) => async () => { if (await attempt(() => api(path, body))) { toast(msg); again(); } };

  const head = h("div", {},
    h("p", { class: "muted" }, h("a", { href: "javascript:history.back()", onclick: (e) => { e.preventDefault(); history.back(); } }, "← Back")),
    h("h1", {}, d.title || "(untitled)"),
    h("div", { class: "sub" }, d.company ? h("a", { href: "#/search?state=all&company=" + enc(d.company) }, d.company) : "employer not shown",
      "  ·  " + (d.location || "location not shown") + "  ·  " + (d.salary || "salary not shown") + "  ·  ", h("span", {}, d.source)),
    h("div", { class: "badges" }, d.is_new ? badge("new", "new") : null, d.closed ? badge("closed", "closed") : badge("open or unconfirmed"), d.dup ? badge("duplicate", "muted") : null,
      d.dupc ? badge("+" + d.dupc + " cop" + (d.dupc === 1 ? "y" : "ies"), "muted", "Other adverts repeat this one (they are hidden, never deleted)") : null,
      d.saved ? badge("saved", "saved") : null, d.track && d.track.status ? badge(d.track.status, "app") : null));

  const actions = h("div", { class: "actionbar" },
    h("button", { class: "btn " + (d.saved ? "" : "primary"), onclick: act(d.saved ? "/api/unsave" : "/api/save", { src, job_id: id }, d.saved ? "Removed from shortlist" : "Saved to shortlist") }, d.saved ? "★ Saved (click to remove)" : "☆ Save to shortlist"),
    h("button", { class: "btn", onclick: act("/api/dismiss", { src, job_id: id, undo: d.dismissed }, d.dismissed ? "Restored" : "Dismissed") }, d.dismissed ? "↺ Restore" : "✕ Not interested"),
    d.job_url ? h("a", { class: "btn", href: d.job_url }, "↗ Open advert") : null,
    d.apply_url ? h("a", { class: "btn good", href: d.apply_url }, "↗ Apply link") : null,
    h("a", { class: "btn", href: "/go/tool?" + new URLSearchParams({ key: "desk", kind: "job", src, job_id: id }), title: "Opens the application desk for this job (starts it if needed)" }, "📝 Application desk"),
    d.links.map((l) => h("a", { class: "btn", href: l.href, title: l.feature }, "🧩 " + l.label)));

  const warnings = [];
  if (d.closed) warnings.push(h("div", { class: "alert" }, h("b", {}, "This job counts as closed. "), d.closed_reasons.join(" ")));
  if (!d.job_url && d.job_url_text) warnings.push(h("div", { class: "alert warn" }, "The advert address is not a web link, so it is shown as plain text only: " + clip(d.job_url_text, 120)));
  if (!d.in_source) warnings.push(h("div", { class: "alert warn" }, "The source database could not be read just now, so only indexed details are shown."));

  const descCard = h("div", { class: "card" }, h("h2", {}, "Description"),
    d.description_known ? h("div", { class: "desc" }, d.description) : h("p", { class: "empty" }, "This source did not save a description. Use 'Open advert' to read it on the site."));

  const sideScore = h("div", { class: "card" }, h("h2", {}, "Relevance score"),
    d.score ? h("div", {}, h("div", { class: "job" }, scorePill(d.score.value, d.score.band, true), h("div", { class: "job-main" }, h("b", {}, d.score.band + " match"),
        h("div", { class: "job-meta" }, "confidence: " + (d.score.confidence || "?") + " · UK: " + (d.score.uk || "?")))),
      h("dl", { class: "facts" }, h("dt", {}, "Level"), h("dd", {}, d.score.level || "not stated"), h("dt", {}, "Sector"), h("dd", {}, d.score.sector || "not stated"),
        h("dt", {}, "Field"), h("dd", {}, d.score.field || "–"), h("dt", {}, "Years asked"), h("dd", {}, d.score.years == null ? "–" : d.score.years)),
      h("ul", { class: "reasons" }, d.score.reasons.length ? d.score.reasons.map((r) => h("li", {}, h("span", { class: "pts " + (r.points >= 0 ? "pos" : "neg") }, (r.points >= 0 ? "+" : "") + r.points), r.text)) : h("li", { class: "muted" }, "No reasons recorded.")))
      : h("p", { class: "empty" }, "Not scored yet. This job is newer than the last scoring run - run 'Re-score all jobs' on the Tools page."));

  const status = h("div", { class: "card" }, h("h2", {}, "Open or closed"),
    h("dl", { class: "facts" }, h("dt", {}, "Tracker"), h("dd", {}, d.tracker + (d.tracker_detail && d.tracker_detail.reason ? " — " + d.tracker_detail.reason : "")),
      h("dt", {}, "Closing"), h("dd", {}, d.closing ? d.closing + " (" + daysText(d.days_left) + ")" : (d.closing_raw ? d.closing_raw + " (not a date)" : "not stated")),
      d.tracker_detail ? [h("dt", {}, "Missed runs"), h("dd", {}, d.tracker_detail.runs_missed == null ? "–" : d.tracker_detail.runs_missed)] : null,
      h("dt", {}, "Duplicate"), h("dd", {}, d.dup ? "yes - a repeat of another advert" : d.dupc ? "no, and " + d.dupc + " other advert(s) repeat it" : "no")));

  const statusSel = selectBox([["", "(not tracking)"], ["to do", "to do"], ["ready", "ready"], ["applied", "applied"], ["interview", "interview"], ["offer", "offer"], ["rejected", "rejected"], ["skip", "skip"]],
    (d.track && d.track.status) || "", async (v) => { if (await attempt(() => api("/api/app", { src, job_id: id, status: v }))) { toast("Status: " + (v || "not tracking")); again(); } });
  const appNotes = h("textarea", { placeholder: "Application notes (saved in the application desk)", onblur: async (e) => {
    if (e.target.value !== ((d.track && d.track.notes) || "") && await attempt(() => api("/api/app", { src, job_id: id, notes: e.target.value }))) { toast("Application notes saved"); d.track = Object.assign(d.track || {}, { notes: e.target.value }); }
  } }, (d.track && d.track.notes) || "");
  const appCard = h("div", { class: "card" }, h("h2", {}, "My application"), statusSel,
    d.track && d.track.applied_at ? h("p", { class: "muted" }, "Applied " + d.track.applied_at.replace("T", " ").slice(0, 16)) : null, appNotes,
    d.events.length ? h("details", {}, h("summary", { class: "muted" }, "History (" + d.events.length + ")"), h("ul", { class: "reasons" }, d.events.map((e) => h("li", {}, h("span", { class: "muted" }, e.at.replace("T", " ").slice(0, 16)), e.what)))) : null);

  const noteBox = h("textarea", { placeholder: "My note about this job (saves it to your shortlist)", onblur: async (e) => {
    const old = (d.saved && d.saved.note) || "";
    if (e.target.value !== old && await attempt(() => api("/api/note", { src, job_id: id, note: e.target.value }))) { toast("Note saved"); d.saved = Object.assign(d.saved || {}, { note: e.target.value }); }
  } }, (d.saved && d.saved.note) || "");
  const noteCard = h("div", { class: "card" }, h("h2", {}, "My note"), noteBox, d.saved ? h("p", { class: "muted" }, "Saved " + d.saved.saved_at) : null);

  const facts = h("div", { class: "card" }, h("h2", {}, "Details"),
    h("dl", { class: "facts" }, h("dt", {}, "Source"), h("dd", {}, d.source), h("dt", {}, "Job id"), h("dd", {}, d.job_id), h("dt", {}, "Posted"), h("dd", {}, d.posted || "not stated"),
      h("dt", {}, "First seen"), h("dd", {}, d.first_seen || "stored before tracking"), h("dt", {}, "Last seen"), h("dd", {}, d.last_seen || "–"),
      h("dt", {}, "My rating"), h("dd", {}, d.rating ? d.rating.label + " (" + d.rating.at.slice(0, 10) + ")" : "none"),
      h("dt", {}, "Advert"), h("dd", {}, d.job_url || d.job_url_text || "–"), d.apply_url || d.apply_url_text ? [h("dt", {}, "Apply"), h("dd", {}, d.apply_url || d.apply_url_text)] : null));

  const why = h("div", { class: "card" }, h("h2", {}, "Why am I (not) seeing this?"), h("ul", { class: "checks" }, d.why.map((w) => h("li", { class: w.ok ? "" : "bad" }, w.text))));

  root.append(head, actions, warnings, h("div", { class: "job-grid" }, h("div", {}, descCard), h("div", {}, sideScore, status, appCard, noteCard, why, facts)));
};
