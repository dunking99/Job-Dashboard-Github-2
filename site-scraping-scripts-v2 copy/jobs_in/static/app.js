"use strict";
// Jobs In: one screen for every job site. It only talks to its own server (same origin).
const $ = (s, el) => (el || document).querySelector(s);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const num = n => (n == null ? "–" : Number(n).toLocaleString("en-GB"));
const plural = (n, one, many) => n + " " + (n === 1 ? one : many);

let S = null, skew = 0, openKey = null, openerEl = null, detail = null, pollTimer = null, lastStates = {};
const selected = new Set();
const logState = {run: null, since: 0, key: null, source: ""};
let renderedRows = "", reportSite = null, hidden = false;

async function api(path, body) {
  const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  let data = null;
  try { data = await r.json(); } catch (e) { /* not json */ }
  if (!r.ok) throw Object.assign(new Error((data && data.error) || r.statusText), {status: r.status});
  return data;
}

// ---------------------------------------------------------------- small helpers
function ago(ts) {
  if (!ts) return "never";
  const s = Math.max(0, Date.now() / 1000 + skew - ts);
  if (s < 90) return "just now";
  if (s < 5400) return Math.round(s / 60) + " min ago";
  if (s < 129600) return Math.round(s / 3600) + " h ago";
  const d = Math.floor(s / 86400);
  return d < 60 ? d + " days ago" : Math.floor(d / 7) + " weeks ago";
}
function when(ts) {
  if (!ts) return "–";
  return new Date(ts * 1000).toLocaleString("en-GB", {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"});
}
function dateOnly(s) {
  if (!s) return "";
  const d = new Date(s + "T12:00:00");
  return isNaN(d) ? s : d.toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric"});
}
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast.h);
  toast.h = setTimeout(() => t.classList.remove("show"), 4200);
}
function announce(msg) { $("#live").textContent = msg; }
function pill(state, label) { return `<span class="pill ${esc(state)}"><i></i>${esc(label)}</span>`; }

// ---------------------------------------------------------------- the sites table
function primary(r) {
  const k = esc(r.key), name = esc(r.label);
  const b = (act, text, cls) => `<button type="button" class="btn small ${cls || ""}" data-act="${act}" data-key="${k}" aria-label="${esc(text)} ${name}">${esc(text)}</button>`;
  switch (r.state) {
    case "updating": return b("pause", "Pause");
    case "waiting": return b("open", "What to do", "warn");
    case "stopping": return `<button type="button" class="btn small" disabled>Pausing…</button>`;
    case "queued": return b("pause", "Call off");
    case "paused": return b("resume", "Resume", "primary");
    case "failed": case "blocked": case "cut_off": return b("resume", "Try again");
    case "finder_down": return b("startfinder", "Start finder") + b("update", "Update…");
    case "check_only": return "";
    default: return b("update", "Update…");
  }
}

function stateCell(r) {
  let h = pill(r.state, r.state_label), run = r.run, le = r.last_end;
  if (run) {
    const m = /^(\d+) of (\d+)$/.exec(run.progress || "");
    if (m && r.state === "updating") h += `<progress max="${+m[2]}" value="${+m[1]}" aria-label="Progress"></progress>`;
    const bits = [];
    if (run.progress) bits.push(esc(run.progress));
    if (run.status !== "queued") bits.push(`${run.new} new`, `${run.refreshed} refreshed`);
    h += `<div class="prog">${bits.join(" · ") || (run.status === "queued" ? "Waiting its turn" : "Starting…")}</div>`;
    if (run.waiting) h += `<div class="prog"><b>Please ${esc(run.waiting)}.</b></div>`;
    if (run.trigger === "external") h += `<div class="prog">Started on the finder's own page</div>`;
  } else if (le) {
    h += `<div class="prog">${esc(le.label)} ${esc(le.when)}${le.detail ? " · " + esc(le.detail) : ""}</div>`;
  }
  return h;
}

