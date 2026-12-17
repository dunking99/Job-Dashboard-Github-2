"use strict";
// AI Job Reader front end. Every piece of text from adverts is put on the page with textContent
// (through h()), never as HTML, and only http/https links are made clickable.
const app = document.getElementById("app");
const FACT_LABELS = {level:"Real level",years:"Years of experience",degree:"Degree",subject:"Degree subject",grade:"Degree grade",salary:"Salary",work_mode:"Where you work",contract_type:"Contract type",contract_length:"Contract length",closing_date:"Closing date",sponsorship:"Visa sponsorship",eligibility:"Nationality / residency rules",clearance:"Security clearance",stages:"Application stages"};
const WARN_LABELS = {unpaid:"Unpaid",commission_only:"Commission only",paid_training:"Paid training dressed as a job",agency_hidden_employer:"Agency hiding the employer",other:"Other warning"};
let STATUS = null, pollTimer = null;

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
const link = (u, text) => safeHref(u) ? h("a", {href: u, target: "_blank", rel: "noopener noreferrer"}, text) : h("span", {class: "muted"}, text + " (no safe link)");
function toast(msg) { const t = document.getElementById("toast"); t.textContent = msg; t.classList.remove("hide"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add("hide"), 3500); }
async function api(path, body) {
  const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  let data = {};
  try { data = await r.json(); } catch (e) { /* ignore */ }
  if (!r.ok) throw new Error(data.error || ("Request failed (" + r.status + ")"));
  return data;
}
const qstr = o => Object.entries(o).filter(([, v]) => v !== "" && v != null).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(v)).join("&");
const num = n => (n == null ? "" : Number(n).toLocaleString("en-GB"));
function go(url) { history.pushState({}, "", url); render(); window.scrollTo(0, 0); }
document.addEventListener("click", e => { const a = e.target.closest("a[data-nav]"); if (a && !e.metaKey && !e.ctrlKey) { e.preventDefault(); go(a.getAttribute("href")); } });
window.addEventListener("popstate", render);

function statusBadge(s) {
  return {confirmed: h("span", {class: "chip good"}, "\u2713 quote found in advert"), unconfirmed: h("span", {class: "chip warn"}, "? unconfirmed \u2013 quote not found"),
    not_stated: h("span", {class: "chip dim"}, "Not stated"), invalid: h("span", {class: "chip bad"}, "AI answer unusable")}[s] || null;
}
function factText(name, f) {
  if (!f || f.value == null) return f && f.status === "invalid" ? "\u2014" : "Not stated";
  if (name === "salary") { const v = f.value, m = x => x == null ? "" : "\u00a3" + num(x); return (m(v.min) === m(v.max) || !v.max ? m(v.min) : m(v.min) + "\u2013" + m(v.max)) + (v.period ? " per " + v.period : ""); }
  if (name === "years") return f.value + (f.value === 1 ? " year" : " years");
  if (name === "stages") return f.value.join(" \u2192 ") || "(none confirmed)";
  return String(f.value);
}
function factRow(name, f, onMark) {
  const quotes = name === "stages" ? (f.items || []).map(i => h("div", {class: "quote"}, i.value + ": \u201c" + i.quote + "\u201d ", statusBadge(i.status))) : (f.quote ? [h("div", {class: "quote"}, "\u201c" + f.quote + "\u201d")] : []);
  return h("div", {class: "fact"}, h("div", {class: "k"}, FACT_LABELS[name] || name),
    h("div", {}, h("div", {class: f.status === "unconfirmed" ? "v muted" : "v"}, factText(name, f)), statusBadge(f.status), quotes, onMark ? onMark(name) : null));
}
function warnRow(w) {
  return h("div", {class: "note " + (w.status === "confirmed" ? "warn" : "")}, h("b", {}, WARN_LABELS[w.type] || w.type), " ",
    h("span", {class: "chip " + (w.source === "rules" ? "" : "dim")}, w.source === "rules" ? "found by text rules" : "AI"),
    w.status !== "confirmed" ? h("span", {class: "chip warn"}, "unconfirmed \u2013 quote not found") : null,
    w.why ? h("div", {}, w.why) : null, w.quote ? h("div", {class: "quote"}, "\u201c" + w.quote + "\u201d") : null);
}

