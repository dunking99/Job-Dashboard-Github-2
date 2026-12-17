"use strict";
// Employer Dossiers front end. All text from adverts goes on the page through h() (text nodes),
// never as HTML. Only http/https links are made clickable.
const app = document.getElementById("app");
let HOME = null, pollTimer = null;

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const safeHref = u => (/^https?:\/\/\S+$/i.test(u || "") ? u : null);
const link = (u, text) => safeHref(u) ? h("a", {href: u, target: "_blank", rel: "noopener noreferrer"}, text) : h("span", {class: "muted"}, text);
const num = n => (n == null ? "" : Number(n).toLocaleString("en-GB"));
const money = n => "\u00a3" + num(Math.round(n));
const qstr = o => Object.entries(o).filter(([, v]) => v !== "" && v != null).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(v)).join("&");
function toast(msg) { const t = document.getElementById("toast"); t.textContent = msg; t.classList.remove("hide"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add("hide"), 3500); }
async function api(path, body) {
  const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  let data = {};
  try { data = await r.json(); } catch (e) { /* ignore */ }
  if (!r.ok) throw new Error(data.error || ("Request failed (" + r.status + ")"));
  return data;
}
function go(url) { history.pushState({}, "", url); render(); window.scrollTo(0, 0); }
document.addEventListener("click", e => { const a = e.target.closest("a[data-nav]"); if (a && !e.metaKey && !e.ctrlKey) { e.preventDefault(); go(a.getAttribute("href")); } });
window.addEventListener("popstate", render);
window.addEventListener("beforeprint", () => document.querySelectorAll("details").forEach(d => d.open = true));
const empLink = (name, text) => h("a", {href: "/company?" + qstr({name}), "data-nav": ""}, text || name);

async function render() {
  clearInterval(pollTimer);
  const p = new URLSearchParams(location.search);
  app.textContent = "";
  try {
    HOME = await api("/api/home");
    const a = HOME.ai, pill = document.getElementById("aipill");
    pill.className = "pill " + (a.ready ? "ok" : "off");
    pill.textContent = a.ready ? `AI ready \u00b7 ${a.used_today}/${a.daily_limit} today` : "AI off: " + a.reason;
    if (location.pathname === "/company") return await viewCompany((p.get("name") || "").trim());
    if (location.pathname === "/compare") return await viewCompare(p.get("a") || "", p.get("b") || "");
    return await viewHome();
  } catch (e) { app.append(h("div", {class: "note bad"}, "Something went wrong: " + e.message)); }
}