function rowHtml(r) {
  const top = r.issues[0], lvl = top ? top.level : "ok";
  const attn = r.attention >= 100;
  const cls = ["site", attn ? "attn" : "", lvl === "warning" ? "warn" : "", r.state === "waiting" ? "waiting" : ""].join(" ");
  const can = r.kind === "finder";
  const tags = [];
  if (r.needs) tags.push(`<span class="tag-chip me" title="${esc(r.needs_why)}">Needs you: ${esc({chrome: "a browser window", script: "a pasted script", check: "a human check"}[r.needs] || "you")}</span>`);
  if (r.kind === "check-only") tags.push(`<span class="tag-chip">Check only</span>`);
  if (r.settings.on_hold) tags.push(`<span class="tag-chip">On hold</span>`);
  if (r.due && r.state === "idle") tags.push(`<span class="tag-chip">Due</span>`);
  const why = attn && top
    ? `<p class="why ${esc(lvl)}">${esc(r.why)}</p><p class="why next" title="${esc(top.action)}">Next: ${esc(top.action)}</p>`
    : `<p class="why ${top ? "" : "ok"}">${top && top.level !== "note" ? esc(r.why) : (top ? esc(top.short) : "Nothing needs doing.")}</p>`;
  const miss = r.missing ? ` <span class="miss">${esc(num(r.missing))} missing</span>` : "";
  let full = "No full run recorded";
  if (r.full && (r.full.date || r.full.site_total != null)) full = `Full run ${esc(r.full.date ? dateOnly(r.full.date) : "(date unknown)")}: site had ${esc(num(r.full.site_total))}${miss}`;
  else if (!r.records_site_total && can) full = "This finder does not record the site's count";
  const newest = r.newest ? dateOnly(r.newest) : (r.stored_disk ? "Not recorded" : "–");
  return `<tr class="${cls}" data-key="${esc(r.key)}">
    <td class="c-tick">${can ? `<input type="checkbox" data-tick="${esc(r.key)}" aria-label="Tick ${esc(r.label)}"${selected.has(r.key) ? " checked" : ""}>` : ""}</td>
    <th scope="row" class="c-site" style="font-weight:inherit;text-align:left"><button type="button" class="name" data-act="open" data-key="${esc(r.key)}">${esc(r.label)}</button>${why}<div class="tags">${tags.join("")}</div></th>
    <td class="c-jobs"><span class="num">${num(r.open)}</span><span class="line2">${r.stored != null ? "of " + num(r.stored) + " stored" : "no data"}${r.live ? "" : (can && r.stored != null ? " (from file)" : "")}</span></td>
    <td class="c-upd">${r.updated ? "Updated " + esc(ago(r.updated)) : "No data yet"}<span class="line2">${full}</span></td>
    <td class="c-new">${esc(newest)}</td>
    <td class="c-state">${stateCell(r)}</td>
    <td class="c-act"><div class="acts">${primary(r)}<button type="button" class="btn small quiet" data-act="open" data-key="${esc(r.key)}" aria-label="Details for ${esc(r.label)}">Details</button></div></td></tr>`;
}

function onlyRowHtml(r) {
  const top = r.issues.find(i => i.code !== "check_only");
  return `<tr class="site" data-key="${esc(r.key)}"><th scope="row" class="c-site" style="font-weight:inherit;text-align:left"><button type="button" class="name" data-act="open" data-key="${esc(r.key)}">${esc(r.label)}</button></th>
    <td class="c-jobs"><span class="num">${num(r.stored)}</span></td><td class="c-upd">${r.updated ? esc(ago(r.updated)) : "No file"}</td>
    <td class="c-new">${esc(r.newest ? dateOnly(r.newest) : "–")}</td><td><span class="why ${top ? top.level === "problem" ? "problem" : "" : "ok"}">${esc(top ? top.short : "Looks fine")}</span></td>
    <td><button type="button" class="btn small quiet" data-act="open" data-key="${esc(r.key)}" aria-label="Details for ${esc(r.label)}">Details</button></td></tr>`;
}