// ---------------------------------------------------------------- shell
const TABS = [["read", "Read adverts"], ["browse", "Browse results"], ["check", "Accuracy check"], ["settings", "What I want"]];
async function refreshStatus() {
  try { STATUS = await api("/api/status"); } catch (e) { return; }
  const a = STATUS.ai, pill = document.getElementById("aipill");
  pill.className = "pill " + (a.ready ? "ok" : "off");
  pill.textContent = a.ready ? `AI ready \u00b7 ${a.used_today}/${a.daily_limit} requests today` : "AI off: " + a.reason;
  pill.title = a.model ? "Model: " + a.model : "";
}
function drawNav(active) {
  const nav = document.getElementById("nav"); nav.textContent = "";
  for (const [k, label] of TABS) nav.append(h("a", {href: k === "read" ? "/" : "/?tab=" + k, "data-nav": "", class: k === active ? "active" : ""}, label));
}
async function render() {
  clearInterval(pollTimer);
  const p = new URLSearchParams(location.search);
  await refreshStatus();
  app.textContent = "";
  try {
    if (location.pathname === "/job") { drawNav(""); return await viewJob(p.get("site"), p.get("job_id")); }
    const tab = p.get("tab") || "read"; drawNav(tab);
    await ({read: viewRead, browse: viewBrowse, check: viewCheck, settings: viewSettings}[tab] || viewRead)(p);
  } catch (e) { app.append(h("div", {class: "note bad"}, "Something went wrong: " + e.message)); }
}

