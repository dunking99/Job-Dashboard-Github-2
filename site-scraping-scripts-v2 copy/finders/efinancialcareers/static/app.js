"use strict";
const $ = (s) => document.querySelector(s);
const state = { q: "", desc: false, hideClosed: true, sort: "newest",
  rate: false, rateInfo: null, rtypes: null, sectors: new Set(), types: new Set(), locs: new Set(), sites: new Set(), countries: new Set(["United Kingdom"]), jobtypes: new Set(), works: new Set(), rows: [], total: 0, selected: null, loading: false, token: 0, today: "" };
const PAGE = 80;
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

/* a stable hue (0-359) from any label, so a sector keeps its colour everywhere */
function hue(label) {
  let h = 2166136261;
  for (const ch of (label || "?")) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); }
  return ((h >>> 0) % 360);
}
const rowHue = (j) => hue(j.sector || j.company);
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
/* the company mark: the logo on a white plate when we have one; otherwise (or if the image fails) the coloured letter */
const mark = (j, cls = "") => `<div class="tile ${cls}">${esc(initial(j.company))}${j.logo ? `<img src="/logos/${encodeURIComponent(j.logo)}" alt="" loading="lazy" onerror="this.remove()">` : ""}</div>`;
const initial = (s) => ((s || "?").replace(/^(the|a)\s+/i, "").match(/[A-Za-z0-9]/) || ["?"])[0].toUpperCase();
function fmt(d, year) {
  if (!d) return "";
  const [y, m, dd] = d.split("-").map(Number);
  return `${dd} ${MONTHS[m - 1]}${year ? " " + y : ""}`;
}
function daysTo(d) { return Math.round((new Date(d) - new Date(state.today)) / 864e5); }

/* ---------- data ---------- */
function params(offset) {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.desc) p.set("desc", "1");
  if (state.rate) {
    p.set("rate", "1");
    if (state.rtypes) { p.set("rt", "1"); state.rtypes.forEach((v) => p.append("rtype", v)); }   // null = use the saved choice
  }
  p.set("hide_closed", state.hideClosed ? "1" : "0");
  p.set("sort", state.sort);
  p.set("offset", offset); p.set("limit", PAGE);
  state.sectors.forEach((v) => p.append("sector", v));
  state.types.forEach((v) => p.append("type", v));
  state.locs.forEach((v) => p.append("location", v));
  state.sites.forEach((v) => p.append("site", v));
  state.countries.forEach((v) => p.append("country", v));
  state.jobtypes.forEach((v) => p.append("jobtype", v));
  state.works.forEach((v) => p.append("work", v));
  return p;
}
async function load(reset) {
  if (state.loading && !reset) return;
  const token = ++state.token;
  state.loading = true;
  const offset = reset ? 0 : state.rows.length;
  const res = await (await fetch("/api/jobs?" + params(offset))).json();
  if (token !== state.token) return;
  state.loading = false;
  state.today = res.today;
  state.total = res.total;
  if (reset) { state.rows = res.jobs; $("#list").scrollTop = 0; } else state.rows = state.rows.concat(res.jobs);
  renderFacets(res);
  renderList(reset, offset);
  state.rateInfo = res.rate || null;
  if (res.rate) { state.rtypes = new Set(res.rate.selected); renderRateTypes(res.rate); }
  renderHead(res);
}