function renderRows() {
  const fin = S.sites.filter(r => r.kind === "finder" || r.attention >= 100);
  const attn = fin.filter(r => r.attention >= 100), fine = fin.filter(r => r.attention < 100);
  const only = S.sites.filter(r => r.kind !== "finder" && r.attention < 100);
  const g = (t, n) => n ? `<tr class="group"><th colspan="7" scope="colgroup">${esc(t)} (${n})</th></tr>` : "";
  const a = g("Needs attention", attn.length) + attn.map(rowHtml).join("");
  const f = g(attn.length ? "Everything else" : "All sites", fine.length) + fine.map(rowHtml).join("");
  const o = only.map(onlyRowHtml).join("");
  const sig = a + "¦" + f + "¦" + o;
  if (sig === renderedRows) return;
  renderedRows = sig;
  const active = document.activeElement;
  const keep = active && active.dataset ? [active.dataset.act, active.dataset.key, active.dataset.tick] : null;
  $("#rows-attention").innerHTML = a;
  $("#rows-fine").innerHTML = f;
  $("#rows-only").innerHTML = o;
  $("#only-count").textContent = "(" + only.length + ")";
  if (keep && keep[0] || keep && keep[2]) {
    const sel = keep[2] ? `[data-tick="${keep[2]}"]` : `[data-act="${keep[0]}"][data-key="${keep[1]}"]`;
    const again = document.querySelector("#site-table " + sel) || document.querySelector("#only-table " + sel);
    if (again && document.activeElement === document.body) again.focus();
  }
  const ids = fin.filter(r => r.kind === "finder").map(r => r.key);
  const all = $("#tick-all");
  all.checked = ids.length > 0 && ids.every(k => selected.has(k));
}

function renderHeadline() {
  const s = S.summary, bits = [];
  const attn = S.sites.filter(r => r.attention >= 100).length;
  if (s.waiting) bits.push(`<strong class="wait">${plural(s.waiting, "site is", "sites are")} waiting for you</strong>`);
  if (s.failed) bits.push(`<strong class="hot">${plural(s.failed, "update", "updates")} failed or blocked</strong>`);
  const other = attn - s.waiting - s.failed;
  if (other > 0) bits.push(`${plural(other, "other site has", "other sites have")} something to look at`);
  if (s.updating) bits.push(`${s.updating} updating now`);
  if (s.queued) bits.push(`${s.queued} queued`);
  if (s.paused) bits.push(`${s.paused} paused`);
  if (s.due) bits.push(`${s.due} due for an update`);
  const lead = (s.waiting || s.failed || other > 0) ? "" : "<strong>All clear.</strong> ";
  $("#headline").innerHTML = lead + (bits.length ? bits.join(" · ") + "." : "Nothing needs you, nothing is due.");
  const due = $("#btn-due");
  due.textContent = s.due ? `Update what is due (${s.due})` : "Update what is due";
  due.disabled = !s.due;
  const t = $("#btn-ticked");
  t.textContent = selected.size ? `Update ticked sites (${selected.size})` : "Update ticked sites";
  t.disabled = !selected.size;
  const pa = $("#btn-pause"), held = S.queue.held;
  pa.textContent = held ? "Resume everything" : "Pause everything";
  pa.disabled = !held && !(s.updating || s.queued);
  const n = $("#notice");
  if (held) {
    n.hidden = false;
    const why = S.queue.after_restart ? `Jobs In was restarted while ${plural(S.queue.after_restart, "update was", "updates were")} still queued. They are waiting for your say-so.`
      : "The queue is paused: nothing new will start.";
    n.innerHTML = `<span><strong>${esc(why)}</strong> ${S.queue.waiting} waiting.</span><button type="button" class="btn small" data-act="resume-all">Resume everything</button>`;
  } else n.hidden = true;
  $("#parallel").value = String(S.queue.max_parallel);
  const age = S.facts_age;
  $("#freshness").textContent = age == null ? "" : `Counts checked ${age < 15 ? "just now" : Math.round(age) + " s ago"}. Nothing here contacts a job site.`;
}

function noticeChanges() {
  const out = [];
  for (const r of S.sites) {
    const old = lastStates[r.key];
    if (old && old !== r.state) {
      if (r.state === "waiting") out.push(`${r.label} is waiting for you.`);
      else if (["failed", "blocked", "cut_off"].includes(r.state)) out.push(`${r.label}: ${r.state_label.toLowerCase()}.`);
      else if (["updating", "stopping"].includes(old) && r.state === "idle") out.push(`${r.label} finished updating.`);
      else if (r.state === "paused") out.push(`${r.label} paused.`);
    }
    lastStates[r.key] = r.state;
  }
  if (out.length) announce(out.join(" "));
}