// ------------------------------------------------------------ read view
async function viewRead() {
  const s = STATUS, a = s.ai;
  app.append(h("h1", {}, "Read adverts with AI"), h("p", {class: "lead"}, "The AI reads adverts so you do not have to. It only extracts what an advert actually says, with a quote for each fact that code then checks. Nothing is read until you press Start."));
  const stats = h("div", {class: "grid3"},
    h("div", {class: "card"}, h("div", {class: "stat"}, num(s.read), h("small", {}, "adverts read so far"))),
    h("div", {class: "card"}, h("div", {class: "stat"}, a.ready ? String(Math.max(0, a.daily_limit - a.used_today)) : "\u2014", h("small", {}, "AI requests left today (shared with other tools)"))),
    h("div", {class: "card"}, h("div", {class: "stat"}, String(s.sources.filter(x => x.found).length) + " / " + s.sources.length, h("small", {}, "job databases found")),
      h("details", {}, h("summary", {class: "small"}, "Show databases"), s.sources.map(x => h("div", {class: "small"}, x.found ? "\u2713 " : "\u2717 ", x.label, x.found ? "" : " \u2013 not found")))));
  app.append(stats);
  if (!a.ready) app.append(h("div", {class: "note warn"}, "AI is switched off (" + a.reason + "). You can still browse and open adverts; the text rules for warning signs still work. Reading needs the AI."));

  const size = h("input", {type: "number", min: 1, max: 500, value: 10, style: "width:90px"});
  const fit = h("input", {type: "checkbox", disabled: !s.profile_set});
  const planBox = h("div", {}, h("p", {class: "muted"}, "Working out the plan\u2026"));
  const start = h("button", {class: "btn primary", disabled: true}, "Start reading");
  const stop = h("button", {class: "btn danger hide", onclick: async () => { await api("/api/batch/stop", {}); toast("Stopping after the current advert\u2026"); }}, "Stop");
  const prog = h("div", {});
  let timer = null, last = null;
  async function loadPlan() {
    const n = Math.max(1, Math.min(500, parseInt(size.value || "10", 10)));
    try {
      const pl = last = await api("/api/plan?" + qstr({size: n, fit: fit.checked ? 1 : ""}));
      const st = pl.stats, notes = [];
      if (st.already_read) notes.push(st.already_read + " already read and unchanged");
      if (st.no_description) notes.push(st.no_description + " have no description (skipped)");
      if (st.closed) notes.push(st.closed + " look closed (skipped)");
      if (st.database_missing) notes.push(st.database_missing + " are in a database that was not found");
      if (st.not_found) notes.push(st.not_found + " could not be found any more");
      planBox.textContent = "";
      planBox.append(h("div", {class: "row"}, h("div", {class: "stat"}, String(pl.adverts), h("small", {}, "adverts to read")), h("div", {class: "stat"}, String(pl.requests), h("small", {}, "AI requests")),
        h("div", {class: "stat"}, a.ready ? String(pl.left_today) : "\u2014", h("small", {}, "left today"))),
        pl.requests > pl.left_today && a.ready ? h("div", {class: "note warn"}, "This needs more requests than you have left today. It will stop when the limit is reached and you can resume tomorrow.") : null,
        h("p", {class: "small muted"}, "Order: your saved jobs, then tracked jobs, then open, non-duplicate Strong jobs. Looked at " + pl.scanned + " of " + pl.candidates + " candidates. " + notes.join("; ")),
        pl.items.length ? h("details", {}, h("summary", {}, "Show the " + pl.items.length + " adverts"), pl.items.map(i => h("div", {class: "small"}, h("span", {class: "chip"}, i.group), i.title + " \u2013 " + i.company + " (" + i.site_label + ", " + i.requests + " req)" + (i.cut ? " \u2013 long advert, middle cut" : "")))) : h("p", {}, "Nothing left to read in this selection."));
      start.disabled = !a.ready || !pl.items.length || (STATUS.batch && STATUS.batch.running);
      start.textContent = pl.items.length ? `Start: read ${pl.adverts} adverts (${pl.requests} AI requests)` + (fit.checked ? ", sending my \u201cwhat I want\u201d text" : "") : "Start reading";
    } catch (e) { planBox.textContent = "Could not make a plan: " + e.message; }
  }
  size.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(loadPlan, 400); });
  fit.addEventListener("change", loadPlan);
  start.addEventListener("click", async () => {
    try { await api("/api/batch/start", {size: parseInt(size.value || "10", 10), fit: fit.checked}); poll(); } catch (e) { toast(e.message); }
  });
  async function poll() {
    clearInterval(pollTimer);
    const b = await api("/api/batch/status");
    prog.textContent = "";
    if (b.total) {
      prog.append(h("div", {class: "bar"}, h("i", {style: "width:" + Math.round(100 * (b.done + b.failed) / b.total) + "%"})),
        h("p", {class: "small"}, `${b.done} read, ${b.failed} failed, of ${b.total}. AI requests used in this batch: ${b.requests}. `, b.running ? ("Now: " + b.current) : b.message),
        b.log.length ? h("details", {}, h("summary", {}, "Problems"), b.log.map(l => h("div", {class: "small"}, l))) : null);
    }
    start.classList.toggle("hide", b.running); stop.classList.toggle("hide", !b.running);
    if (b.running) pollTimer = setInterval(poll, 1500); else if (b.total) { await refreshStatus(); }
  }
  app.append(h("div", {class: "card"}, h("h2", {}, "Read a batch"),
    h("div", {class: "row"}, h("label", {style: "margin:0"}, "How many adverts? "), size),
    h("label", {style: "display:flex;gap:8px;align-items:center;color:var(--ink)"}, fit, "Also judge how each advert fits what I want. This sends my \u201cWhat I want\u201d text to the AI (one extra request per advert)." + (s.profile_set ? "" : " (Write it first under \u201cWhat I want\u201d.)")),
    planBox, h("div", {class: "row"}, start, stop), prog,
    h("p", {class: "small muted"}, "You can stop at any time. Every advert is saved as soon as it is read, so pressing Start again carries on where you left off. Adverts that have not changed are never read twice.")));
  await loadPlan(); await poll();
}