// ------------------------------------------------------------------- home
async function viewHome() {
  const box = h("input", {placeholder: "Type an employer name, e.g. Barclays", autofocus: true, onkeydown: e => { if (e.key === "Enter") doSearch(); }});
  const out = h("div", {});
  async function doSearch() {
    const q = box.value.trim(); if (!q) return;
    out.textContent = "Searching\u2026";
    const r = await api("/api/search?" + qstr({q}));
    out.textContent = "";
    if (r.mode === "quick") out.append(h("div", {class: "note warn"}, "Quick mode: searching only adverts your scoring tool has seen. Build the search index (below) to search everything."));
    if (!r.results.length) { out.append(h("p", {class: "muted"}, "No employer found. "), h("a", {href: "/company?" + qstr({name: q}), "data-nav": ""}, "Open a dossier for \u201c" + q + "\u201d anyway")); return; }
    r.results.forEach(x => out.append(h("a", {class: "item", href: "/company?" + qstr({name: x.name}), "data-nav": ""}, h("div", {class: "t1"}, x.name), h("div", {class: "small muted"}, x.n + " advert" + (x.n === 1 ? "" : "s")))));
  }
  app.append(h("h1", {}, "Employer dossiers"), h("p", {class: "lead"}, "Everything we know about an employer before you apply or interview: every advert across all sources, your history with them, the Companies House record (only when we are sure), and what the AI Job Reader found."),
    h("div", {class: "search"}, box, h("button", {class: "btn primary", onclick: doSearch}, "Search")), h("div", {style: "margin-top:14px"}, out));
  const cols = h("div", {class: "grid2", style: "margin-top:22px"});
  cols.append(h("div", {class: "card"}, h("h2", {}, "Pinned employers"), HOME.pinned.length ? HOME.pinned.map(p => h("div", {}, empLink(p.name))) : h("p", {class: "muted small"}, "Pin an employer from its dossier to keep it here.")),
    h("div", {class: "card"}, h("h2", {}, "Recent notes"), HOME.recent.length ? HOME.recent.map(p => h("div", {}, empLink(p.name))) : h("p", {class: "muted small"}, "Notes you write in dossiers show up here.")));
  app.append(cols, indexCard(), h("div", {class: "card small muted"}, h("b", {}, "Data found: "), HOME.sources.map(s => h("span", {class: "chip " + (s.found ? "" : "dim")}, (s.found ? "\u2713 " : "\u2717 ") + s.label)),
    h("div", {}, "Companies House file: " + (HOME.ch_found ? "found" : "not found (company records are switched off)") + ". Company choices you have made: " + HOME.choices + ".")));
}
function indexCard() {
  const i = HOME.index, b = i.building, card = h("div", {class: "card"});
  const need = !i.built || i.stale.length || i.missing.length;
  card.append(h("h2", {}, "Search index"), h("p", {class: "small muted"}, "A small list (about " + (i.size_mb || "tens of") + " MB) of which employer each advert belongs to, so employers can be found without reading 2.7 GB. It is the only file this app builds from your databases, and it never changes them."));
  if (i.built) card.append(h("div", {}, h("span", {class: "chip good"}, num(i.total) + " adverts indexed"), h("span", {class: "chip"}, "built " + (i.built_at || "").replace("T", " ")), i.stale.length ? h("span", {class: "chip warn"}, i.stale.length + " source(s) changed since") : null, i.missing.length ? h("span", {class: "chip warn"}, i.missing.length + " source(s) not yet indexed") : null));
  else card.append(h("div", {class: "note warn"}, "Not built yet. Until it is, searches only cover adverts your scoring tool has seen (quick mode)."));
  const btn = h("button", {class: "btn " + (need ? "primary" : ""), disabled: b.running, onclick: async () => { try { await api("/api/index/build", {all: !i.built}); toast("Building\u2026"); poll(); } catch (e) { toast(e.message); } }}, i.built ? "Update index" : "Build index (a few minutes)");
  const prog = h("div", {class: "small"});
  async function poll() {
    clearInterval(pollTimer);
    const s = await api("/api/index/status"), bb = s.building;
    prog.textContent = bb.running ? `Reading ${bb.current} (${bb.done} of ${bb.total} sources done)\u2026` : (bb.error ? "Problem: " + bb.error : "");
    btn.disabled = bb.running;
    if (bb.running) pollTimer = setInterval(poll, 1500); else if (bb.done || bb.error) { HOME = await api("/api/home"); if (location.pathname === "/") render(); }
  }
  card.append(h("div", {class: "row", style: "margin-top:10px"}, btn, prog));
  if (b.running) poll();
  return card;
}