// ---------------------------------------------------------------- plan dialog ("what will happen")
async function openPlan(mode, keys, options) {
  let plan;
  try { plan = await api("/api/plan", {mode, sites: keys, options: options || {}}); } catch (e) { return toast("Could not work that out: " + e.message); }
  const dlg = $("#plan");
  const li = (i, extra) => `<li><strong>${esc(i.label)}</strong> <span class="why2">${esc(i.summary || "")}</span>${i.note ? `<div class="why2">${esc(i.note)}</div>` : ""}${extra || ""}</li>`;
  const auto = plan.auto.map(i => li(i, (i.finder_up ? "" : `<div class="why2">Its finder is not running; I will try to start it first.</div>`) + (i.note_auto ? `<div class="why2">${esc(i.note_auto)}</div>` : ""))).join("");
  const needs = plan.needs_me.map(i => `<li class="me"><label class="check"><input type="checkbox" data-needs="${esc(i.key)}"><span><strong>${esc(i.label)}</strong> <span class="why2">${esc(i.summary)}</span>
      <div class="why2">${esc(i.why)}</div><div class="why2"><b>What you do:</b> ${esc(i.do)}</div></span></label></li>`).join("");
  const skipped = plan.skipped.map(i => `<li><strong>${esc(i.label || i.key)}</strong> <span class="why2">${esc(i.reason)}</span></li>`).join("");
  const title = {resume: "Pick up where it stopped", due: "Update what is due", site: "Update", selected: "Update the ticked sites"}[mode] || "Update";
  dlg.innerHTML = `<div class="dlg"><h2 id="plan-title">${esc(title)}</h2>
    <p class="muted">Here is what will happen. Up to ${plan.max_parallel} run at the same time and the rest wait their turn. If one fails, the others carry on.</p>
    ${plan.queue_held ? `<p class="notice">The queue is paused, so these will wait until you press Resume everything.</p>` : ""}
    ${plan.auto.length ? `<h3>Runs by itself (${plan.auto.length})</h3><ul>${auto}</ul>` : ""}
    ${plan.needs_me.length ? `<h3>Needs you (${plan.needs_me.length}): tick the ones you are ready for now</h3><ul>${needs}</ul><p class="small">Ones you leave unticked do not start. Only one of these runs at a time.</p>` : ""}
    ${plan.skipped.length ? `<h3>Left out (${plan.skipped.length})</h3><ul>${skipped}</ul>` : ""}
    ${!plan.auto.length && !plan.needs_me.length ? `<p><strong>Nothing to start.</strong></p>` : ""}</div>
    <div class="dlg-foot"><button type="button" class="btn" data-plan="cancel">Cancel</button><button type="button" class="btn primary" data-plan="go" id="plan-go"></button></div>`;
  const count = () => plan.auto.length + dlg.querySelectorAll("[data-needs]:checked").length;
  const sync = () => { const n = count(); const g = $("#plan-go"); g.disabled = n === 0; g.textContent = n ? `Start ${plural(n, "site", "sites")}` : "Nothing to start"; };
  dlg.onchange = sync;
  dlg.onclick = async ev => {
    const act = ev.target.dataset && ev.target.dataset.plan;
    if (act === "cancel") return dlg.close();
    if (act === "go") {
      const confirm = [...dlg.querySelectorAll("[data-needs]:checked")].map(x => x.dataset.needs);
      ev.target.disabled = true;
      try {
        const res = await api("/api/queue", {mode, sites: keys, options: options || {}, confirm_needs: confirm});
        dlg.close();
        selected.clear();
        toast(res.queued.length ? `Queued ${plural(res.queued.length, "site", "sites")}.` + (res.queue_held ? " The queue is paused, so they wait." : "") : "Nothing was queued.");
        poll(true);
      } catch (e) { toast("Could not start: " + e.message); ev.target.disabled = false; }
    }
  };
  dlg.showModal();
  sync();
  const first = dlg.querySelector("[data-needs]") || $("#plan-go");
  if (first && !first.disabled) first.focus();
}