// ---------------------------------------------------------- browse view
async function viewBrowse(p) {
  const f = {q: p.get("q") || "", level: p.get("level") || "", mode: p.get("mode") || "", sponsor: p.get("sponsor") || "", contract: p.get("contract") || "", fit: p.get("fit") || "", warn: p.get("warn") || "", years_max: p.get("years_max") || "", sal_min: p.get("sal_min") || "", sort: p.get("sort") || "recent", offset: p.get("offset") || "0"};
  const sel = (key, label, opts) => h("div", {}, h("label", {}, label), h("select", {onchange: e => { f[key] = e.target.value; f.offset = "0"; apply(); }}, opts.map(([v, t]) => h("option", {value: v, selected: f[key] === v}, t))));
  const apply = () => go("/?" + qstr({tab: "browse", ...f}));
  const qi = h("input", {value: f.q, placeholder: "Title or employer", onkeydown: e => { if (e.key === "Enter") { f.q = e.target.value; f.offset = "0"; apply(); } }});
  const yi = h("input", {type: "number", value: f.years_max, min: 0, style: "width:100%", onchange: e => { f.years_max = e.target.value; f.offset = "0"; apply(); }});
  const si = h("input", {type: "number", value: f.sal_min, step: 1000, style: "width:100%", onchange: e => { f.sal_min = e.target.value; f.offset = "0"; apply(); }});
  const side = h("div", {class: "card"}, h("h2", {}, "Filter"), h("label", {}, "Search"), qi,
    sel("level", "Real level", [["", "Any"], ["internship", "Internship"], ["graduate", "Graduate"], ["entry", "Entry"], ["mid", "Mid"], ["senior", "Senior"], ["unclear", "Unclear"]]),
    sel("mode", "Where you work", [["", "Any"], ["office", "Office"], ["hybrid", "Hybrid"], ["remote", "Remote"]]),
    sel("sponsor", "Visa sponsorship", [["", "Any"], ["offered", "Offered"], ["not offered", "Not offered"], ["_none", "Not stated"]]),
    sel("contract", "Contract", [["", "Any"], ["permanent", "Permanent"], ["fixed-term", "Fixed-term"], ["temporary", "Temporary"], ["contract", "Contract"], ["apprenticeship", "Apprenticeship"], ["internship", "Internship"]]),
    sel("fit", "Fit with what I want", [["", "Any"], ["strong,good", "Strong or good"], ["strong", "Strong"], ["good", "Good"], ["partial", "Partial"], ["poor", "Poor"]]),
    sel("warn", "Warning signs", [["", "Any"], ["any", "Has a warning sign"], ["none", "None found"]]),
    h("label", {}, "Experience asked: at most (years)"), yi, h("label", {}, "Salary at least (\u00a3 a year)"), si,
    sel("sort", "Sort by", [["recent", "Most recently read"], ["fit", "Best fit"], ["salary", "Highest salary"], ["closing", "Closing soonest"], ["years", "Least experience asked"], ["warnings", "Most warnings"], ["title", "Title A\u2013Z"]]),
    h("p", {class: "small muted"}, "Filters use only facts whose quote was confirmed in the advert."));
  const list = h("div", {class: "card"}, h("p", {class: "muted"}, "Loading\u2026"));
  const picked = new Map();
  const cmp = h("button", {class: "btn primary hide", onclick: () => compare([...picked.values()])}, "Compare selected");
  app.append(h("h1", {}, "Browse results"), h("div", {class: "side"}, side, list));
  const data = await api("/api/results?" + qstr(f));
  list.textContent = "";
  list.append(h("div", {class: "row"}, h("b", {}, num(data.total) + " adverts"), h("span", {class: "grow"}), cmp));
  if (!data.rows.length) list.append(h("p", {class: "muted"}, "Nothing matches. Adverts only appear here after they have been read."));
  for (const r of data.rows) {
    const cb = h("input", {type: "checkbox", onchange: e => { const k = r.site + "|" + r.job_id; e.target.checked ? picked.set(k, r) : picked.delete(k); cmp.classList.toggle("hide", picked.size < 2); }});
    list.append(h("div", {class: "row", style: "align-items:flex-start;border-bottom:1px solid var(--line)"}, h("div", {style: "padding-top:14px"}, cb),
      h("a", {class: "item grow", href: "/job?" + qstr({site: r.site, job_id: r.job_id}), "data-nav": "", style: "border:0"},
        h("div", {class: "t1"}, r.title || "(no title)"), h("div", {class: "small muted"}, r.company, " \u00b7 ", r.site_label),
        h("div", {}, r.level ? h("span", {class: "chip"}, r.level) : null, r.years != null ? h("span", {class: "chip"}, r.years + " yrs asked") : null, r.salary ? h("span", {class: "chip"}, r.salary) : null,
          r.work_mode ? h("span", {class: "chip"}, r.work_mode) : null, r.sponsor ? h("span", {class: r.sponsor === "offered" ? "chip good" : "chip warn"}, "visa " + r.sponsor) : null,
          r.fit ? h("span", {class: "chip " + (r.fit === "strong" || r.fit === "good" ? "good" : r.fit === "poor" ? "bad" : "")}, "fit: " + r.fit) : null,
          r.warn_n ? h("span", {class: "chip bad"}, r.warn_n + " warning" + (r.warn_n > 1 ? "s" : "")) : null),
        r.summary ? h("div", {class: "small"}, h("span", {class: "ai-tag"}, "AI"), r.summary) : null)));
  }
  const pager = h("div", {class: "row"}, h("button", {class: "btn", disabled: data.offset <= 0, onclick: () => { f.offset = String(Math.max(0, data.offset - 50)); apply(); }}, "Previous"),
    h("button", {class: "btn", disabled: data.offset + 50 >= data.total, onclick: () => { f.offset = String(data.offset + 50); apply(); }}, "Next"));
  list.append(pager);
}