/* ---------- rail ---------- */
function facet(el, items, selected, onToggle) {
  el.innerHTML = "";
  const seen = new Set();
  const all = items.slice();
  selected.forEach((v) => { if (!all.some(([n]) => n === v)) all.push([v, 0]); });  // keep ticked options visible at 0
  for (const [name, n] of all) {
    seen.add(name);
    const b = document.createElement("button");
    b.className = "opt"; b.style.setProperty("--h", hue(name));
    b.setAttribute("aria-pressed", selected.has(name));
    b.innerHTML = `<span class="dot"></span><span class="nm" title="${esc(name)}">${esc(name)}</span><span class="n">${n.toLocaleString()}</span>`;
    b.onclick = () => { selected.has(name) ? selected.delete(name) : selected.add(name); onToggle(); };
    el.appendChild(b);
  }
}
function renderCountry(res) {   /* UK only <-> every country, one click */
  const uk = res.default_country, n = (res.countries || []).find(([c]) => c === uk), all = (res.countries || []).reduce((a, [, k]) => a + k, 0);
  const only = state.countries.size === 1 && state.countries.has(uk);
  $("#countryOpts").innerHTML = `<button class="opt" aria-pressed="${only}" data-c="uk"><span class="dot"></span><span class="nm">${esc(uk)} only</span><span class="n">${(n ? n[1] : 0).toLocaleString()}</span></button>` +
    `<button class="opt" aria-pressed="${!state.countries.size}" data-c="all"><span class="dot"></span><span class="nm">Every country</span><span class="n">${all.toLocaleString()}</span></button>`;
  $("#countryOpts").querySelectorAll("button").forEach((b) => { b.onclick = () => { state.countries.clear(); if (b.dataset.c === "uk") state.countries.add(uk); load(true); }; });
}
function renderFacets(res) {
  if ($("#countryOpts")) renderCountry(res);
  facet($("#sectorOpts"), res.sectors, state.sectors, () => load(true));
  facet($("#typeOpts"), res.types, state.types, () => load(true));
  $("#clearSectors").hidden = !state.sectors.size;
  renderDrops(res);
  if (res.sites.length > 1) {
    $("#facetSite").hidden = false;
    facet($("#siteOpts"), res.sites, state.sites, () => load(true));
  }
  $("#siteLine").textContent = res.sites.map(([s]) => s).join(" · ");
}

/* Filter buttons under the search bar. Type and Sector share their ticked sets with the left column,
   so ticking in either place shows in both. Location is only here. */
const DROPS = [
  { key: "countries", label: "Country", set: () => state.countries, limit: 70, noun: "countries" },
  { key: "locations", label: "Location", set: () => state.locs, limit: 40, noun: "places" },
  { key: "types", label: "Seniority", set: () => state.types, limit: 60, noun: "levels" },
  { key: "jobtypes", label: "Job type", set: () => state.jobtypes, limit: 20, noun: "job types" },
  { key: "works", label: "Work arrangement", set: () => state.works, limit: 20, noun: "arrangements" },
  { key: "sectors", label: "Sector", set: () => state.sectors, limit: 60, noun: "sectors" },
];
const PLACEHOLDERS = [];
function closeDrops(except) {
  document.querySelectorAll(".fdrop").forEach((d) => {
    if (d === except) return;
    d.querySelector(".fpanel").hidden = true; d.querySelector(".fbtn").setAttribute("aria-expanded", false);
  });
}
function buildFilterBar() {
  const bar = $("#filterbar");
  for (const d of DROPS) {
    const wrap = document.createElement("div"); wrap.className = "fdrop"; wrap.id = "fd-" + d.key;
    wrap.innerHTML = `<button class="fbtn" aria-expanded="false" aria-haspopup="true">${d.label} <span class="fcount" hidden></span><svg class="fcaret" viewBox="0 0 12 8"><path d="M1 1.5 6 6.5l5-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button><div class="fpanel" hidden></div>`;
    wrap.querySelector(".fbtn").onclick = (e) => {
      e.stopPropagation();
      const panel = wrap.querySelector(".fpanel"), open = panel.hidden;
      closeDrops(wrap);
      panel.hidden = !open; e.currentTarget.setAttribute("aria-expanded", open);
    };
    bar.appendChild(wrap);
  }
  for (const label of PLACEHOLDERS) {
    const b = document.createElement("button"); b.className = "fbtn"; b.disabled = true; b.textContent = label; bar.appendChild(b);
  }
}
function renderDrops(res) {
  for (const d of DROPS) {
    const sel = d.set(), wrap = $("#fd-" + d.key), panel = wrap.querySelector(".fpanel");
    const all = res[d.key].slice();
    sel.forEach((v) => { if (!all.some(([n]) => n === v)) all.push([v, 0]); });   // ticked ones stay visible at 0
    const shown = all.slice(0, Math.max(d.limit, sel.size));
    const top = panel.scrollTop;
    panel.innerHTML = "";
    for (const [name, n] of shown) {
      const b = document.createElement("button");
      b.className = "fopt"; b.setAttribute("aria-pressed", sel.has(name));
      b.innerHTML = `<span class="nm" title="${esc(name)}">${esc(name)}</span><span class="n">${n.toLocaleString()}</span>`;
      b.onclick = () => { sel.has(name) ? sel.delete(name) : sel.add(name); load(true); };
      panel.appendChild(b);
    }
    if (all.length > shown.length) {
      const m = document.createElement("div"); m.className = "fmore";
      m.textContent = `Top ${shown.length} of ${all.length.toLocaleString()} ${d.noun}`; panel.appendChild(m);
    }
    panel.scrollTop = top;
    const fc = wrap.querySelector(".fcount"); fc.hidden = !sel.size; fc.textContent = sel.size;
  }
}
document.addEventListener("click", (e) => { if (!e.target.closest(".fdrop")) closeDrops(null); });
buildFilterBar();