// ---------------------------------------------------------------- health report dialog
async function openReport(key) {
  let rep;
  try { rep = await api("/api/health?fresh=1" + (key ? "&site=" + encodeURIComponent(key) : "")); } catch (e) { return toast("Health check failed: " + e.message); }
  const c = rep.counts, dlg = $("#report");
  const items = rep.sites.filter(s => s.worst !== "ok" && s.worst !== "note").map(s => `<h3>${esc(s.label)}</h3>` + s.issues.filter(i => i.level !== "note").map(i =>
    `<div class="issue ${esc(i.level)}"><span class="lvl">${esc(i.level === "problem" ? "Problem" : "Warning")}</span><p>${esc(i.text)}</p><p class="next"><b>Next:</b> ${esc(i.action)}</p></div>`).join("")).join("");
  dlg.innerHTML = `<div class="dlg"><h2 id="report-title">${key ? "Health check" : "Health check of every site"}</h2>
    <p class="muted">Looked at just now using only the files on this computer and the local finders. No job site was contacted.</p>
    <p><strong>${c.problem}</strong> with problems · <strong>${c.warning}</strong> with warnings · <strong>${c.note + c.ok}</strong> fine or just worth knowing.</p>
    ${items || `<p class="good">Nothing is wrong that I can see.</p>`}</div>
    <div class="dlg-foot"><button type="button" class="btn primary" onclick="this.closest('dialog').close()">Close</button></div>`;
  dlg.showModal();
  poll(true);
}

// ---------------------------------------------------------------- the details drawer
const RESUME_WORDS = {yes: "Safe to pause and resume", partly: "Resume repeats part of the work", no: "Resume starts over", unknown: "Resume not checked"};

async function openDrawer(key, opener) {
  openKey = key;
  openerEl = opener || document.activeElement;
  logState.run = null; logState.since = 0; logState.key = key;
  $("#drawer").hidden = false;
  $("#drawer-title").textContent = "Loading…";
  $("#drawer-body").innerHTML = "";
  await refreshDrawer(true);
  $("#drawer").focus();
}

function closeDrawer() {
  $("#drawer").hidden = true;
  openKey = null;
  if (openerEl && document.contains(openerEl)) openerEl.focus();
}

function fieldHtml(f, choices) {
  const id = "f-" + f.name, help = f.help ? `<span class="help">${esc(f.help)}</span>` : "";
  if (f.type === "checkbox") return `<div class="fld"><label class="check"><input type="checkbox" id="${id}" name="${f.name}"${f.default ? " checked" : ""}> <span>${esc(f.label)}</span></label></div>`;
  if (f.type === "select") return `<div class="fld"><label for="${id}">${esc(f.label)}</label><select id="${id}" name="${f.name}">${f.choices.map(c => `<option value="${esc(c[0])}"${c[0] === f.default ? " selected" : ""}>${esc(c[1])}</option>`).join("")}</select></div>`;
  if (f.type === "types") {
    const list = choices.types || [];
    return `<div class="fld" role="group" aria-labelledby="${id}-l"><span class="lab" id="${id}-l">${esc(f.label)}</span>${list.length ? `<div class="types">${list.map(t => `<label><input type="checkbox" name="types" value="${esc(t)}"> ${esc(t)}</label>`).join("")}</div>` : `<span class="help">The finder must be running to list these.</span>`}${help}</div>`;
  }
  const t = f.type === "number" ? "number" : "text";
  return `<div class="fld"><label for="${id}">${esc(f.label)}</label><input type="${t}" id="${id}" name="${f.name}" value="${esc(f.default)}"${f.type === "number" ? ` min="${f.min == null ? 0 : f.min}" max="${f.max == null ? 100000 : f.max}" step="${f.step || 1}"` : ""}>${help}</div>`;
}

function collectOptions() {
  const out = {}, form = $("#optform");
  if (!form) return out;
  for (const el of form.elements) {
    if (!el.name || el.name === "types") continue;
    if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.value !== "") out[el.name] = el.value;
  }
  const types = [...form.querySelectorAll('input[name="types"]:checked')].map(x => x.value);
  if (form.querySelector('input[name="types"]')) out.types = types;
  return out;
}

function issuesHtml(site) {
  if (!site.issues.length) return `<p class="good">Nothing is wrong that I can see.</p>`;
  return site.issues.map(i => {
    let btn = "";
    if (i.code === "finder_down") btn = `<button type="button" class="btn small" data-act="startfinder" data-key="${esc(site.key)}">Start finder</button>`;
    if (["paused", "interrupted", "last_failed", "partial"].includes(i.code)) btn = `<button type="button" class="btn small" data-act="resume" data-key="${esc(site.key)}">${i.code === "paused" ? "Resume" : "Try again"}</button>`;
    if (i.code === "waiting_me" && site.script) btn = `<button type="button" class="btn small warn" data-act="script" data-key="${esc(site.key)}">Get the script</button>`;
    if (["due", "never_completed", "long_gap", "incomplete", "no_description", "db_empty", "db_missing", "db_zero"].includes(i.code) && site.kind === "finder" && !site.run && !btn) btn = `<button type="button" class="btn small" data-act="update" data-key="${esc(site.key)}">Update…</button>`;
    return `<div class="issue ${esc(i.level)}"><span class="lvl">${{problem: "Problem", warning: "Warning", note: "Good to know"}[i.level]}</span><p>${esc(i.text)}</p><p class="next"><b>Next:</b> ${esc(i.action)}</p>${btn}</div>`;
  }).join("");
}