async function compare(rows) {
  const jobs = await Promise.all(rows.slice(0, 3).map(r => api("/api/job?" + qstr({site: r.site, job_id: r.job_id}))));
  const close = () => modal.remove();
  const cells = (fn) => jobs.map(j => h("td", {}, fn(j)));
  const fact = n => j => { const f = ((j.result || {}).parts || {}).facts; return f && f[n] ? [factText(n, f[n]), " ", f[n].status === "unconfirmed" ? h("span", {class: "chip warn"}, "unconfirmed") : null] : "Not read"; };
  const body = [["Employer", j => j.job.company], ["Place", j => j.job.location], ["Salary field", j => j.job.salary || "\u2014"], ...Object.keys(FACT_LABELS).map(n => [FACT_LABELS[n], fact(n)]),
    ["Warning signs", j => { const r = j.result; const w = ((r && r.parts.review) ? r.parts.review.warnings.filter(x => x.status === "confirmed") : []).concat(j.rules); return w.length ? w.map(x => WARN_LABELS[x.type] || x.type).join(", ") : "None found"; }],
    ["Fit", j => (((j.result || {}).parts || {}).fit || {}).fit || "\u2014"]];
  const modal = h("div", {class: "modal", onclick: e => { if (e.target === modal) close(); }}, h("div", {class: "card"}, h("div", {class: "row"}, h("h2", {class: "grow"}, "Side by side"), h("button", {class: "btn", onclick: close}, "Close")),
    h("table", {class: "t"}, h("tr", {}, h("th", {}), jobs.map(j => h("th", {}, j.job.title))), body.map(([k, fn]) => h("tr", {}, h("th", {}, k), cells(fn))))));
  document.body.append(modal);
}