/* ---------- list ---------- */
/* TRIAL v2: three new row concepts, applied to the first three jobs only (v = 1, 2 or 3) */
function rowTrial(j, v) {
  const rolling = !j.closing && j.deadline_text;
  const d = j.closing ? daysTo(j.closing) : null;
  const soon = d !== null && d >= 0 && d <= 7;
  const co = esc(j.company || "Company not listed"), loc = j.location ? esc(j.location) : "";
  const title = esc(j.title || "(no title)");
  const sector = esc(j.sector || ""), type = esc(j.type || "");
  const st = d === null ? "" : d < 0 ? "closed" : soon ? "soon" : "";
  if (v === 1) {
    const big = d === null ? (rolling ? "OPEN" : "") : d < 0 ? "CLOSED" : d === 0 ? "TODAY" : d;
    const unit = d === null ? (rolling ? "APPLY ANY TIME" : "") : d < 0 ? "" : d === 0 ? "LAST DAY" : d === 1 ? "DAY LEFT" : "DAYS LEFT";
    return `<div class="dossier-top"><div class="dossier-ref">${mark(j)}<span>${type || "JOB BRIEF"}</span></div><div class="dossier-count ${st}"><b>${big}</b><small>${unit}</small></div></div>
      <div class="dossier-main"><div class="t">${title}</div><div class="dossier-company">${co}</div></div>
      <div class="dossier-foot"><span>${loc || "Location not listed"}</span><span>${sector || "General"}</span></div>`;
  }
  if (v === 2) {
    const day = j.closing ? String(+j.closing.slice(8, 10)) : "∞";
    const month = j.closing ? MONTHS[+j.closing.slice(5, 7) - 1].toUpperCase() : "OPEN";
    return `<div class="signal-date ${st}"><b>${day}</b><span>${month}</span></div><div class="signal-body"><div class="signal-line"><span>${mark(j, "signal-mark")}</span><span class="signal-company">${co}</span><span class="signal-type">${type || "JOB"}</span></div><div class="t">${title}</div><div class="signal-foot"><span>${loc || "Location not listed"}</span><span>${j.closing ? (d === 0 ? "Closes today" : `${d} days to act`) : "Rolling deadline"}</span></div></div>`;
  }
  const [mon, day] = j.closing ? [MONTHS[+j.closing.slice(5, 7) - 1], +j.closing.slice(8, 10)] : [rolling ? "OPEN" : "", rolling ? "∞" : "–"];
  return `<div class="calendar-stub ${st}"><span>${mon}</span><b>${day}</b></div><div class="calendar-body"><div class="calendar-company">${co}<span>${mark(j, "calendar-mark")}</span></div><div class="t">${title}</div><div class="calendar-foot"><span>${loc || "Location not listed"}</span><span>${sector || type || "Job"}</span></div></div>`;
}
/* TRIAL v3: three compact concepts for jobs 4-6 (v = 4, 5 or 6) */
function rowNeo(j, v) {
  const rolling = !j.closing && j.deadline_text;
  const d = j.closing ? daysTo(j.closing) : null;
  const st = d === null ? "" : d < 0 ? "closed" : d <= 7 ? "soon" : "";
  const co = esc(j.company || "Company not listed"), loc = j.location ? esc(j.location) : "";
  const title = esc(j.title || "(no title)");
  if (v === 4) {   // LEAF: a tear-off calendar leaf carries the deadline; everything else is two thin lines
    const [mon, day] = j.closing ? [MONTHS[+j.closing.slice(5, 7) - 1], +j.closing.slice(8, 10)] : [rolling ? "Open" : "", rolling ? "∞" : "–"];
    return `<div class="leaf ${st}"><i>${mon}</i><b>${day}</b></div>
      <div class="n-body"><div class="t">${title}</div>
        <div class="n-meta"><b>${co}</b>${loc ? `<span>${loc}</span>` : ""}</div></div>`;
  }
  if (v === 5) {   // RING: the days left drawn as a small dial on the right
    const p = d === null ? 100 : d < 0 ? 0 : Math.min(100, (d / 30) * 100);
    const num = d === null ? (rolling ? "∞" : "") : d < 0 ? "–" : d > 99 ? "99+" : d;
    return `<div class="n-body"><div class="t">${title}</div>
        <div class="n-meta"><span class="n-dot">${mark(j)}</span><b>${co}</b>${loc ? `<span>${loc}</span>` : ""}</div></div>
      <div class="ring ${st} ${d === null ? "open" : ""}" style="--p:${p}" title="${d === null ? "Rolling deadline" : d < 0 ? "Closed" : d + " days left"}"><span>${num}</span></div>`;
  }
  // LEGEND: the company sits on the card's top edge like a label on a fieldset
  const when = j.closing ? (d < 0 ? "Closed " : "Closes ") + fmt(j.closing) : rolling ? "Rolling" : "";
  return `<div class="legend"><span class="n-dot">${mark(j)}</span>${co}</div>
    <div class="t">${title}</div>
    <div class="n-meta"><span>${loc}</span><span class="when2 ${st}">${when}</span></div>`;
}
function rowEl(j, i, trial) {
  const li = document.createElement("li");
  li.className = "row in" + (trial > 3 ? " neo n" + trial : trial ? " trial t" + trial : ""); li.role = "option"; li.dataset.id = j.id;
  li.style.setProperty("--h", rowHue(j));
  li.style.animationDelay = Math.min(i, 12) * 18 + "ms";
  li.setAttribute("aria-selected", j.id === state.selected);
  let when = "";
  if (j.closing) {
    const d = daysTo(j.closing);
    const cls = d < 0 ? "closed" : d <= 7 ? "soon" : "";
    when = `<div class="when ${cls}">${d < 0 ? "Closed" : "Closes"}<b>${fmt(j.closing)}</b></div>`;
  } else if (j.deadline_text) {
    when = `<div class="when">Deadline<b>${esc(/rolling/i.test(j.deadline_text) ? "Rolling" : j.deadline_text)}</b></div>`;
  }
  const rated = j.rating ? `<span class="tag rated ${j.rating}">${{ love: "Love", like: "Like", okay: "Okay", no: "No" }[j.rating]}</span>` : "";
  const tags = rated + [...(j.types && j.types.length ? j.types : [j.type]), j.sector].filter(Boolean).map((t) => `<span class="tag" style="--h:${hue(t)}">${esc(t)}</span>`).join("");
  li.onclick = () => select(j.id);
  if (trial) { li.innerHTML = trial > 3 ? rowNeo(j, trial) : rowTrial(j, trial); return li; }
  li.innerHTML = `${mark(j)}
    <div><div class="t">${esc(j.title || "(no title)")}</div>
      <div class="c"><span class="co">${esc(j.company || "Company not listed")}</span>${j.location ? `<span>· ${esc(j.location)}</span>` : ""}</div>
      ${tags ? `<div class="tags">${tags}</div>` : ""}</div>${when}`;
  li.onclick = () => select(j.id);
  return li;
}
function renderList(reset, offset) {
  const list = $("#list");
  if (reset) list.innerHTML = "";
  state.rows.slice(offset).forEach((j, i) => list.appendChild(rowEl(j, i, !state.rate && offset === 0 && i < 6 ? i + 1 : 0)));
  list.querySelector(".sentinel")?.remove();
  if (state.rows.length < state.total) {
    const s = document.createElement("li");
    s.className = "sentinel"; s.textContent = "Loading more…";
    list.appendChild(s); io.observe(s);
  }
  const none = state.total === 0;
  $("#empty").hidden = !none; list.hidden = none;
}
const io = new IntersectionObserver((e) => { if (e[0].isIntersecting) load(false); }, { root: $("#list"), rootMargin: "400px" });

