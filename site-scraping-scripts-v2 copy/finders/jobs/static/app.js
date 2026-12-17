"use strict";
const $ = (s) => document.querySelector(s);
const state = { uk: true, q: "", desc: false, hideClosed: true, sort: "newest", minScore: 0,
  round: null, job: null, sectors: new Set(), types: new Set(), locs: new Set(), sites: new Set(), rows: [], total: 0, selected: null, loading: false, token: 0, today: "" };
const PAGE = 80;
let waiting;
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
  p.set("hide_closed", state.hideClosed ? "1" : "0");
  p.set("sort", state.sort);
  if (state.minScore) p.set("min_score", state.minScore);
  p.set("uk", state.uk ? "1" : "0");
  const nr = state.narrow || {};
  if (nr.field) p.append("field", nr.field);
  if (nr.london) p.set("london", "1");
  if (nr.remote) p.set("remote", "1");
  p.set("hide_unpaid", nr.unpaid === false ? "0" : "1");
  if (nr.advert) p.set("has_advert", "1");
  if (nr.applied) p.set("not_applied", "1");
  p.set("collapse", nr.collapse === false ? "0" : "1");
  p.set("offset", offset); p.set("limit", PAGE);
  state.sectors.forEach((v) => p.append("sector", v));
  state.types.forEach((v) => p.append("type", v));
  state.locs.forEach((v) => p.append("location", v));
  state.sites.forEach((v) => p.append("site", v));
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
function renderFacets(res) {
  facet($("#typeOpts"), res.types, state.types, () => load(true));
  renderDrops(res);
  if (res.sites.length) {
    $("#facetSite").hidden = false;
    facet($("#siteOpts"), res.sites, state.sites, () => load(true));
  }
}

/* Filter buttons under the search bar. Type and Sector share their ticked sets with the left column,
   so ticking in either place shows in both. Location is only here. */