// ---------------------------------------------------------------- company
const DECISION = {matched: "Matched", possible: "No confident match", none: "No record found", user_none: "You said: no record", chosen: "Chosen by you", unavailable: "Not available"};
async function viewCompany(name) {
  if (!name) { app.append(h("div", {class: "note"}, "Search for an employer first.")); return; }
  const d = await api("/api/dossier?" + qstr({name}));
  const e = d.employer, s = d.stats, c = d.company, nm = e.asked;
  const reload = () => render();
  const act = (path, body, msg) => async () => { try { await api(path, Object.assign({name: nm}, body)); if (msg) toast(msg); reload(); } catch (err) { toast(err.message); } };
  const anchors = [["overview", "Overview"], ["company", "Company record"], ["mine", "My history"], ["adverts", "Adverts"], ["roles", "Roles & places"], ["activity", "Activity"], ["reader", "Job Reader"], ["ask", "Questions to ask"], ["ai", "AI briefing"], ["notes", "My notes"]];
  const sec = (id, ...kids) => h("section", {id, class: "card"}, kids);
  app.append(h("div", {class: "card"}, h("div", {class: "row"}, h("div", {class: "grow"}, h("h1", {}, e.name),
      h("div", {}, h("span", {class: "chip good"}, s.open + " open"), h("span", {class: "chip"}, s.closed + " closed"), h("span", {class: "chip"}, s.by_source.length + " source" + (s.by_source.length === 1 ? "" : "s")),
        h("span", {class: "chip " + (c.decision === "matched" || c.decision === "chosen" ? "good" : "dim")}, "Company record: " + DECISION[c.decision]),
        d.reader.n ? h("span", {class: "chip"}, d.reader.n + " read by AI") : null, h("span", {class: "chip " + (d.index.mode === "full" ? "" : "warn")}, d.index.mode === "full" ? "full index" : "quick mode"))),
      h("div", {class: "row noprint"}, h("button", {class: "btn", onclick: act("/api/pin", {pinned: !d.mine.pinned}, d.mine.pinned ? "Unpinned" : "Pinned")}, d.mine.pinned ? "\u2605 Pinned" : "\u2606 Pin"),
        h("button", {class: "btn", onclick: () => window.print()}, "Print one page"), h("a", {class: "btn", href: "/compare?" + qstr({a: e.name}), "data-nav": ""}, "Compare\u2026"))),
    d.index.note ? h("div", {class: "note warn"}, d.index.note) : null, !s.total ? h("div", {class: "note warn"}, "No adverts found for this name. Try another spelling, or search from the home page.") : null),
    h("div", {class: "sections"}, anchors.map(([id, t]) => h("a", {class: "chip", href: "#" + id, onclick: ev => { ev.preventDefault(); const t = document.getElementById(id); if (t) t.scrollIntoView({behavior: "smooth"}); }}, t))));

  // overview + name variants
  app.append(sec("overview", h("h2", {}, "Overview"),
    h("div", {class: "grid4"}, [[s.total, "adverts found"], [s.open, "look open"], [s.unique, "distinct roles (copies ignored)"], [s.salary_range ? money(s.salary_range[0]) + "\u2013" + money(s.salary_range[1]) : "\u2014", s.with_figures + " with a salary figure"]].map(([v, t]) => h("div", {}, h("div", {class: "stat"}, String(v), h("small", {}, t))))),
    h("h3", {}, "Names treated as this employer"), h("div", {}, e.names.map(n => h("span", {class: "chip"}, n.name + " (" + n.n + ")")), e.included.map(k => h("span", {class: "chip good"}, k + " (added by you) "), ), e.included.map(k => h("button", {class: "btn sm noprint", onclick: act("/api/alias", {akey: k, mode: "reset"}, "Removed")}, "remove " + k))),
    e.related.length ? h("div", {class: "noprint"}, h("h3", {}, "Possibly the same employer? (not included)"), h("p", {class: "small muted"}, "Longer names that start with this one. Only add them if they really are the same employer."),
      e.related.map(r => h("div", {class: "row"}, h("span", {}, r.name, " ", h("span", {class: "muted small"}, "(" + r.n + " adverts)")), h("button", {class: "btn sm", onclick: act("/api/alias", {akey: r.ekey, mode: "include"}, "Included")}, "Include")))) : null,
    h("h3", {}, "Sector"), h("div", {}, s.levels.map(x => h("span", {class: "chip"}, x.name + " " + x.n))), h("div", {}, d.sector.labels.length ? d.sector.labels.map(x => h("span", {class: "chip"}, "your label: " + x.name + " (" + x.n + ")")) : h("span", {class: "muted small"}, "No sector labels (not scored).")),
    d.sector.note ? h("div", {class: "note " + (d.sector.note.includes("does not fit") || d.sector.note.includes("disagree") ? "warn" : "good")}, d.sector.note) : null,
    h("p", {class: "small muted"}, "Your sector labels are sometimes wrong; the company's industry code (when a record is confirmed) is shown above as a cross-check.")));

  sec2(companyCard(d, nm, act));

  function sec2(card) { app.append(card); }
  // my history
  const mineAds = (d.ads || []).filter(a => a.saved || a.status);
  app.append(sec("mine", h("h2", {}, "My history with them"), mineAds.length ? h("table", {class: "t"}, h("tr", {}, ["Job", "Saved", "Status", "Notes"].map(x => h("th", {}, x))),
    mineAds.map(a => h("tr", {}, h("td", {}, a.title, h("div", {class: "small muted"}, a.source)), h("td", {}, a.saved ? "\u2713 " + (a.saved_note || "") : ""), h("td", {}, a.status ? h("span", {class: "chip " + (a.status === "interview" || a.status === "offer" ? "good" : a.status === "rejected" ? "bad" : "")}, a.status) : ""), h("td", {}, a.track_notes || ""))))
    : h("p", {class: "muted"}, "You have not saved or tracked any of their jobs."), h("p", {class: "small muted"}, "Read from your shortlist and application tracker (read-only). Your own notes are at the bottom of this page.")));

  // adverts
  const f = {state: "all", source: "", copies: true};
  const tbl = h("div", {});
  const drawAds = () => {
    tbl.textContent = "";
    const rows = (d.ads || []).filter(a => (f.state === "all" || (f.state === "open") === a.open) && (!f.source || a.site === f.source) && (!f.copies || !(a.dup)));
    tbl.append(h("p", {class: "small muted"}, rows.length + " shown" + (d.ads_truncated ? " (the first 600 of " + s.total + ")" : "")), h("div", {style: "overflow-x:auto"}, h("table", {class: "t"}, h("tr", {}, ["Role", "Source", "Place", "Salary", "Posted", "Status", "Scoring", "Notes", ""].map(x => h("th", {}, x))),
      rows.map(a => h("tr", {class: a.open ? "" : "closed"}, h("td", {}, a.url ? link(a.url, a.title) : a.title, h("div", {class: "small muted"}, a.company !== e.name ? a.company : "")), h("td", {}, a.source), h("td", {}, a.location || "\u2014"), h("td", {}, a.salary || "\u2014"), h("td", {}, a.posted || "\u2014"),
        h("td", {}, h("span", {class: "chip " + (a.open ? "good" : "bad")}, a.open ? "open" : "closed"), a.why_closed ? h("div", {class: "small muted"}, a.why_closed) : null, a.life ? h("div", {class: "small muted"}, "tracker: " + a.life) : null),
        h("td", {}, a.scored ? h("span", {class: "chip " + (a.band === "Strong" ? "good" : "")}, a.score + " " + a.band) : h("span", {class: "chip dim"}, "not scored"), a.level ? h("div", {class: "small muted"}, a.level) : null),
        h("td", {}, a.dup ? h("span", {class: "chip warn"}, "copy") : null, a.twin_n ? h("span", {class: "chip dim"}, "same title & place \u00d7" + (a.twin_n + 1)) : null, a.saved ? h("span", {class: "chip good"}, "saved") : null, a.status ? h("span", {class: "chip"}, a.status) : null, a.has_desc ? null : h("span", {class: "chip dim"}, "no description")),
        h("td", {class: "noprint"}, a.has_desc ? h("a", {href: `http://127.0.0.1:${d.reader_port}/job?` + qstr({site: a.site, job_id: a.job_id}), target: "_blank"}, "Read with AI") : null))))));
  };
  const sel = (opts, key) => h("select", {onchange: ev => { f[key] = ev.target.value; drawAds(); }}, opts.map(([v, t]) => h("option", {value: v}, t)));
  app.append(sec("adverts", h("h2", {}, "Every advert"), h("div", {class: "row noprint"}, sel([["all", "Open and closed"], ["open", "Open only"], ["closed", "Closed only"]], "state"), sel([["", "All sources"], ...s.by_source.map(x => [x.site, x.label + " (" + x.n + ")"])], "source"),
    h("label", {style: "margin:0;display:flex;gap:6px;align-items:center;color:var(--ink)"}, h("input", {type: "checkbox", checked: true, onchange: ev => { f.copies = ev.target.checked; drawAds(); }}), "Hide copies marked as duplicates (" + s.dups_marked + ")")),
    h("div", {class: "small muted"}, s.by_source.map(x => x.label + ": " + x.n + " (" + x.open + " open)").join(" \u00b7 ")), tbl,
    h("p", {class: "small muted"}, "Open or closed: closed means the closing date has passed, or the advert is missing from the site's latest full list, or your lifecycle tracker says closed. Copies are marked using your scoring tool's duplicate flag; \u201csame title & place\u201d is my own extra check across sources.")));
  drawAds();

  // roles, places, salaries
  app.append(sec("roles", h("h2", {}, "Roles, places, salaries"), h("div", {class: "grid3"},
    h("div", {}, h("h3", {}, "Roles"), s.roles.map(r => h("div", {class: "small"}, h("b", {}, r.n + "\u00d7 "), r.name, r.open ? h("span", {class: "muted"}, " (" + r.open + " open)") : null))),
    h("div", {}, h("h3", {}, "Places"), s.places.map(r => h("div", {class: "small"}, h("b", {}, r.n + "\u00d7 "), r.name))),
    h("div", {}, h("h3", {}, "Salaries seen"), s.salaries.length ? s.salaries.map(r => h("div", {class: "small"}, h("b", {}, r.n + "\u00d7 "), r.name)) : h("div", {class: "small muted"}, "None stated."), h("p", {class: "small muted"}, "Free text from adverts. \u201cCompetitive\u201d is not a figure.")))));

  // activity
  const mx = Math.max(1, ...d.activity.months.map(m => Math.max(m.posted, m.first_seen)));
  app.append(sec("activity", h("h2", {}, "Activity over time"), h("div", {class: "note warn"}, d.activity.note),
    d.activity.months.length ? h("div", {class: "bars"}, d.activity.months.map(m => h("div", {class: "b", title: `${m.month}: ${m.posted} posted, ${m.first_seen} first seen`}, h("div", {class: "pair"}, h("i", {style: "height:" + Math.round(90 * m.posted / mx) + "px"}), h("i", {class: "s", style: "height:" + Math.round(90 * m.first_seen / mx) + "px"})), m.month.slice(2)))) : h("p", {class: "muted"}, "No dates to chart."),
    h("div", {class: "small muted"}, "Purple: adverts with that posted month. Orange: adverts first seen by your scrapers that month.")));

  // job reader
  const r = d.reader;
  app.append(sec("reader", h("h2", {}, "What the AI Job Reader found"), !r.available ? h("p", {class: "muted"}, "The AI Job Reader has no results yet, or is not installed. This section fills in once adverts have been read.")
    : !r.n ? h("p", {class: "muted"}, "None of this employer's adverts have been read by the AI yet. Open an advert and press \u201cRead with AI\u201d.")
    : h("div", {}, h("p", {class: "small muted"}, r.n + " adverts read. Only facts whose quotes were confirmed are counted."),
      h("div", {class: "grid3"}, h("div", {}, h("h3", {}, "Levels"), r.levels.map(x => h("span", {class: "chip"}, x.name + " " + x.n)), h("h3", {}, "Experience asked"), h("div", {class: "small"}, r.years ? `${r.years[0]}\u2013${r.years[1]} years (stated in ${r.years[2]})` : "Not stated"), h("h3", {}, "Degree"), r.degree.map(x => h("span", {class: "chip"}, x.name + " " + x.n))),
        h("div", {}, h("h3", {}, "Visa sponsorship"), Object.entries(r.sponsorship).map(([k, v]) => h("span", {class: "chip " + (k === "offered" && v ? "good" : "")}, k + " " + v)), h("h3", {}, "Where you work"), r.modes.map(x => h("span", {class: "chip"}, x.name + " " + x.n)), h("h3", {}, "Contracts"), r.contracts.map(x => h("span", {class: "chip"}, x.name + " " + x.n))),
        h("div", {}, h("h3", {}, "Stages mentioned"), r.stages.length ? r.stages.map(x => h("span", {class: "chip"}, x.name + " " + x.n)) : h("span", {class: "small muted"}, "None confirmed"), h("h3", {}, "Salary (a year)"), h("div", {class: "small"}, r.salary ? money(r.salary[0]) + "\u2013" + money(r.salary[1]) : "Not stated"), h("h3", {}, "Rules"), r.eligibility.length ? r.eligibility.map(x => h("div", {class: "small"}, x.what + ": " + x.text)) : h("span", {class: "small muted"}, "None found"))),
      h("h3", {}, "Warning signs"), r.warnings.length ? r.warnings.map(w => h("div", {class: "note warn"}, h("b", {}, w.type.replace(/_/g, " ")), " in ", h("a", {href: `http://127.0.0.1:${d.reader_port}/job?` + qstr({site: w.site, job_id: w.job_id}), target: "_blank"}, w.title), w.quote ? h("div", {class: "quote"}, "\u201c" + w.quote + "\u201d") : null)) : h("p", {class: "small muted"}, "No warning signs found."))));

  // questions to ask
  app.append(sec("ask", h("h2", {}, "Questions to ask them"), h("p", {class: "small muted"}, "Worked out by plain rules from the facts above (no AI). Each says why it is suggested."), d.questions_to_ask.map(q => h("div", {style: "margin:8px 0"}, h("b", {}, q.q), h("div", {class: "small muted"}, q.why)))));

  app.append(aiCard(d, nm, reload));

  // similar
  if (d.similar && d.similar.length) app.append(h("section", {class: "card noprint"}, h("h2", {}, "Similar employers"), h("p", {class: "small muted"}, "Other employers with Strong or Possible adverts in the same sector label as this one. Your sector labels can be wrong, so treat this as a starting point."), d.similar.map(x => h("span", {class: "chip"}, empLink(x.name, x.name + " (" + x.n + ")")))));

  // notes
  const notes = h("textarea", {placeholder: "What you learned, who you spoke to, what to mention\u2026"}); notes.value = d.mine.notes;
  const qs = h("textarea", {placeholder: "Questions you want to ask them, one per line"}); qs.value = d.mine.questions;
  app.append(sec("notes", h("h2", {}, "My notes"), h("p", {class: "small muted"}, "Saved on this computer only. Sent to the AI only if you tick the box in the AI briefing."), notes, h("label", {}, "My questions for them"), qs,
    h("div", {class: "row noprint", style: "margin-top:10px"}, h("button", {class: "btn primary", onclick: async () => { await api("/api/notes", {name: nm, notes: notes.value, questions: qs.value}); toast("Saved"); }}, "Save notes"))));
}