function factsHtml(d) {
  const s = d.site, db = d.db, b = d.backups;
  const row = (k, v) => `<dt>${esc(k)}</dt><dd>${v}</dd>`;
  return `<dl class="facts">
    ${row("Open / stored", `${num(s.open)} / ${num(s.stored)} ${s.live ? "(from the finder)" : "(from the file)"}`)}
    ${row("Last full run", s.full ? `${esc(dateOnly(s.full.date) || "date unknown")}, the site had ${num(s.full.site_total)}${s.missing ? `, <span class="miss">${num(s.missing)} missing</span>` : ""}` : "none recorded")}
    ${row("Newest job added", s.newest ? esc(dateOnly(s.newest)) : "not recorded" + (s.null_first_seen ? ` (${num(s.null_first_seen)} jobs have no first-seen date)` : ""))}
    ${row("Without description", db.state === "ok" && db.stored ? `${num(db.missing_description)} of ${num(db.stored)}` : "–")}
    ${row("Without closing date", db.state === "ok" && db.stored ? `${num(db.missing_closing)} of ${num(db.stored)}` : "–")}
    ${row("Without apply link", db.state === "ok" && db.stored ? `${num(db.missing_apply)} of ${num(db.stored)}` : "–")}
    ${row("Database file", `${esc(db.path)}<br>${esc(db.detail)}`)}
    ${row("Backups", b.count ? `${b.count} (newest ${esc(b.latest_name)})` : "none found")}
    ${s.kind === "finder" ? row("Finder", s.finder_up ? "running" : "not running") : ""}</dl>`;
}

function historyHtml(d) {
  if (!d.history.length) return `<p class="muted">No updates run from here yet. The finders forget their runs when they restart; this list does not.</p>`;
  return `<table class="hist"><thead><tr><th scope="col">Started</th><th scope="col">Ended</th><th scope="col">Result</th><th scope="col">New</th><th scope="col">Refreshed</th><th scope="col">Error</th><th scope="col"><span class="sr-only">Log</span></th></tr></thead><tbody>` +
    d.history.map(h => `<tr><td>${esc(when(h.started_at || h.queued_at))}${h.trigger !== "manual" ? `<span class="line2">${esc({bulk: "ticked sites", due: "what was due", resume: "resumed", external: "from the finder's page"}[h.trigger] || h.trigger)}</span>` : ""}</td><td>${h.ended_at ? esc(when(h.ended_at)) : "–"}</td>
      <td>${esc(h.status_label)}</td><td>${h.new}</td><td>${h.refreshed}</td><td class="err">${esc(h.error || "")}</td>
      <td><button type="button" class="btn small quiet" data-act="log" data-run="${h.id}">Log</button></td></tr>`).join("") + `</tbody></table>`;
}

function formHtml(d) {
  const s = d.site;
  if (s.kind !== "finder") return `<p class="muted">This source has no finder yet, so it cannot be updated from here. It can still be checked.</p>`;
  const fields = d.fields.map(f => fieldHtml(f, d.choices)).join("");
  return `<form class="opts" id="optform" autocomplete="off">${fields}<div class="row-btns"><button type="submit" class="btn primary">Review and start…</button></div></form>`;
}

function settingsHtml(s) {
  return `<div class="fld"><label for="every">Update about every <input type="number" id="every" min="0.5" max="365" step="0.5" value="${esc(s.settings.every_days)}" style="width:5em"> days (this is when it counts as due)</label>
    <div class="row-btns"><button type="button" class="btn small" data-act="save-days" data-key="${esc(s.key)}">Save</button></div></div>
    <div class="fld"><label class="check"><input type="checkbox" id="hold"${s.settings.on_hold ? " checked" : ""} data-act-change="hold"> <span>Put this site on hold: updates for several sites leave it out until you take it off hold.</span></label></div>`;
}

