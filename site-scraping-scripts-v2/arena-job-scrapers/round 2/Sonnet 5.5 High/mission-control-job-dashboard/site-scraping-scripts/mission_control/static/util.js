"use strict";
/* Mission Control - shared helpers. Everything is built with createElement + textContent, so text that came
   from the internet can never turn into markup. (No HTML strings are ever parsed anywhere in this app.) */

const MC = { pages: {}, state: { meta: null, loadId: 0, features: [] } };
const enc = encodeURIComponent;

function addKids(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    el.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
}

function safeHref(u) {
  u = String(u);
  if (u.startsWith("#/") || u.startsWith("/go/")) return u;
  try {
    const x = new URL(u);
    if (x.protocol === "http:" || x.protocol === "https:") return u;
  } catch (e) { /* not a URL */ }
  return "#/home";
}

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "href") {
      const sh = safeHref(v);
      el.setAttribute("href", sh);
      if (!sh.startsWith("#") && !sh.startsWith("/go/")) { el.setAttribute("target", "_blank"); el.setAttribute("rel", "noopener noreferrer"); }
      if (sh.startsWith("/go/")) { el.setAttribute("target", "_blank"); el.setAttribute("rel", "noopener"); }
    }
    else if (k === "value" || k === "checked" || k === "disabled" || k === "selected" || k === "open") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  addKids(el, kids);
  return el;
}

function svgEl(tag, attrs, ...kids) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
  addKids(el, kids);
  return el;
}

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(path, opt); } catch (e) { throw new Error("Cannot reach Mission Control - is it still running?"); }
  let data = null;
  try { data = await r.json(); } catch (e) { /* not json */ }
  if (!r.ok) throw new Error((data && data.error) || ("Problem (HTTP " + r.status + ")"));
  return data;
}

function toast(msg, bad) {
  let box = document.querySelector(".toasts");
  if (!box) { box = h("div", { class: "toasts" }); document.body.append(box); }
  const t = h("div", { class: "toast" + (bad ? " bad" : "") }, msg);
  box.append(t);
  setTimeout(() => t.remove(), bad ? 6000 : 3200);
}

async function attempt(fn) {
  try { return await fn(); } catch (e) { toast(e.message, true); return null; }
}

function closeOverlay() { document.querySelectorAll(".overlay").forEach((o) => o.remove()); }

function ask(title, label, initial) {
  return new Promise((resolve) => {
    const input = h("input", { type: "text", value: initial || "", placeholder: label, maxlength: "60" });
    const done = (v) => { ov.remove(); resolve(v); };
    const ov = h("div", { class: "overlay", onclick: (e) => { if (e.target === ov) done(null); } },
      h("div", { class: "modal" },
        h("div", { class: "body" }, h("h2", {}, title), input,
          h("div", { class: "actionbar" },
            h("button", { class: "btn primary", onclick: () => done(input.value.trim() || null) }, "OK"),
            h("button", { class: "btn", onclick: () => done(null) }, "Cancel")))));
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") done(input.value.trim() || null); if (e.key === "Escape") done(null); });
    document.body.append(ov);
    input.focus();
  });
}

/* ---------- formatting ---------- */
function clip(s, n) { s = s == null ? "" : String(s); return s.length > n ? s.slice(0, n - 1) + "…" : s; }
function plural(n, one, many) { return n + " " + (n === 1 ? one : many || one + "s"); }
function daysText(n) {
  if (n === null || n === undefined) return "";
  if (n < 0) return Math.abs(n) + " day" + (n === -1 ? "" : "s") + " ago";
  if (n === 0) return "today";
  if (n === 1) return "tomorrow";
  return "in " + n + " days";
}
function jobHref(src, id) { return "#/job/" + enc(src) + "/" + enc(id); }
function go(hash) { location.hash = hash; }
function when(ts) {
  if (!ts) return "never";
  const d = new Date(ts * 1000);
  return d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}
function ageText(s) {
  if (!s) return "unknown";
  const t = new Date(s.replace(" ", "T"));
  if (isNaN(t)) return s;
  const days = Math.floor((Date.now() - t.getTime()) / 86400000);
  return s.slice(0, 16) + (days > 0 ? " (" + plural(days, "day") + " ago)" : " (today)");
}

/* ---------- small widgets ---------- */
const BAND = { Strong: "strong", Possible: "possible", Weak: "weak", No: "no" };
function scorePill(score, band, big) {
  if (score === null || score === undefined) return h("span", { class: "score none" + (big ? " big" : ""), title: "Not scored yet - run 'Re-score all jobs' on the Tools page" }, "–");
  return h("span", { class: "score " + (BAND[band] || "no") + (big ? " big" : ""), title: band + " match (" + score + "/100)" }, score);
}
function badge(text, cls, title) { return h("span", { class: "badge " + (cls || ""), title: title || null }, text); }

function selectBox(options, value, onchange, cls) {
  const s = h("select", { class: cls || "", onchange: (e) => onchange(e.target.value) },
    options.map(([v, l]) => h("option", { value: v, selected: v === value }, l)));
  return s;
}