function companyCard(d, nm, act) {
  const c = d.company, rec = c.record;
  const card = h("section", {id: "company", class: "card"}, h("h2", {}, "Company record (Companies House)"));
  card.append(h("div", {class: "note " + (c.decision === "matched" || c.decision === "chosen" ? "good" : "warn")}, h("b", {}, DECISION[c.decision]), c.confidence ? " \u00b7 confidence: " + c.confidence : "", c.kind ? " \u00b7 this looks like a " + c.kind : ""));
  if (rec && rec.name) card.append(h("div", {class: "kv"}, h("b", {}, "Name"), h("span", {}, rec.name), h("b", {}, "Number"), link(rec.url, rec.number + " \u2197"), h("b", {}, "Status"), h("span", {}, h("span", {class: "chip " + (rec.status === "Active" ? "good" : "bad")}, rec.status)), h("b", {}, "Type"), h("span", {}, rec.category), h("b", {}, "Industry"), h("span", {}, (rec.sic || []).join("; ") || "none supplied"), h("b", {}, "Registered town"), h("span", {}, rec.town)));
  card.append(h("h3", {}, "Why"), h("ul", {}, c.reasons.map(x => h("li", {}, x))));
  card.append(h("p", {class: "small muted"}, "Companies House data here has no incorporation date, full address, accounts or officers; follow the link for those."));
  const row = h("div", {class: "row noprint"});
  if (rec && rec.name && c.decision === "matched") row.append(h("button", {class: "btn", onclick: act("/api/company/choose", {ckey: rec.key, number: rec.number}, "Confirmed and remembered")}, "\u2713 Yes, this is right"));
  if (c.decision !== "user_none") row.append(h("button", {class: "btn danger", onclick: act("/api/company/none", {}, "Saved: no company record")}, "No company record fits"));
  if (c.decision === "chosen" || c.decision === "user_none") row.append(h("button", {class: "btn", onclick: act("/api/company/reset", {}, "Back to automatic matching")}, "Forget my choice"));
  card.append(row);
  if (c.alternatives && c.alternatives.length) card.append(h("h3", {}, "Other possible records"), c.alternatives.map(a => h("div", {style: "padding:8px 0;border-top:1px solid var(--line)"}, h("div", {class: "row"}, h("div", {class: "grow"}, h("b", {}, a.name), " ", link(a.url, a.number), h("span", {class: "chip " + (a.status === "Active" ? "good" : "bad")}, a.status), h("span", {class: "muted small"}, " " + a.town + " \u00b7 " + ((a.sic || [])[0] || "no industry code"))),
    h("button", {class: "btn sm noprint", onclick: act("/api/company/choose", {ckey: a.key, number: a.number}, "Chosen and remembered")}, "Choose this")), h("details", {}, h("summary", {class: "small"}, "Why it was suggested"), h("ul", {class: "small"}, a.why.map(x => h("li", {}, x)))))));
  if (c.available) {
    const q = h("input", {placeholder: "Search Companies House by exact name"}), res = h("div", {});
    card.append(h("div", {class: "noprint"}, h("h3", {}, "Look for a different company"), h("div", {class: "row"}, q, h("button", {class: "btn", onclick: async () => {
      res.textContent = "Searching\u2026";
      try { const r = await api("/api/ch/search?" + qstr({q: q.value})); res.textContent = ""; if (!r.results.length) res.append(h("p", {class: "muted small"}, "Nothing with that exact name. Names are matched ignoring Ltd/PLC and punctuation.")); r.results.forEach(a => res.append(h("div", {class: "row"}, h("span", {class: "grow"}, a.name + " \u00b7 " + a.number + " \u00b7 " + a.status + " \u00b7 " + a.town), h("button", {class: "btn sm", onclick: act("/api/company/choose", {ckey: a.key, number: a.number}, "Chosen and remembered")}, "Choose")))); } catch (e) { res.textContent = e.message; }
    }}, "Search")), res));
  }
  return card;
}