async function refreshDrawer(first) {
  if (!openKey) return;
  let d;
  try { d = await api("/api/sites/" + encodeURIComponent(openKey)); } catch (e) { return; }
  if (!openKey) return;
  detail = d;
  const s = d.site;
  $("#drawer-title").textContent = s.label;
  $("#drawer-state").innerHTML = pill(s.state, s.state_label) + ` <span class="small">${esc(s.run ? s.run.options_text : "")}</span>`;
  if (first) {
    $("#drawer-body").innerHTML = `
      <h3>What to know</h3><div id="d-issues"></div>
      <div id="d-needs"></div>
      <div id="d-script"></div>
      ${s.kind === "finder" ? `<h3>Update this site</h3>${formHtml(d)}
      <p class="small" style="margin-top:8px"><b>${esc(RESUME_WORDS[s.resume])}.</b> ${esc(s.resume_note)}</p>
      <h3>How often</h3>${settingsHtml(s)}` : `<h3>This source</h3>${formHtml(d)}`}
      <h3>Numbers and files</h3><div id="d-facts"></div>
      <h3>History of updates</h3><div id="d-history"></div>
      <h3>Log</h3><div class="logbar"><span id="log-source"></span><span class="row-btns"><button type="button" class="btn small quiet" data-act="log-live">Show the latest</button><button type="button" class="btn small quiet" data-act="check-site" data-key="${esc(s.key)}">Check this site now</button></span></div>
      <pre class="logbox" id="logbox" tabindex="0" aria-label="Log of the update" role="log"></pre>`;
    $("#optform") && $("#optform").addEventListener("submit", ev => { ev.preventDefault(); openPlan("site", [s.key], {[s.key]: collectOptions()}); });
    logState.since = 0;
  }
  $("#d-issues").innerHTML = issuesHtml(s);
  $("#d-needs").innerHTML = s.needs ? `<div class="box"><p><b>Needs you:</b> ${esc(s.needs_why)}</p><p><b>What you do:</b> ${esc(s.needs_do)}</p></div>` : (s.note_auto ? `<div class="box"><p>Runs by itself. ${esc(s.note_auto)}</p></div>` : "");
  $("#d-facts").innerHTML = factsHtml(d);
  $("#d-history").innerHTML = historyHtml(d);
  await loadLog();
}

async function loadLog() {
  if (!openKey) return;
  const box = $("#logbox");
  if (!box) return;
  const base = `/api/sites/${encodeURIComponent(openKey)}/log`;
  let r;
  try { r = await api(logState.run ? `${base}?run=${logState.run}` : `${base}?since=${logState.since}`); } catch (e) { return; }
  const nearEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  if (logState.run) {
    box.textContent = r.lines.join("\n");
  } else if (r.source !== logState.source || r.total < logState.since) {        // a different log than before: start again
    try { r = await api(`${base}?since=0`); } catch (e) { return; }
    box.textContent = r.lines.join("\n");
  } else if (r.lines.length) {
    box.textContent += (box.textContent ? "\n" : "") + r.lines.join("\n");
  }
  logState.source = r.source;
  logState.since = logState.run ? 0 : r.total;
  $("#log-source").textContent = (r.total ? `Showing ${r.source}` : "No log yet") + (r.run ? ` (run ${r.run})` : "");
  if (nearEnd || logState.run) box.scrollTop = box.scrollHeight;
}