function renderHead(res) {
  $("#count").textContent = res.total.toLocaleString();
  $("#countLabel").textContent = res.total === 1 ? "job" : "jobs";
  if (res.rate) $("#hiddenNote").textContent = ` · ${res.rate.done} of ${res.rate.size} rated (${res.rate.love} love, ${res.rate.okay} okay, ${res.rate.no} no)`;
  else $("#hiddenNote").textContent = res.closed_hidden && state.hideClosed ? ` · ${res.closed_hidden.toLocaleString()} closed hidden` : "";
  const chips = $("#activeChips"); chips.innerHTML = "";
  const add = (name, set) => {
    const c = document.createElement("button"); c.className = "chip"; c.style.setProperty("--h", hue(name));
    c.innerHTML = `${esc(name)}<svg><use href="#i-x"/></svg>`; c.setAttribute("aria-label", "Remove " + name);
    c.onclick = () => { set.delete(name); load(true); }; chips.appendChild(c);
  };
  state.countries.forEach((n) => add(n, state.countries));
  state.jobtypes.forEach((n) => add(n, state.jobtypes));
  state.works.forEach((n) => add(n, state.works));
  state.types.forEach((n) => add(n, state.types));
  state.locs.forEach((n) => add(n, state.locs));
  state.sectors.forEach((n) => add(n, state.sectors));
  $("#emptyHint").textContent = state.q ? `Nothing found for “${state.q}”. Try fewer words${state.desc ? "" : ", or tick “Search descriptions too”"}.` : "Try clearing a filter.";
}