// -------------------------------------------------------------- job view
async function viewJob(site, jobId) {
  if (!site || !jobId) { app.append(h("div", {class: "note"}, "Open an advert from Browse, or from the dashboard's \u201cRead with AI\u201d link.")); return; }
  const d = await api("/api/job?" + qstr({site, job_id: jobId}));
  const j = d.job, r = d.result, facts = r && r.parts.facts, review = r && r.parts.review, fitp = r && r.parts.fit;
  const readBtn = h("button", {class: "btn primary", disabled: !d.ai.ready || !d.can_read, onclick: async e => {
    e.target.disabled = true; e.target.textContent = "Reading\u2026 (a few seconds)";
    try { await api("/api/read", {site, job_id: jobId, fit: fitBox.checked}); toast("Done"); render(); } catch (err) { toast(err.message); e.target.disabled = false; e.target.textContent = "Try again"; }
  }}, r ? (d.stale ? "Advert changed: read again" : "Fill in anything missing") : "Read with AI");
  const fitBox = h("input", {type: "checkbox", disabled: !d.profile_set});
  const head = h("div", {class: "card"}, h("h1", {}, j.title || "(no title)"), h("div", {class: "muted"}, j.company, " \u00b7 ", j.location || "place not stated", " \u00b7 ", j.source),
    h("div", {}, h("span", {class: "chip " + (j.closed ? "bad" : "good")}, j.closed ? "Closed: " + j.closed_why : "Looks open"),
      d.score ? h("span", {class: "chip"}, "score " + d.score.score + " (" + d.score.band + ")") : h("span", {class: "chip dim"}, "not scored"),
      d.saved ? h("span", {class: "chip good"}, "saved by you") : null, d.track && d.track.status ? h("span", {class: "chip"}, "tracker: " + d.track.status) : null,
      d.score && d.score.dup ? h("span", {class: "chip warn"}, "duplicate of another advert") : null),
    h("div", {class: "row", style: "margin-top:10px"}, link(j.job_url, "Open advert"), j.apply_url ? link(j.apply_url, "Apply page") : null,
      h("a", {href: `http://127.0.0.1:${d.dossier.port}/company?` + qstr({name: j.company}), target: "_blank"}, "Employer dossier \u2197"),
      d.dossier.has_notes ? h("span", {class: "chip good"}, "you have dossier notes") : null, d.dossier.company ? h("span", {class: "chip"}, "Companies House: " + d.dossier.company) : null),
    d.stale ? h("div", {class: "note warn"}, "The advert text has changed since it was read. The facts below are from the old version.") : null);
  const readCard = h("div", {class: "card"}, h("div", {class: "row"}, readBtn, h("label", {style: "margin:0;display:flex;gap:6px;align-items:center;color:var(--ink)"}, fitBox, "Also judge fit (sends my \u201cWhat I want\u201d text to the AI)")),
    h("p", {class: "small muted"}, d.can_read ? "Uses 2 AI requests (3 with fit). The AI reads only the advert text shown below." : "This advert has no description, so there is nothing to read."),
    !d.ai.ready ? h("div", {class: "note warn"}, "AI is off: " + d.ai.reason) : null, r && r.cut ? h("div", {class: "note warn"}, r.cut) : null,
    r && Object.keys(r.errors || {}).length ? h("div", {class: "note bad"}, "Part of the reading failed: " + Object.entries(r.errors).map(([k, v]) => k + " (" + v + ")").join("; ") + ". Press the button to retry.") : null);
  const factCard = h("div", {class: "card"}, h("h2", {}, "What the advert says"), facts ? h("p", {class: "small muted"}, h("span", {class: "ai-tag"}, "AI"), "Read ", r.read_at.replace("T", " "), " by ", r.model || "the AI", ". A tick means code found the quote in the advert text.") : h("p", {class: "muted"}, "Not read yet."),
    facts ? Object.keys(FACT_LABELS).map(n => facts[n] ? factRow(n, facts[n]) : null) : null);
  const warns = (review ? review.warnings : []).concat(d.rules.filter(x => !(review && review.warnings.some(w => w.type === x.type && w.status === "confirmed"))));
  const warnCard = h("div", {class: "card"}, h("h2", {}, "Warning signs"), warns.length ? warns.map(warnRow) : h("p", {class: "muted"}, review ? "None found by the AI or the text rules." : "None found by the text rules (the AI has not read this yet)."));
  const sumCard = review && review.summary ? h("div", {class: "card"}, h("h2", {}, h("span", {class: "ai-tag"}, "AI"), "Summary"), h("p", {}, review.summary), review.summary_note ? h("div", {class: "note warn"}, review.summary_note) : null) : null;
  const fitCard = fitp ? h("div", {class: "card"}, h("h2", {}, h("span", {class: "ai-tag"}, "AI"), "Fit with what I want: ", fitp.fit), h("p", {class: "small muted"}, "An opinion by the AI, based on your written description. Quotes are checked."),
    [["Matches", fitp.matches], ["Concerns", fitp.concerns]].map(([t, list]) => list.length ? h("div", {}, h("h3", {}, t), list.map(i => h("div", {}, i.point, " ", statusBadge(i.status), h("div", {class: "quote"}, "\u201c" + i.quote + "\u201d")))) : null)) : null;
  const sc = d.score;
  const side = h("div", {}, h("div", {class: "card"}, h("h2", {}, "Your scoring"), sc ? [h("div", {class: "small muted"}, "Scored " + (sc.scored_at || "at an unknown time") + ". Newer adverts may not be scored."),
      h("div", {}, h("span", {class: "chip"}, "sector: " + (sc.sector || "?")), h("span", {class: "chip"}, "level: " + (sc.level || "?")), h("span", {class: "chip"}, sc.uk || "UK?")),
      sc.reasons.map(x => h("div", {class: "small"}, h("b", {}, (x.points > 0 ? "+" : "") + x.points), " ", x.text))] : h("p", {class: "muted"}, "This advert is not scored.")),
    h("div", {class: "card"}, h("h2", {}, "My history"), d.saved ? h("div", {class: "small"}, "Saved " + (d.saved.saved_at || "").replace("T", " ") + (d.saved.note ? ": " + d.saved.note : "")) : h("div", {class: "small muted"}, "Not saved."),
      d.track ? h("div", {class: "small"}, "Status: ", h("b", {}, d.track.status || "new"), d.track.notes ? " \u2013 " + d.track.notes : "") : h("div", {class: "small muted"}, "Not tracked."),
      d.events.map(e => h("div", {class: "small muted"}, e.at.replace("T", " ") + " " + e.what))),
    h("div", {class: "card"}, h("h2", {}, "Advert details"), [["Salary field", j.salary], ["Posted", j.posted_date], ["Closing", j.closing_date], ["First seen", j.first_seen], ["Last seen", j.last_seen]].map(([k, v]) => h("div", {class: "small"}, h("span", {class: "muted"}, k + ": "), v || "not stated"))),
    lifeCard(d.lifecycle));
  app.append(head, h("div", {class: "main2"}, h("div", {}, readCard, sumCard, warnCard, fitCard, factCard,
    h("div", {class: "card"}, h("details", {}, h("summary", {}, "Advert text (plain text)"), h("pre", {class: "advert"}, d.text || "(no description)"), d.text_cut ? h("p", {class: "small muted"}, "Shown cut at 40,000 characters.") : null))), side));
}
function lifeCard(l) { return h("div", {class: "card"}, h("h2", {}, "Open or closed?"), l ? h("div", {class: "small"}, "Lifecycle tracker says: ", h("b", {}, l.status), l.reason ? " (" + l.reason + ")" : "") : h("div", {class: "small muted"}, "No lifecycle record (newer adverts often have none).")); }