function aiCard(d, nm, reload) {
  const card = h("section", {id: "ai", class: "card"}, h("h2", {}, h("span", {class: "ai-tag"}, "AI"), "Briefing"));
  const a = d.ai, cached = d.ai_cached;
  const nb = h("input", {type: "checkbox", checked: cached ? cached.flags.notes : false}), pb = h("input", {type: "checkbox", checked: cached ? cached.flags.profile : false});
  const preview = h("div", {});
  const btn = h("button", {class: "btn primary", disabled: !a.ready, onclick: async e => {
    e.target.disabled = true; e.target.textContent = "Writing\u2026 (about 10 seconds)";
    try { await api("/api/ai/summary", {name: nm, notes: nb.checked, profile: pb.checked}); toast("Briefing written"); reload(); } catch (err) { toast(err.message); e.target.disabled = false; e.target.textContent = "Try again"; }
  }}, cached ? "Write it again (2 AI requests)" : "Write briefing (2 AI requests)");
  card.append(h("p", {class: "small muted"}, "Built only from the numbered facts below, each marked with where it came from. The AI cannot search the web and is told not to use anything it remembers about this employer. Nothing runs until you press the button."),
    !a.ready ? h("div", {class: "note warn"}, "AI is off: " + a.reason + ". Everything else on this page still works.") : null,
    h("label", {style: "display:flex;gap:8px;align-items:center;color:var(--ink)"}, nb, "Also send my application history and my notes about this employer (my own writing)"),
    h("label", {style: "display:flex;gap:8px;align-items:center;color:var(--ink)"}, pb, "Also send my \u201cwhat I want\u201d text from the AI Job Reader (needed for \u201cwhy you might fit\u201d)"),
    h("div", {class: "row noprint", style: "margin-top:10px"}, btn, h("button", {class: "btn", onclick: async () => {
      preview.textContent = "Loading\u2026"; const r = await api("/api/ai/facts?" + qstr({name: nm, notes: nb.checked ? 1 : "", profile: pb.checked ? 1 : ""}));
      preview.textContent = ""; preview.append(h("div", {class: "note"}, "This is exactly what the AI will be given (nothing else):"), r.facts.map(f => h("div", {class: "small"}, h("b", {}, f.id + " "), f.text, h("span", {class: "chip dim"}, f.source))));
    }}, "Show exactly what will be sent")), preview);
  if (cached) {
    card.append(h("h3", {}, "Summary ", h("span", {class: "ai-tag"}, "AI-written")), cached.stale ? h("div", {class: "note warn"}, "The facts have changed since this was written. Write it again to update.") : null,
      cached.points.map(p => h("div", {style: "margin:8px 0"}, p.text, h("div", {class: "small muted"}, "from: " + p.sources.join(", ") + " (" + p.facts.join(", ") + ")"))),
      cached.dropped.points ? h("p", {class: "small muted"}, cached.dropped.points + " point(s) were dropped because they did not cite the facts correctly or contained numbers not in the facts.") : null,
      h("h3", {}, "Likely interview questions"), h("div", {class: "note warn"}, "Guesses by the AI of what an interviewer might ask for this kind of role. They are NOT known questions from this employer."),
      cached.questions.length ? cached.questions.map(q => h("div", {style: "margin:8px 0"}, h("b", {}, q.text), h("div", {class: "small muted"}, q.why + (q.sources ? " \u00b7 based on: " + q.sources.join(", ") : "")))) : h("p", {class: "small muted"}, cached.question_error ? "The questions step failed: " + cached.question_error : "No usable questions came back."),
      h("h3", {}, "Why you might fit"), cached.fit.length ? [h("div", {class: "note"}, "The AI's opinion, based on the text you wrote and the facts above."), cached.fit.map(p => h("div", {style: "margin:8px 0"}, p.text, h("div", {class: "small muted"}, "from: " + p.sources.join(", "))))] : h("p", {class: "small muted"}, "Not produced. Tick \u201cwhat I want\u201d above and write the briefing again."),
      h("details", {}, h("summary", {}, "Facts the AI was given (" + cached.facts.length + ")"), cached.facts.map(f => h("div", {class: "small"}, h("b", {}, f.id + " "), f.text, h("span", {class: "chip dim"}, f.source)))),
      h("p", {class: "small muted"}, "Written " + cached.made_at.replace("T", " ") + " by " + (cached.model || "the AI") + "."));
  }
  return card;
}