// ---------------------------------------------------------------- events
document.addEventListener("click", async ev => {
  const el = ev.target.closest("[data-act]");
  if (!el) return;
  const act = el.dataset.act, key = el.dataset.key;
  try {
    if (act === "open") return openDrawer(key, el);
    if (act === "update") return openPlan("site", [key], {});
    if (act === "resume") return openPlan("resume", [key], {});
    if (act === "pause") { const r = await api(`/api/sites/${key}/pause`, {}); toast(!r.ok ? r.error : r.result === "cancelled" ? "Called off." : "Pausing: it stops at a safe point."); return poll(true); }
    if (act === "startfinder") { const r = await api(`/api/sites/${key}/start-finder`, {}); toast(r.ok ? "Starting the finder (" + r.status + ")." : r.error); return setTimeout(() => poll(true), 1500); }
    if (act === "resume-all") { const r = await api("/api/resume-all", {}); toast(`Queue running again.${r.resumed.length ? " Resuming " + r.resumed.length + "." : ""}${r.needs_you.length ? " " + r.needs_you.length + " need you: resume them yourself." : ""}`); return poll(true); }
    if (act === "save-days") { await api(`/api/sites/${key}/settings`, {every_days: $("#every").value}); toast("Saved."); return poll(true); }
    if (act === "log") { logState.run = el.dataset.run; $("#logbox").textContent = ""; return loadLog(); }
    if (act === "log-live") { logState.run = null; logState.since = 0; logState.source = ""; $("#logbox").textContent = ""; return loadLog(); }
    if (act === "check-site") return openReport(key);
    if (act === "script") {
      const box = $("#d-script");
      try {
        const r = await fetch(`/api/sites/${key}/script`);
        if (!r.ok) throw new Error((await r.json()).error);
        box.innerHTML = `<h3>The script for your logged-in tab</h3><p class="small">Open UniHub in your browser, log in, open the browser console (Cmd+Option+J), paste this and press Enter.</p><textarea class="script" id="script-text" readonly aria-label="Script to paste"></textarea><div class="row-btns"><button type="button" class="btn small" data-act="copy">Copy the script</button></div>`;
        $("#script-text").value = await r.text();
      } catch (e) { box.innerHTML = `<p class="issue problem">${esc(e.message)}</p>`; }
      return;
    }
    if (act === "copy") {
      const t = $("#script-text");
      t.select();
      try { await navigator.clipboard.writeText(t.value); toast("Copied."); } catch (e) { document.execCommand("copy"); toast("Copied."); }
    }
  } catch (e) { toast("That did not work: " + e.message); }
});

document.addEventListener("change", async ev => {
  const t = ev.target;
  if (t.dataset && t.dataset.tick) { t.checked ? selected.add(t.dataset.tick) : selected.delete(t.dataset.tick); renderHeadline(); renderedRows = ""; renderRows(); return; }
  if (t.id === "hold" && openKey) { try { await api(`/api/sites/${openKey}/hold`, {on: t.checked}); toast(t.checked ? "On hold: bulk updates will skip it." : "Taken off hold."); poll(true); } catch (e) { toast(e.message); } }
  if (t.id === "parallel") { try { await api("/api/settings", {max_parallel: +t.value}); toast("Saved."); } catch (e) { toast(e.message); } }
});
$("#tick-all").addEventListener("change", ev => {
  for (const r of S.sites) if (r.kind === "finder") ev.target.checked ? selected.add(r.key) : selected.delete(r.key);
  renderedRows = ""; renderRows(); renderHeadline();
});
$("#btn-due").addEventListener("click", () => openPlan("due", [], {}));
$("#btn-ticked").addEventListener("click", () => openPlan("selected", [...selected], {}));
$("#btn-check").addEventListener("click", () => openReport(null));
$("#btn-pause").addEventListener("click", async () => {
  try {
    if (S.queue.held) { const r = await api("/api/resume-all", {}); toast("Queue running again." + (r.resumed.length ? ` Resuming ${r.resumed.length}.` : "")); }
    else { const r = await api("/api/pause-all", {}); toast(r.paused.length ? "Pausing everything that is running; the queue is held." : "The queue is held."); }
    poll(true);
  } catch (e) { toast(e.message); }
});
$("#drawer-close").addEventListener("click", closeDrawer);
document.addEventListener("keydown", ev => { if (ev.key === "Escape" && !$("#drawer").hidden && !document.querySelector("dialog[open]")) closeDrawer(); });
document.addEventListener("visibilitychange", () => { hidden = document.hidden; if (!hidden) poll(true); });

// ---------------------------------------------------------------- polling
async function poll(now) {
  clearTimeout(pollTimer);
  if (hidden && !now) { pollTimer = setTimeout(poll, 3000); return; }
  try {
    S = await api("/api/state");
    skew = S.now - Date.now() / 1000;
    $("#notice").classList.remove("down");
    renderHeadline(); renderRows(); noticeChanges();
    if (openKey) await refreshDrawer(false);
  } catch (e) {
    const n = $("#notice");
    n.hidden = false;
    n.innerHTML = `<strong>I cannot reach the Jobs In server.</strong> If you closed its window, open it again. Updates already running in the finders carry on without it.`;
  }
  const busy = S && (S.summary.updating || S.summary.queued || S.summary.waiting);
  pollTimer = setTimeout(poll, busy ? 2000 : 6000);
}
poll(true);