/* ---------- detail ---------- */
function describe(text) {
  /* the saved text has one paragraph per line: short lines with no full stop are headings, "- " lines are bullets */
  const bullet = /^[-•*·]\s+/;
  const lines = text.replace(/\r/g, "").split("\n").map((l) => l.trim()).filter(Boolean);
  let out = "", list = [];
  const flush = () => { if (list.length) { out += `<ul>${list.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>`; list = []; } };
  for (const l of lines) {
    if (bullet.test(l)) { list.push(l.replace(bullet, "")); continue; }
    flush();
    out += l.length <= 60 && !/[.,;:!?]$/.test(l) && l.split(" ").length <= 8 ? `<h4>${esc(l)}</h4>` : `<p>${esc(l)}</p>`;
  }
  flush();
  return out;
}
async function select(id, scroll) {
  state.selected = id;
  history.replaceState(null, "", "#" + encodeURIComponent(id));
  document.querySelectorAll(".row").forEach((r) => r.setAttribute("aria-selected", r.dataset.id === id));
  if (scroll) document.querySelector(`.row[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "nearest" });
  const j = await (await fetch("/api/job?id=" + encodeURIComponent(id))).json();
  if (state.selected !== id) return;
  const h = rowHue(j);
  const body = $("#detailBody");
  const fact = (icon, label, val) => `<div class="fact"><dt><svg><use href="#i-${icon}"/></svg>${label}</dt><dd class="${val ? "" : "none"}">${val ? esc(val) : "Not listed"}</dd></div>`;
  const closes = j.closing ? fmt(j.closing, true) + (daysTo(j.closing) < 0 ? " (closed)" : "") : (j.deadline_text || "");
  const link = j.apply_url || j.url;
  body.style.setProperty("--h", h);
  body.innerHTML = `
    <div class="dh">
      <button class="btn back" id="back"><svg><use href="#i-back"/></svg>All jobs</button>
      <div class="who">${mark(j, "big")}<span>${esc(j.company || "Company not listed")}</span></div>
      <h1>${esc(j.title)}</h1>
      <div class="tags">${[...(j.types && j.types.length ? j.types : [j.type]), j.sector].filter(Boolean).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>
      ${state.rate ? `<div class="rate-row"><span>How do you feel about this job?</span><button class="rbtn love" data-r="love" aria-pressed="${j.rating === "love"}">Love <kbd>L</kbd></button><button class="rbtn okay" data-r="okay" aria-pressed="${j.rating === "okay"}">Okay <kbd>O</kbd></button><button class="rbtn no" data-r="no" aria-pressed="${j.rating === "no"}">No <kbd>N</kbd></button></div>` : ""}
      <div class="cta">${j.apply_url ? `<a class="btn primary" href="${esc(j.apply_url)}" target="_blank" rel="noopener">Apply on the employer's site<svg><use href="#i-out"/></svg></a>` : ""}${j.url ? `<a class="btn${j.apply_url ? "" : " primary"}" href="${esc(j.url)}" target="_blank" rel="noopener">View on ${esc(j.site)}<svg><use href="#i-out"/></svg></a>` : ""}<a class="btn apply-desk" href="http://${location.hostname}:7513/job?key=${encodeURIComponent("efinancialcareers:" + j.id.slice(j.id.indexOf("|") + 1))}" target="_blank" rel="noopener">Apply</a></div>
    </div>
    <dl class="facts" style="margin:0">
      ${fact("pin", "Location", j.location)}${fact("clock", "Closes", closes)}
      <div class="fact"><dt>Salary</dt><dd class="${j.salary ? "" : "none"}">${j.salary ? esc(j.salary) : "Not listed"}</dd></div>
      <div class="fact"><dt>Posted</dt><dd class="${j.posted ? "" : "none"}">${j.posted ? fmt(j.posted, true) : j.first_seen ? "Not shown by the site (first seen " + fmt(j.first_seen, true) + ")" : "Not listed"}</dd></div>
      ${j.contract ? `<div class="fact"><dt>Contract</dt><dd>${esc(j.contract)}</dd></div>` : ""}
      ${j.work && j.work !== "Not given" ? `<div class="fact"><dt>Work arrangement</dt><dd>${esc(j.work)}</dd></div>` : ""}
      ${j.subsectors && j.subsectors.length ? `<div class="fact"><dt>Sector</dt><dd>${esc(j.subsectors.join("; "))}</dd></div>` : ""}
      ${j.commences ? `<div class="fact"><dt>Expected start</dt><dd>${esc(j.commences)}</dd></div>` : ""}
    </dl>
    ${j.gone_note ? `<div class="nodesc"><b>${esc(j.gone_note)}</b>${j.last_seen ? " Last seen " + fmt(j.last_seen, true) + "." : ""}</div>` : ""}
    ${j.description ? `<div class="desc">${describe(j.description)}</div>` : `<div class="nodesc"><b>No description saved for this job yet.</b> Open it on ${esc(j.site)} to read it.</div>`}`;
  $("#detailEmpty").hidden = true; body.hidden = false;
  body.style.animation = "none"; void body.offsetWidth; body.style.animation = "";
  body.scrollTop = 0;
  document.body.classList.add("detail-open");
  $("#back").onclick = () => document.body.classList.remove("detail-open");
  body.querySelectorAll(".rbtn").forEach((b) => { b.onclick = () => rate(id, b.dataset.r); });
}

/* ---------- rating mode: Love / Okay / No on the sample of jobs. Saved to user_data/user.sqlite ---------- */
async function rate(id, label) {
  const cur = state.rows.find((r) => r.id === id);
  if (cur && cur.rating === label) label = "";          // pressing the same answer again clears it
  await fetch("/api/rate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, label }) });
  const i = state.rows.findIndex((r) => r.id === id);
  const nextUnrated = state.rows.slice(i + 1).concat(state.rows.slice(0, i)).find((r) => !r.rating && r.id !== id);
  await load(true);
  const target = label && nextUnrated ? nextUnrated.id : id;
  select(target, true);
}
function renderRateTypes(r) {
  const bar = $("#ratebar"); bar.hidden = false; bar.innerHTML = "<span>Rate jobs of type:</span>";
  for (const [name, n] of r.types) {
    const b = document.createElement("button");
    b.className = "fopt rtype"; b.setAttribute("aria-pressed", state.rtypes.has(name));
    b.innerHTML = `<span class="nm">${esc(name)}</span><span class="n">${n.toLocaleString()}</span>`;
    b.onclick = () => { state.rtypes.has(name) ? state.rtypes.delete(name) : state.rtypes.add(name); state.selected = null; load(true).then(() => { if (state.rows.length) select((state.rows.find((x) => !x.rating) || state.rows[0]).id); }); };
    bar.appendChild(b);
  }
}
function setRateMode(on) {
  state.rate = on;
  if (!on) { state.rtypes = null; $("#ratebar").hidden = true; }
  document.body.classList.toggle("rating", on);
  $("#rateToggle").textContent = on ? "Back to all jobs" : "Rate 50 jobs";
  state.selected = null; $("#detailBody").hidden = true; $("#detailEmpty").hidden = false;
  load(true).then(() => { if (on && state.rows.length) select((state.rows.find((r) => !r.rating) || state.rows[0]).id); });
}
$("#rateToggle").onclick = () => setRateMode(!state.rate);

/* ---------- controls ---------- */
let t;
$("#q").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { state.q = e.target.value.trim(); load(true); }, 180); });
$("#inDesc").onchange = (e) => { state.desc = e.target.checked; load(true); };
$("#hideClosed").onchange = (e) => { state.hideClosed = e.target.checked; load(true); };
$("#sort").onchange = (e) => { state.sort = e.target.value; load(true); };
$("#clearSectors").onclick = () => { state.sectors.clear(); load(true); };
$("#resetAll").onclick = () => { state.q = ""; $("#q").value = ""; state.sectors.clear(); state.types.clear(); state.locs.clear(); state.sites.clear(); state.countries.clear(); state.jobtypes.clear(); state.works.clear(); load(true); };
$("#railOpen").onclick = () => document.body.classList.add("rail-open");
$("#railClose").onclick = $("#scrim").onclick = () => document.body.classList.remove("rail-open");

document.addEventListener("keydown", (e) => {
  const typing = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
  if (e.key === "/" && !typing) { e.preventDefault(); $("#q").focus(); $("#q").select(); return; }
  if (state.rate && !typing && ({ l: "love", o: "okay", n: "no" })[e.key] && state.selected) { rate(state.selected, { l: "love", o: "okay", n: "no" }[e.key]); return; }
  if (e.key === "Escape") {
    if (typing) document.activeElement.blur();
    document.body.classList.remove("detail-open", "rail-open"); return;
  }
  if ((e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "j" || e.key === "k") && (!typing || document.activeElement.id === "q")) {
    if (!state.rows.length) return;
    e.preventDefault();
    const i = state.rows.findIndex((r) => r.id === state.selected);
    const down = e.key === "ArrowDown" || e.key === "j";
    const n = Math.max(0, Math.min(state.rows.length - 1, i < 0 ? 0 : i + (down ? 1 : -1)));
    select(state.rows[n].id, true);
  }
});

(async () => {
  await load(true);
  const hash = decodeURIComponent(location.hash.slice(1));
  if (hash) select(hash, true);
  else if (state.rows.length && innerWidth > 1180) select(state.rows[0].id);
})();

/* auto-reload: when the server restarts or a page file changes, refresh this page by itself */
(() => {
  let seen = null;
  setInterval(async () => {
    try {
      const v = (await (await fetch("/api/version", { cache: "no-store" })).json()).v;
      if (seen === null) seen = v; else if (v !== seen) location.reload();
    } catch (e) { /* server is restarting: keep trying */ }
  }, 1500);
})();