// ---------------------------------------------------------------- compare
async function viewCompare(a, b) {
  const ia = h("input", {value: a, placeholder: "First employer"}), ib = h("input", {value: b, placeholder: "Second employer"});
  app.append(h("h1", {}, "Compare employers"), h("p", {class: "lead"}, "Two employers side by side."), h("div", {class: "row"}, ia, ib, h("button", {class: "btn primary", onclick: () => go("/compare?" + qstr({a: ia.value.trim(), b: ib.value.trim()}))}, "Compare")));
  if (!a || !b) return;
  const ds = await Promise.all([a, b].map(n => api("/api/dossier?" + qstr({name: n, light: 1}))));
  const cell = fn => ds.map(d => h("td", {}, fn(d)));
  const rows = [["Adverts found", d => d.stats.total], ["Open now", d => d.stats.open], ["Distinct roles", d => d.stats.unique], ["Sources", d => d.stats.by_source.map(x => x.label).join(", ") || "\u2014"],
    ["Top roles", d => d.stats.roles.slice(0, 3).map(x => x.name + " (" + x.n + ")").join("; ") || "\u2014"], ["Places", d => d.stats.places.slice(0, 3).map(x => x.name).join(", ") || "\u2014"],
    ["Salary seen", d => d.stats.salary_range ? money(d.stats.salary_range[0]) + "\u2013" + money(d.stats.salary_range[1]) : "no figures"], ["Levels (your scoring)", d => d.stats.levels.map(x => x.name + " " + x.n).join(", ") || "\u2014"],
    ["Company record", d => d.company.record && d.company.record.name ? d.company.record.name + " (" + d.company.record.status + ")" : DECISION[d.company.decision]],
    ["Read by AI", d => d.reader.n || 0], ["Visa sponsorship", d => d.reader.n ? Object.entries(d.reader.sponsorship).map(([k, v]) => k + " " + v).join(", ") : "not read"],
    ["Experience asked", d => d.reader.years ? d.reader.years[0] + "\u2013" + d.reader.years[1] + " years" : "not stated"], ["Warning signs", d => d.reader.n ? (d.reader.warnings.length ? d.reader.warnings.map(w => w.type.replace(/_/g, " ")).join(", ") : "none found") : "not read"],
    ["My jobs", d => d.mine.saved + " saved; " + (Object.entries(d.mine.tracked).map(([k, v]) => k + " " + v).join(", ") || "none tracked")]];
  app.append(h("div", {class: "card"}, h("table", {class: "t"}, h("tr", {}, h("th", {}), ds.map(d => h("th", {}, empLink(d.employer.asked, d.employer.name)))), rows.map(([k, fn]) => h("tr", {}, h("th", {}, k), cell(fn))))));
}
render();