function multiSelect(label, options, selected, onchange) {
  const sel = new Set(selected);
  const sum = h("summary", {}, label);
  const det = h("details", { class: "ms" + (sel.size ? " on" : "") });
  const refresh = () => { sum.textContent = label + (sel.size ? " (" + sel.size + ")" : ""); det.className = "ms" + (sel.size ? " on" : ""); };
  const pop = h("div", { class: "ms-pop" }, options.map((o) => {
    const val = typeof o === "string" ? o : o.value;
    const text = typeof o === "string" ? o : (o.label || o.value);
    return h("label", {}, h("input", { type: "checkbox", checked: sel.has(val), onchange: (e) => {
      if (e.target.checked) sel.add(val); else sel.delete(val);
      refresh(); onchange([...sel]);
    } }), text, o.n !== undefined ? h("span", { class: "n" }, o.n) : null);
  }));
  det.append(sum, pop);
  refresh();
  return det;
}

function bars(items, opts) {
  opts = opts || {};
  const max = Math.max(1, ...items.map((i) => i.n));
  const box = h("div", { class: "bars" });
  if (!items.length) box.append(h("p", { class: "empty" }, "Nothing to show yet."));
  for (const i of items) {
    const fill = h("i", {});
    fill.style.width = Math.max(2, (100 * i.n) / max) + "%";
    if (opts.color) fill.style.background = opts.color;
    const row = h("div", { class: "row" }, h("span", { class: "lab", title: i.label }, i.label), h("div", { class: "track" }, fill), h("span", {}, i.n));
    if (opts.href) { const a = h("a", { href: opts.href(i), class: "lab", title: i.label }, i.label); row.replaceChild(a, row.firstChild); }
    box.append(row);
  }
  return box;
}

/* ---------- a job row, used on every page ---------- */
function jobCard(j, opt) {
  opt = opt || {};
  let el = null;
  const build = () => {
    const meta = [j.company, clip(j.location, 70), j.salary && j.salary !== "Competitive" ? j.salary : null].filter(Boolean).join("  ·  ");
    const b = [];
    if (j.is_new) b.push(badge("new", "new", "First seen since your last visit"));
    if (j.closed) b.push(badge("closed", "closed", "Closed: " + j.closed_reason));
    else if (j.days_left !== null && j.days_left !== undefined && j.days_left <= 14) b.push(badge("closes " + daysText(j.days_left), j.days_left <= 3 ? "urgent" : "soon"));
    if (j.uk === "Not UK") b.push(badge("not UK", "warn"));
    if (j.level) b.push(badge(j.level));
    if (j.sector) b.push(badge(j.sector));
    if (opt.showSource !== false) b.push(badge(j.source));
    if (j.dup) b.push(badge("duplicate", "muted", "A repeat of another advert"));
    if (j.dupc) b.push(badge("+" + j.dupc + " cop" + (j.dupc === 1 ? "y" : "ies"), "muted", "Other adverts that repeat this one"));
    if (j.app) b.push(badge(j.app, "app", "Application status"));
    if (j.saved) b.push(badge("saved", "saved"));
    if (j.rate === "love") b.push(badge("♥ loved", "love"));
    if (j.rate === "no") b.push(badge("rated no", "muted"));
    if (j.dismissed) b.push(badge("dismissed", "muted"));
    const saveBtn = h("button", { class: "icon-btn" + (j.saved ? " on" : ""), title: j.saved ? "Saved - click to remove from shortlist" : "Save to shortlist", onclick: async () => {
      const r = await attempt(() => api(j.saved ? "/api/unsave" : "/api/save", { src: j.src, job_id: j.job_id }));
      if (r) { j.saved = !j.saved; toast(j.saved ? "Saved to your shortlist" : "Removed from shortlist"); mount(); if (opt.onChange) opt.onChange(j, "save"); }
    } }, j.saved ? "★" : "☆");
    const disBtn = h("button", { class: "icon-btn", title: j.dismissed ? "Restore (stop hiding it)" : "Not interested - hide from picks and triage", onclick: async () => {
      const r = await attempt(() => api("/api/dismiss", { src: j.src, job_id: j.job_id, undo: j.dismissed }));
      if (r) { j.dismissed = !j.dismissed; toast(j.dismissed ? "Dismissed" : "Restored"); mount(); if (opt.onChange) opt.onChange(j, "dismiss"); }
    } }, j.dismissed ? "↺" : "✕");
    return h("article", { class: "job" + (j.closed ? " is-closed" : "") },
      scorePill(j.score, j.band),
      h("div", { class: "job-main" },
        h("a", { class: "job-title", href: jobHref(j.src, j.job_id) }, j.title || "(untitled)"),
        h("div", { class: "job-meta" }, meta || "no employer shown"),
        h("div", { class: "badges" }, b)),
      opt.noActions ? null : h("div", { class: "job-actions" }, saveBtn, disBtn));
  };
  const mount = () => { const n = build(); if (el) el.replaceWith(n); el = n; };
  mount();
  return el;
}