// ---------------------------------------------------------- accuracy view
async function viewCheck() {
  const acc = await api("/api/accuracy");
  app.append(h("h1", {}, "Accuracy check"), h("p", {class: "lead"}, "Mark what the AI got right or wrong on a sample of adverts. This shows which fields you can trust and which to check by hand. Marking costs no AI requests."));
  app.append(h("div", {class: "card"}, h("h2", {}, "Accuracy per field (" + acc.total + " marks)"), h("table", {class: "t"}, h("tr", {}, ["Field", "Marked", "Right", "Wrong", "Accuracy", "When quote was confirmed", "Advice"].map(x => h("th", {}, x))),
    acc.fields.map(f => h("tr", {}, h("td", {}, f.label), h("td", {}, f.n), h("td", {}, f.right), h("td", {}, f.wrong), h("td", {}, f.accuracy == null ? "\u2014" : f.accuracy + "%"),
      h("td", {}, f.confirmed_accuracy == null ? "\u2014" : f.confirmed_accuracy + "% of " + f.confirmed_n), h("td", {}, h("span", {class: "chip " + (f.advice === "fine to trust" ? "good" : f.advice === "check by hand" ? "bad" : f.advice === "use with care" ? "warn" : "dim")}, f.advice)))))));
  const box = h("div", {}); app.append(box);
  async function next(skip) {
    box.textContent = ""; const s = await api("/api/check/next?" + qstr({skip}));
    if (s.empty) { box.append(h("div", {class: "note"}, "Nothing to check yet: read some adverts first, or you have marked everything.")); return; }
    const marks = s.marks, facts = s.result.parts.facts || {}, review = s.result.parts.review || {}, fitp = s.result.parts.fit;
    const mark = f => h("div", {class: "row", style: "margin-top:4px"}, h("button", {class: "btn sm" + (marks[f] === "right" ? " primary" : ""), onclick: () => set(f, "right")}, "\u2713 Right"),
      h("button", {class: "btn sm danger" + (marks[f] === "wrong" ? " primary" : ""), onclick: () => set(f, "wrong")}, "\u2717 Wrong"), marks[f] ? h("button", {class: "btn sm", onclick: () => set(f, "clear")}, "Clear") : null);
    async function set(f, v) { await api("/api/check", {site: s.site, job_id: s.job_id, field: f, verdict: v}); marks[f] = v === "clear" ? undefined : v; draw(); }
    const draw = () => {
      box.textContent = "";
      const stated = s.fields.filter(f => FACT_LABELS[f] && facts[f] && facts[f].status !== "not_stated"), blank = s.fields.filter(f => FACT_LABELS[f] && facts[f] && facts[f].status === "not_stated");
      box.append(h("div", {class: "card"}, h("div", {class: "row"}, h("h2", {class: "grow"}, s.title + " \u2013 " + s.company), h("button", {class: "btn", onclick: () => next(s.site + "|" + s.job_id)}, "Skip to another"), h("button", {class: "btn primary", onclick: () => next("")}, "Next advert")),
        h("div", {class: "grid2"}, h("div", {}, stated.map(f => factRow(f, facts[f], mark)),
          s.fields.includes("warnings") ? h("div", {class: "fact"}, h("div", {class: "k"}, "Warning signs"), h("div", {}, ((review.warnings || []).concat(s.result.rules || [])).map(warnRow), ((review.warnings || []).length + (s.result.rules || []).length) ? null : h("div", {class: "muted"}, "None found"), mark("warnings"))) : null,
          s.fields.includes("summary") ? h("div", {class: "fact"}, h("div", {class: "k"}, "Summary"), h("div", {}, h("span", {class: "ai-tag"}, "AI"), review.summary, mark("summary"))) : null,
          s.fields.includes("fit") && fitp ? h("div", {class: "fact"}, h("div", {class: "k"}, "Fit"), h("div", {}, h("span", {class: "ai-tag"}, "AI"), fitp.fit, mark("fit"))) : null,
          blank.length ? h("details", {}, h("summary", {}, "Also check the \u201cnot stated\u201d answers (was it really missing?)"), blank.map(f => h("div", {class: "fact"}, h("div", {class: "k"}, FACT_LABELS[f]), h("div", {}, "Not stated", mark(f))))) : null),
          h("div", {}, h("h3", {}, "The advert"), h("pre", {class: "advert"}, s.text || "(text not available)")))));
    };
    draw();
  }
  await next("");
}