const DROPS = [
  { key: "locations", label: "Location", set: () => state.locs, limit: 40, noun: "places" },
  { key: "types", label: "Job type", set: () => state.types, limit: 60, noun: "types" },
  { key: "sites", label: "Site", set: () => state.sites, limit: 20, noun: "sites" },
];
const PLACEHOLDERS = ["Filter 4", "Filter 5", "Filter 6"];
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
/* relevance score (relevance/score.py): an estimate from the profile, not yet checked against your own marks */
const BAND_COLOUR = { Strong: "#1f7a4d", Possible: "#8a6d00", Weak: "#6b6b6b", No: "#9b2c2c" };
function scoreTag(j) {
  if (j.score == null) return "";
  return `<span class="tag" title="${esc(j.band || "")} · the older hand-written score" style="background:${BAND_COLOUR[j.band] || "#666"};color:#fff">Old ${j.score} ${esc(j.band || "")}</span>`;
}
/* Match: learned from your own ratings (relevance/learn.py). Every job starts at 50. */
const matchTag = (j) => (j.match == null ? "" : `<span class="tag match" title="Learned from your ratings">Match ${j.match}</span>`);
const trialFor = (i) => (state.sort !== "match" && i < 6 ? i + 1 : 0);   // the trial row designs have no room for a Match number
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
  const tags = matchTag(j) + rated + scoreTag(j) + [...(j.types && j.types.length ? j.types : [j.type]), j.sector].filter(Boolean).map((t) => `<span class="tag" style="--h:${hue(t)}">${esc(t)}</span>`).join("");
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
  state.rows.slice(offset).forEach((j, i) => list.appendChild(rowEl(j, i, trialFor(offset + i))));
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
  $("#hiddenNote").textContent = res.loading.length ? ` open · still loading ${res.loading.join(", ")}` : res.uk_hidden ? ` open · ${res.uk_hidden.toLocaleString()} outside the UK hidden` : " open";
  const nn = res.narrow || {}, bits = [];
  if (nn.unpaid_removed) bits.push(`${nn.unpaid_removed.toLocaleString()} unpaid hidden (<a href="#" id="showUnpaid">show them</a>)`);
  if (nn.copies_folded) bits.push(`${nn.copies_folded.toLocaleString()} copies folded into other rows`);
  if (nn.field_removed) bits.push(`${nn.field_removed.toLocaleString()} outside this field`);
  if (nn.london_removed) bits.push(`${nn.london_removed.toLocaleString()} not in London`);
  if (nn.remote_removed) bits.push(`${nn.remote_removed.toLocaleString()} not remote`);
  if (nn.no_advert_removed) bits.push(`${nn.no_advert_removed.toLocaleString()} without a full advert`);
  if (nn.applied_removed) bits.push(`${nn.applied_removed.toLocaleString()} already applied to`);
  if (nn.unknown_location_kept && (state.narrow || {}).london) bits.push(`${nn.unknown_location_kept.toLocaleString()} with no place given are still shown`);
  $("#hiddenNote").innerHTML = $("#hiddenNote").innerHTML + (bits.length ? " · " + bits.join(" · ") : "");
  const su = $("#showUnpaid"); if (su) su.onclick = (ev) => { ev.preventDefault(); $("#nUnpaid").checked = false; $("#nUnpaid").onchange(); };
  clearTimeout(waiting);
  if (res.loading.length) waiting = setTimeout(() => load(true), 4000);   // sites appear as the server reads them
  const chips = $("#activeChips"); chips.innerHTML = "";
  const add = (name, set) => {
    const c = document.createElement("button"); c.className = "chip"; c.style.setProperty("--h", hue(name));
    c.innerHTML = `${esc(name)}<svg><use href="#i-x"/></svg>`; c.setAttribute("aria-label", "Remove " + name);
    c.onclick = () => { set.delete(name); load(true); }; chips.appendChild(c);
  };
  state.types.forEach((n) => add(n, state.types));
  state.locs.forEach((n) => add(n, state.locs));
  state.sites.forEach((n) => add(n, state.sites));
  $("#emptyHint").textContent = state.q ? `Nothing found for “${state.q}”. Try fewer words.` : "Try clearing a filter.";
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
  state.job = null;                       // so a key press while loading cannot rate the job you just left
  history.replaceState(null, "", "#" + encodeURIComponent(id));
  document.querySelectorAll(".row").forEach((r) => r.setAttribute("aria-selected", r.dataset.id === id));
  if (scroll) document.querySelector(`.row[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "nearest" });
  const res = await fetch("/api/job?id=" + encodeURIComponent(id));
  if (!res.ok) { if (state.round && state.selected === id) setTimeout(() => step(1)); return; }   // closed since it was listed
  const j = await res.json();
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
      <div class="tags">${[...(j.types && j.types.length ? j.types : [j.type]), j.sector].filter(Boolean).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}${(j.desc_tags || []).map((t) => `<span class="tag desc">${esc(t)}</span>`).join("")}</div>
      <div class="rate-box" id="rateBox"></div>
      <div class="cta">${j.apply_url ? `<a class="btn primary" href="${esc(j.apply_url)}" target="_blank" rel="noopener">Apply on the employer's site<svg><use href="#i-out"/></svg></a>` : ""}${j.url ? `<a class="btn${j.apply_url ? "" : " primary"}" href="${esc(j.url)}" target="_blank" rel="noopener">View on ${esc(j.site)}<svg><use href="#i-out"/></svg></a>` : ""}<div class="apply-group"><a class="btn apply-open" href="http://${location.hostname}:7513/job?key=${encodeURIComponent(j.desk_key)}" target="_blank" rel="noopener">Open apply page</a><form class="apply-form" method="post" action="http://${location.hostname}:7513/fill" target="_blank"><input type="hidden" name="key" value="${esc(j.desk_key)}"><button class="btn apply-desk" type="submit">Start applying</button></form></div></div>
    </div>
    <dl class="facts" style="margin:0">
      ${fact("pin", "Location", j.location)}${fact("clock", "Closes", closes)}
      <div class="fact"><dt>Salary</dt><dd class="${j.salary ? "" : "none"}">${j.salary ? esc(j.salary) : "Not listed"}</dd></div>
      <div class="fact"><dt>Posted</dt><dd class="${j.posted ? "" : "none"}">${j.posted ? fmt(j.posted, true) : j.first_seen ? "Not shown by the site (first seen " + fmt(j.first_seen, true) + ")" : "Not listed"}</dd></div>
      ${j.terms.length ? `<div class="fact"><dt>${esc(j.site)} calls it</dt><dd>${esc(j.terms.join(", "))}</dd></div>` : ""}
      ${j.contract ? `<div class="fact"><dt>Contract</dt><dd>${esc(j.contract)}</dd></div>` : ""}
      ${j.commences ? `<div class="fact"><dt>Expected start</dt><dd>${esc(j.commences)}</dd></div>` : ""}
    </dl>
    ${j.gone_note ? `<div class="nodesc"><b>${esc(j.gone_note)}</b>${j.last_seen ? " Last seen " + fmt(j.last_seen, true) + "." : ""}</div>` : ""}
    ${j.description ? `<div class="desc">${describe(j.description)}</div>` : `<div class="nodesc"><b>No description saved for this job yet.</b> Open it on ${esc(j.site)} to read it.</div>`}`;
  $("#detailEmpty").hidden = true; body.hidden = false;
  body.style.animation = "none"; void body.offsetWidth; body.style.animation = "";
  body.scrollTop = 0;
  document.body.classList.add("detail-open");
  $("#back").onclick = () => document.body.classList.remove("detail-open");
  state.job = j;
  renderRateBox();
}

/* ---------- rating: Love / Like / Okay / No, and why. Saved to user_data/user.sqlite ---------- */
const LABELS = { love: "Love", like: "Like", okay: "Okay", no: "No" };
const REASONS = [["place", "Place"], ["role", "Role"], ["industry", "Industry"], ["company", "Company"], ["level", "Level"], ["pay", "Pay"], ["just", "Just this job"]];
const isLiked = (label) => label === "love" || label === "like";
let saving = Promise.resolve();                       // taps are saved one after another, in order

function renderRateBox(error) {
  const j = state.job, box = $("#rateBox"), r = state.round;
  if (!box || !j || j.match == null) return;          // no Match = learning is not running
  const btn = (k, key) => `<button class="rbtn ${k}" data-r="${k}" aria-pressed="${j.rating === k}">${LABELS[k]}${r ? ` <kbd>${key}</kbd>` : ""}</button>`;
  let html = r ? `<div class="round"><b>Job ${r.i + 1} of ${r.jobs.length}</b>${r.i ? `<button class="btn small" data-act="back">Previous</button>` : ""}<button class="btn small" data-act="stop">Stop rating</button></div>` : "";
  html += `<div class="rate-row"><span>How do you feel about this job?</span>${btn("love", "L")}${btn("like", "K")}${btn("okay", "O")}${btn("no", "N")}</div>`;
  if (j.rating) {
    const liked = isLiked(j.rating);
    const chips = REASONS.map(([k, name], n) => liked && k !== "level" ? "" : `<button class="rchip" data-why="${k}" aria-pressed="${j.reasons.includes(k)}">${liked ? "Wrong level for me" : name}${r ? ` <kbd>${n + 1}</kbd>` : ""}</button>`).join("");
    html += `<div class="why-row" role="group" aria-label="Why"><span>${liked ? "But? (optional)" : "Why? (optional)"}</span>${chips}</div>`;
  }
  // while rating a round the Match number stays hidden, so it cannot sway your answer
  if (r) html += `<div class="round"><button class="btn primary" data-act="next">${j.rating ? "Next" : "Skip"} <kbd>Enter</kbd></button></div>`;
  else html += `<div class="match-line"><b>Match ${j.match}</b>${j.why.length ? j.why.map(([name, p]) => `<span>${p > 0 ? "+" : ""}${p} ${esc(name)}</span>`).join("") : "<span>Nothing learned about this job yet</span>"}</div>`;
  if (error) html += `<div class="save-err" role="alert">Not saved. Check the Jobs page is still running, then tap again.</div>`;
  box.innerHTML = html;
  box.querySelectorAll("[data-r]").forEach((b) => { b.onclick = () => tapRating(b.dataset.r); });
  box.querySelectorAll("[data-why]").forEach((b) => { b.onclick = () => tapReason(b.dataset.why); });
  box.querySelectorAll("[data-act]").forEach((b) => { b.onclick = () => ({ back: () => step(-1), next: () => step(1), stop: endRound })[b.dataset.act](); });
}

function refreshRow(j) {
  const i = state.rows.findIndex((r) => r.id === j.id);
  if (i < 0) return;
  Object.assign(state.rows[i], { rating: j.rating, reasons: j.reasons, match: j.match });
  const old = document.querySelector(`.row[data-id="${CSS.escape(j.id)}"]`);
  if (!old) return;
  const li = rowEl(state.rows[i], 0, trialFor(i));
  li.classList.remove("in");
  old.replaceWith(li);
}

function save(label, reasons) {
  const j = state.job;
  j.rating = label; j.reasons = reasons;
  if (state.round) label ? state.round.rated.add(j.id) : state.round.rated.delete(j.id);
  renderRateBox();
  saving = saving.then(async () => {
    const res = await fetch("/api/rate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: j.id, label, reasons }) });
    if (!res.ok) throw new Error(res.status);
    const again = await fetch("/api/job?id=" + encodeURIComponent(j.id));   // it has relearned: fetch the new number
    if (again.ok) { const fresh = await again.json(); j.match = fresh.match; j.why = fresh.why; }
    refreshRow(j);
    if (state.job === j) renderRateBox();
  }).catch(() => { if (state.job === j) renderRateBox(true); });
}

function tapRating(label) {
  if (!state.job) return;
  const next = state.job.rating === label ? "" : label;          // pressing the same answer again clears it
  save(next, []);
}
function tapReason(k) {
  const j = state.job;
  if (!j || !j.rating || (isLiked(j.rating) && k !== "level")) return;
  const reasons = j.reasons.includes(k) ? j.reasons.filter((x) => x !== k)
    : k === "just" ? ["just"] : j.reasons.filter((x) => x !== "just").concat(k);
  save(j.rating, reasons);
}

/* ---------- Rate 25: one job at a time, following the filters ---------- */
async function startRound() {
  const button = $("#rateToggle");
  const res = await (await fetch("/api/queue?" + params(0))).json();
  if (!res.jobs.length) {
    button.textContent = "Nothing to rate yet";
    setTimeout(() => { button.textContent = "Rate 25"; }, 2500);
    return;
  }
  state.round = { jobs: res.jobs, i: 0, rated: new Set(), moving: false };
  document.body.classList.add("rating");
  select(res.jobs[0].id);
}
async function step(by) {
  const r = state.round;
  if (!r || r.moving || r.i + by < 0) return;
  r.moving = true;
  await saving;
  if (state.round === r) {
    if (r.i + by >= r.jobs.length) roundDone();
    else { r.i += by; await select(r.jobs[r.i].id); }
  }
  r.moving = false;
}
function roundDone() {
  const r = state.round;
  state.job = null; state.selected = null;
  $("#detailBody").innerHTML = `<div class="detail-empty"><h3>Round done</h3><p>${r.rated.size} of ${r.jobs.length} rated.</p><div class="cta"><button class="btn primary" id="again">Rate 25 more</button><button class="btn" id="done">Back to all jobs</button></div></div>`;
  $("#again").onclick = startRound;
  $("#done").onclick = endRound;
}
async function endRound() {
  await saving;
  state.round = null; state.job = null; state.selected = null;
  document.body.classList.remove("rating", "detail-open");
  $("#detailBody").hidden = true; $("#detailEmpty").hidden = false;
  history.replaceState(null, "", location.pathname);
  load(true);
}

/* ---------- what it learned ---------- */
const KINDS = { word: "title word", company: "company", industry: "industry", type: "job type", senior: "level", town: "town", area: "area" };
let forgot = false;
async function renderLearned() {
  const L = await (await fetch("/api/learned")).json();
  const body = $("#learnedBody");
  if (!L.on) { body.innerHTML = "<p>Still loading. Try again in a minute.</p>"; return; }
  const line = (x, off) => `<li><span class="nm">${esc(x.name.replace(/ \((industry|area)\)$/, ""))}<small>${KINDS[x.kind] || ""}${off ? "" : ` · ${x.ratings} ratings`}</small></span>${off ? "" : `<b class="pts ${x.points > 0 ? "up" : "down"}">${x.points > 0 ? "+" : ""}${x.points}</b>`}<button class="btn small" data-key="${esc(x.key)}" data-on="${off ? "" : "1"}">${off ? "Bring back" : "Forget"}</button></li>`;
  const list = (title, rows, off) => `<h3>${title}</h3>${rows.length ? `<ul class="learned-list">${rows.map((x) => line(x, off)).join("")}</ul>` : "<p class=\"muted\">Nothing yet.</p>"}`;
  body.innerHTML = `<p>From ${L.ratings.love} Love, ${L.ratings.like} Like, ${L.ratings.okay} Okay and ${L.ratings.no} No. Every job starts at 50. A detail counts after 3 ratings.</p>
    ${list("Pushes jobs up", L.up)}${list("Pushes jobs down", L.down)}${L.forgotten.length ? list("Forgotten", L.forgotten, true) : ""}`;
  body.querySelectorAll("[data-key]").forEach((b) => {
    b.onclick = async () => {
      await fetch("/api/forget", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ feature: b.dataset.key, on: !!b.dataset.on }) });
      forgot = true;
      renderLearned();
    };
  });
}
function closeLearned() {
  $("#learned").hidden = true;
  $("#learnedOpen").focus();
  if (forgot) { forgot = false; load(true); if (state.selected) select(state.selected); }
}
$("#rateToggle").onclick = startRound;
$("#learnedOpen").onclick = () => { $("#learned").hidden = false; $("#learnedClose").focus(); renderLearned(); };
$("#learnedClose").onclick = closeLearned;
$("#learned").onclick = (e) => { if (e.target.id === "learned") closeLearned(); };

/* ---------- controls ---------- */
let t;
$("#q").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { state.q = e.target.value.trim(); load(true); }, 180); });
$("#ukOnly").onchange = (e) => { state.uk = e.target.checked; load(true); };
$("#sort").onchange = (e) => { state.sort = e.target.value; load(true); };
$("#minScore").onchange = (e) => { state.minScore = Number(e.target.value); load(true); };
$("#resetAll").onclick = () => { state.q = ""; $("#q").value = ""; state.sectors.clear(); state.types.clear(); state.locs.clear(); state.sites.clear(); load(true); };
$("#railOpen").onclick = () => document.body.classList.add("rail-open");
$("#railClose").onclick = $("#scrim").onclick = () => document.body.classList.remove("rail-open");

document.addEventListener("keydown", (e) => {
  const typing = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
  if (e.key === "/" && !typing) { e.preventDefault(); $("#q").focus(); $("#q").select(); return; }
  if (!$("#learned").hidden) { if (e.key === "Escape") closeLearned(); return; }
  if (state.round) {                       // rating keys only work while rating a round, so nothing is rated by accident
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const label = { l: "love", k: "like", o: "okay", n: "no" }[e.key.toLowerCase()];
    if (label) tapRating(label);
    else if (e.key >= "1" && e.key <= "7" && e.key.length === 1) tapReason(REASONS[e.key - 1][0]);
    else if (e.key === "Enter" && !document.activeElement.closest("button, a")) { e.preventDefault(); step(1); }
    else if (e.key === "Escape") endRound();
    return;
  }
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

// sidebar width: drag its right edge
{
  const rail = document.getElementById("rail");
  const grip = rail.appendChild(document.createElement("div"));
  grip.className = "rail-resize"; grip.title = "Drag to resize";
  grip.addEventListener("pointerdown", e => { e.preventDefault(); grip.setPointerCapture(e.pointerId); });
  grip.addEventListener("pointermove", e => {
    if (grip.hasPointerCapture(e.pointerId))
      rail.style.setProperty("--rail-w", Math.min(Math.max(e.clientX, 180), 600) + "px");
  });
}

// toggle between the new locked sidebar (default) and the old draggable one
{
  const b = document.getElementById("filterbar").appendChild(document.createElement("button"));
  b.className = "fbtn side-toggle";
  const show = old => { document.body.classList.toggle("old-rail", old); b.textContent = "Sidebar: " + (old ? "old" : "new"); };
  show(localStorage.getItem("oldRail") === "1");
  b.onclick = () => { const old = !document.body.classList.contains("old-rail"); localStorage.setItem("oldRail", old ? "1" : "0"); show(old); };
}

/* ---------- narrowing (CV lab) ---------- */
state.narrow = { unpaid: true, collapse: true };
const narrowSet = (k, v) => { state.narrow[k] = v; load(true); };
$("#fieldSel").onchange = (e) => narrowSet("field", e.target.value);
$("#nLondon").onchange = (e) => narrowSet("london", e.target.checked);
$("#nRemote").onchange = (e) => narrowSet("remote", e.target.checked);
$("#nUnpaid").onchange = (e) => narrowSet("unpaid", e.target.checked);
$("#nAdvert").onchange = (e) => narrowSet("advert", e.target.checked);
$("#nApplied").onchange = (e) => narrowSet("applied", e.target.checked);
$("#nCollapse").onchange = (e) => narrowSet("collapse", e.target.checked);