// --------------------------------------------------------- settings view
async function viewSettings() {
  const p = await api("/api/profile");
  const ta = h("textarea", {maxlength: 3000, placeholder: "For example: graduate or junior roles in London in investment banking, risk or policy research. Not sales or commission-only. Happy with a 2:1 degree. I need no visa sponsorship."}, "");
  ta.value = p.text;
  const a = STATUS.ai;
  app.append(h("h1", {}, "What I want"), h("p", {class: "lead"}, "A short description in your own words (not a CV). It is used to judge how well an advert fits."),
    h("div", {class: "card"}, ta, h("div", {class: "row", style: "margin-top:10px"}, h("button", {class: "btn primary", onclick: async () => { await api("/api/profile", {text: ta.value}); toast("Saved"); await refreshStatus(); }}, "Save"), h("span", {class: "small muted"}, "Stays on this computer. It is sent to the AI only when you tick \u201cjudge fit\u201d and start a read.")))
    , h("div", {class: "card"}, h("h2", {}, "AI helper"), h("div", {class: "small"}, "Status: ", a.ready ? "ready" : "not ready (" + a.reason + ")"), h("div", {class: "small"}, "Model: ", a.model || "unknown"), h("div", {class: "small"}, `Used today: ${a.used_today} of ${a.daily_limit}`),
      h("p", {class: "small muted"}, "Settings live in ai/.env, which this app never reads. The AI cannot search the web: everything it says comes from the advert text it is given.")),
    h("div", {class: "card"}, h("h2", {}, "Data sources"), h("div", {class: "small muted"}, "Scores last run: " + (STATUS.scored_at || "unknown")), STATUS.sources.map(x => h("div", {class: "small"}, x.found ? "\u2713 " : "\u2717 ", x.label, x.found ? "" : " \u2013 not found"))));
}
render();
