'use strict';
/* Graduate Scheme Radar - page logic.
   Safety: every piece of text from adverts, files or your own notes is placed on the page with
   textContent (through h()), never as HTML.  Only http/https links are made clickable. */
(function () {
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var STAGES = ['not open', 'open', 'closing soon', 'closed', 'applied'];
  var CONF = { confirmed: 'Confirmed by me', advert: 'From an advert', estimate: 'Estimate' };
  var S = {
    today: '', entries: [], preds: [], settings: {}, checklist: [], alerts: [],
    mcount: { pending: 0, confirmed: 0, rejected: 0, unseen: 0 }, lastCheck: null, view: 'today',
    matches: null, mf: { status: 'pending', hideNonUk: true, hideDups: true, hideClosed: true, emp: '' },
    wf: { q: '', stage: 'all' }, insights: null, seeds: null, sources: null, calYear: null,
    job: null, jobErr: '', company: null, check: { running: false, current: '', result: null }, dirty: false, sf: { q: '', sector: 'all' }
  };

  /* ---------- tiny helpers ---------- */
  function $(s, r) { return (r || document).querySelector(s); }
  function appendKids(el, kids) {
    for (var i = 0; i < kids.length; i++) {
      var c = kids[i];
      if (Array.isArray(c)) appendKids(el, c);
      else if (c === null || c === undefined || c === false) continue;
      else if (c instanceof Node) el.append(c);
      else el.append(document.createTextNode(String(c)));
    }
  }
  function h(tag, attrs) {
    var el = document.createElement(tag), pv;
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === undefined || v === null || v === false) return;
      if (k === 'class') el.className = v;
      else if (k === 'value') pv = v;
      else if (k === 'checked' || k === 'selected' || k === 'disabled' || k === 'hidden') el[k] = !!v;
      else if (k.slice(0, 2) === 'on' && typeof v === 'function') el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : String(v));
    });
    appendKids(el, Array.prototype.slice.call(arguments, 2));
    if (pv !== undefined) el.value = pv;
    return el;
  }
  function clickable(el, fn) {
    el.setAttribute('role', 'button'); el.setAttribute('tabindex', '0');
    el.addEventListener('click', fn);
    el.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); fn(ev); } });
    return el;
  }
  function safeUrl(u) { return /^https?:\/\/\S+$/i.test(u || '') ? u : ''; }
  function ext(url, text, cls) {
    var u = safeUrl(url);
    return u ? h('a', { href: u, target: '_blank', rel: 'noopener noreferrer', 'class': cls || 'lnk' }, text) : null;
  }
  function toast(msg, kind) {
    var t = h('div', { 'class': 'toast' + (kind === 'err' ? ' err' : '') }, msg);
    $('#toasts').append(t);
    setTimeout(function () { t.remove(); }, kind === 'err' ? 8000 : 4500);
  }
  function api(path, opts) {
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error((j && j.error) || ('Request failed (' + r.status + ')'));
        return j;
      });
    });
  }
  function post(path, body) {
    return api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }

  /* ---------- dates ---------- */
  function pd(iso) { if (!iso) return null; var p = iso.split('-').map(Number); return new Date(p[0], p[1] - 1, p[2]); }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function isoOf(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function fmt(iso, noYear) { var d = pd(iso); if (!d) return '\u2014'; return d.getDate() + ' ' + MONTHS[d.getMonth()] + (noYear ? '' : ' ' + d.getFullYear()); }
  function longDate(iso) { var d = pd(iso); return d ? d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) : ''; }
  function dayDiff(iso) { return Math.round((pd(iso) - pd(S.today)) / 86400000); }
  function rel(iso) {
    var n = dayDiff(iso);
    if (n === 0) return 'today'; if (n === 1) return 'tomorrow'; if (n === -1) return 'yesterday';
    return n > 0 ? 'in ' + n + ' days' : -n + ' days ago';
  }
  function addDays(iso, n) { var d = pd(iso); d.setDate(d.getDate() + n); return isoOf(d); }

  /* ---------- small components ---------- */
  function stageSlug(s) { return 'st-' + String(s).replace(/\s+/g, '-'); }
  function pill(stage, note) { return h('span', { 'class': 'pill ' + stageSlug(stage), title: note || '' }, stage); }
  function confBadge(c) {
    return h('span', { 'class': 'badge ' + (c === 'estimate' ? 'est' : c === 'confirmed' ? 'conf' : 'adv'),
      title: c === 'estimate' ? 'An estimate is a guess - not a confirmed fact' : '' }, CONF[c] || c);
  }
  function dchip(iso, est) {
    if (!iso) return h('span', { 'class': 'muted' }, '\u2014');
    return h('span', { 'class': 'dchip' + (est ? ' est' : ''), title: est ? 'Estimate - not confirmed' : '' }, (est ? '\u2248 ' : '') + fmt(iso));
  }
  function btn(label, fn, cls, type) { return h('button', { 'class': 'btn' + (cls ? ' ' + cls : ''), type: type || 'button', onclick: fn }, label); }
  function empty(title, text, action) { return h('div', { 'class': 'empty' }, h('b', null, title), text, action ? h('div', { style: 'margin-top:12px' }, action) : null); }
  function pageHead(title, sub, actions) {
    return h('div', { 'class': 'head' }, h('div', null, h('h1', null, title), sub ? h('div', { 'class': 'sub' }, sub) : null),
      h('div', { 'class': 'actions' }, actions || []));
  }
  function tile(label, n, sub, cls, fn) {
    return clickable(h('div', { 'class': 'tile ' + (cls || '') }, h('div', { 'class': 'n' }, String(n)), h('div', null, label), h('div', { 'class': 'l' }, sub || '')), fn);
  }
  function field(label, input, hint) { return h('label', { 'class': 'f' }, label, input, hint ? h('span', { 'class': 'hint' }, hint) : null); }
  function bar(done, total) { return h('div', { 'class': 'bar', title: done + ' of ' + total + ' ready' }, h('i', { style: 'width:' + Math.round(100 * done / Math.max(total, 1)) + '%' })); }

  /* ---------- loading ---------- */
  function loadCore() {
    return Promise.all([api('/api/entries'), api('/api/alerts')]).then(function (r) {
      S.today = r[0].today; S.entries = r[0].entries; S.preds = r[0].predictions; S.settings = r[0].settings; S.checklist = r[0].checklist;
      S.alerts = r[1].alerts; S.mcount = r[1].matches; S.lastCheck = r[1].last_check;
      if (!S.calYear) S.calYear = Number(S.today.slice(0, 4));
    });
  }
  function loadMatches() { return api('/api/matches?status=' + encodeURIComponent(S.mf.status)).then(function (r) { S.matches = r; }); }
  function qparams() { return new URLSearchParams(location.search); }
  function loadJob() {
    var q = qparams(); S.job = null; S.jobErr = '';
    return api('/api/job?site=' + encodeURIComponent(q.get('site') || '') + '&job_id=' + encodeURIComponent(q.get('job_id') || ''))
      .then(function (j) { S.job = j; }).catch(function (e) { S.jobErr = e.message; });
  }
  function loadCompany() {
    var q = qparams();
    return api('/api/company?name=' + encodeURIComponent(q.get('name') || '')).then(function (c) { S.company = c; });
  }
  function show() {
    var v = S.view;
    return loadCore().then(function () {
      if (v === 'matches') return loadMatches();
      if (v === 'insights') return api('/api/insights').then(function (r) { S.insights = r; });
      if (v === 'seeds') return api('/api/seeds').then(function (r) { S.seeds = r.seeds; });
      if (v === 'sources') return api('/api/sources').then(function (r) { S.sources = r; });
      if (v === 'job') return loadJob();
      if (v === 'company') return loadCompany();
    }).catch(function (e) { toast(e.message, 'err'); }).then(render);
  }
  function go(view) { S.view = view; history.pushState(null, '', '/#' + view); window.scrollTo(0, 0); show(); }
  function route() {
    var p = location.pathname, hs = location.hash.replace('#', '');
    if (p === '/job') S.view = 'job';
    else if (p === '/company') S.view = 'company';
    else S.view = VIEWS[hs] ? hs : 'today';
    show();
  }

  /* ---------- checks ---------- */
  function runCheck(full) {
    post('/api/check', { full: !!full }).then(function (r) {
      if (!r.started) toast('A check is already running.');
      S.check.running = true; renderFoot(); pollCheck();
    }).catch(function (e) { toast(e.message, 'err'); });
  }
  function pollCheck() {
    api('/api/check/status').then(function (st) {
      S.check = st; renderFoot();
      if (st.running) { setTimeout(pollCheck, 700); return; }
      if (st.error) toast(st.error, 'err');
      else if (st.result) {
        var r = st.result;
        toast(r.note || ('Checked in ' + r.elapsed + 's: ' + plural(r.new_count, 'new possible match').replace('matchs', 'matches') + '.'));
      }
      show();
    }).catch(function (e) { toast(e.message, 'err'); });
  }
  function checkButtons() {
    return [btn(S.check.running ? 'Checking\u2026' : 'Check for new adverts', function () { runCheck(false); }, 'primary')];
  }

  /* ---------- events (agenda and calendar) ---------- */
  function events(from, to) {
    var ev = [];
    S.entries.forEach(function (e) {
      if (e.opens) ev.push({ date: e.opens, kind: 'opens', e: e, est: e.estimate });
      if (e.closes) ev.push({ date: e.closes, kind: 'closes', e: e, est: e.estimate });
    });
    S.preds.forEach(function (p) {
      ev.push({ date: p.expected_open, kind: 'expected', p: p, est: true, e: S.entries.filter(function (x) { return p.entry_ids.indexOf(x.id) >= 0; })[0] });
    });
    return ev.filter(function (x) { return x.date >= from && x.date <= to; })
      .sort(function (a, b) { return a.date.localeCompare(b.date) || a.kind.localeCompare(b.kind); });
  }
  var KIND = { opens: 'Opens', closes: 'Closes', expected: 'Expected to open (estimate)' };
  function agenda(days) {
    var ev = events(S.today, addDays(S.today, days));
    if (!ev.length) return empty('Nothing dated in the next ' + days + ' days.', 'Add opening and closing dates to your watchlist and they appear here.');
    var box = h('div', { 'class': 'agenda' });
    ev.forEach(function (x) {
      var d = pd(x.date), who = x.e ? x.e.name : (x.p ? x.p.name : ''), sch = x.e ? x.e.scheme : (x.p ? x.p.scheme : '');
      var row = h('div', { 'class': 'ag-row' },
        h('div', { 'class': 'ag-date' }, h('b', null, d.getDate()), h('span', null, MONTHS[d.getMonth()])),
        h('div', { 'class': 'ag-body' },
          h('div', { 'class': 'ag-kind k-' + x.kind }, KIND[x.kind]),
          h('div', null, h('b', null, who), sch ? ' \u00b7 ' + sch : ''),
          h('div', { 'class': 'muted small' }, rel(x.date), x.est && x.kind !== 'expected' ? ' \u00b7 estimated date' : '')),
        x.e && x.kind !== 'expected' ? pill(x.e.stage) : h('span', { 'class': 'badge est' }, 'estimate'));
      if (x.e) clickable(row, function () { openEntry(x.e); });
      box.append(row);
    });
    return box;
  }

  /* ---------- views ---------- */
  var VIEWS = {};

  VIEWS.today = function () {
    var root = h('div', { 'class': 'view' });
    root.append(pageHead('Today', longDate(S.today), checkButtons()));
    if (!S.entries.length) {
      root.append(h('div', { 'class': 'card' }, h('h2', null, 'Start your radar'),
        h('p', { 'class': 'muted' }, 'The radar watches the employers you list and tells you early when their graduate schemes open, close or appear in your job databases. Pick a way to begin:'),
        h('div', { 'class': 'actions' }, btn('Choose from the seed list', function () { go('seeds'); }, 'primary'),
          btn('Add one by hand', function () { openEntry(null); }), btn('Import a CSV', function () { go('sources'); }))));
      return root;
    }
    var al = S.alerts, c = function (k) { return al.filter(function (a) { return a.kind === k; }).length; };
    var applied = S.entries.filter(function (e) { return e.stage === 'applied'; }).length;
    root.append(h('div', { 'class': 'tiles' },
      tile('Closing soon', c('closes_soon'), 'in the next ' + S.settings.close_days + ' days', c('closes_soon') ? 'hot' : '', function () { go('calendar'); }),
      tile('Opening soon', c('opens_soon'), 'confirmed, next ' + S.settings.open_days + ' days', c('opens_soon') ? 'warm' : '', function () { go('calendar'); }),
      tile('New matches', S.mcount.unseen, S.mcount.pending + ' waiting for review', S.mcount.unseen ? 'cool' : '', function () { go('matches'); }),
      tile('Applied', applied, 'of ' + plural(S.entries.length, 'scheme'), '', function () { go('watchlist'); })));
    var a = h('div', { 'class': 'stack' });
    if (!al.length) a.append(empty('All quiet.', 'Nothing needs attention today. Run a check to look for new adverts.'));
    al.forEach(function (x) {
      var tagText = { new_match: 'NEW', opens_soon: 'OPENS', closes_soon: 'CLOSES', expected_open: 'ESTIMATE' }[x.kind] || 'INFO';
      var el = h('div', { 'class': 'alert lv-' + x.level },
        h('span', { 'class': 'tag tag-' + x.kind }, tagText),
        h('div', { 'class': 'alert-body' }, h('div', { 'class': 'alert-title' }, x.title), h('div', { 'class': 'muted small' }, x.detail)),
        x.estimate ? h('span', { 'class': 'badge est' }, 'estimate') : null);
      if (x.kind === 'new_match') clickable(el, function () { go('matches'); });
      else if (x.entry_id) clickable(el, function () { var e = S.entries.filter(function (z) { return z.id === x.entry_id; })[0]; if (e) openEntry(e); });
      a.append(el);
    });
    root.append(h('div', null, h('h2', null, 'Needs your attention'), a));
    var ready = S.entries.filter(function (e) { return !e.estimate && e.stage !== 'applied' && e.stage !== 'closed' && e.days_to_close !== null && e.days_to_close >= 0 && e.days_to_close <= 45; })
      .sort(function (x, y) { return x.days_to_close - y.days_to_close; });
    var rd = h('div', { 'class': 'stack' });
    if (!ready.length) rd.append(h('div', { 'class': 'muted' }, 'No confirmed deadlines in the next 45 days.'));
    ready.forEach(function (e) {
      rd.append(clickable(h('div', { 'class': 'card' }, h('div', { 'class': 'actions', style: 'justify-content:space-between' },
        h('b', null, e.name + (e.scheme ? ' \u00b7 ' + e.scheme : '')), h('span', { 'class': 'muted small' }, 'closes ' + rel(e.closes))),
        h('div', { 'class': 'small muted', style: 'margin:6px 0 4px' }, 'Application readiness: ' + e.checklist_done + ' of ' + e.checklist_total),
        bar(e.checklist_done, e.checklist_total)), function () { openEntry(e); }));
    });
    root.append(h('div', { 'class': 'cols2' },
      h('div', { 'class': 'card' }, h('h2', null, 'Next 60 days'), agenda(60)),
      h('div', null, h('h2', null, 'Getting ready'), rd)));
    return root;
  };

  function stageCount(stage) { return S.entries.filter(function (e) { return stage === 'all' || e.stage === stage; }).length; }
  VIEWS.watchlist = function () {
    var root = h('div', { 'class': 'view' });
    var emp = {}; S.entries.forEach(function (e) { emp[e.grp] = 1; });
    root.append(pageHead('Watchlist', plural(S.entries.length, 'scheme') + ' across ' + plural(Object.keys(emp).length, 'employer'), [
      btn('Add scheme', function () { openEntry(null); }, 'primary'), btn('Import CSV', function () { go('sources'); }),
      h('a', { 'class': 'btn', href: '/api/export.csv', download: 'radar-watchlist.csv' }, 'Export CSV')]));
    var list = h('div', { 'class': 'rows' });
    var search = h('input', { type: 'search', placeholder: 'Search employers, schemes, notes\u2026', value: S.wf.q, 'aria-label': 'Search',
      oninput: function (ev) { S.wf.q = ev.target.value; fill(); } });
    var chips = h('div', { 'class': 'chips' });
    function drawChips() {
      chips.replaceChildren();
      ['all'].concat(STAGES).forEach(function (s) {
        chips.append(h('button', { 'class': 'chip' + (S.wf.stage === s ? ' on' : ''), type: 'button',
          onclick: function () { S.wf.stage = s; drawChips(); fill(); } }, s === 'all' ? 'All' : s, h('span', { 'class': 'c' }, stageCount(s))));
      });
    }
    function fill() {
      list.replaceChildren();
      var q = S.wf.q.toLowerCase();
      var rows = S.entries.filter(function (e) {
        if (S.wf.stage !== 'all' && e.stage !== S.wf.stage) return false;
        if (!q) return true;
        return (e.name + ' ' + e.scheme + ' ' + e.sector + ' ' + e.notes + ' ' + e.aliases.join(' ')).toLowerCase().indexOf(q) >= 0;
      });
      if (!rows.length) { list.append(empty(S.entries.length ? 'No matches for that filter.' : 'Your watchlist is empty.', S.entries.length ? '' : 'Add a scheme, or choose from the seed list.', S.entries.length ? null : btn('Seed list', function () { go('seeds'); }, 'primary'))); return; }
      list.append(h('div', { 'class': 'row hdr' }, h('div', null, 'Employer / scheme'), h('div', null, 'Cycle'), h('div', null, 'Opens \u2192 closes'), h('div', null, 'Stage'), h('div', null, 'How sure'), h('div', null, 'Ready'), h('div', null, 'Matches')));
      rows.forEach(function (e) {
        list.append(clickable(h('div', { 'class': 'row' },
          h('div', null, h('div', { 'class': 'nm' }, e.name), h('div', { 'class': 'sc' }, [e.scheme, e.sector].filter(Boolean).join(' \u00b7 ') || '\u2014')),
          h('div', null, e.cycle_year || '\u2014'),
          h('div', null, dchip(e.opens, e.estimate), ' \u2192 ', dchip(e.closes, e.estimate)),
          h('div', null, pill(e.stage, e.stage_note)),
          h('div', null, confBadge(e.confidence)),
          h('div', null, bar(e.checklist_done, e.checklist_total)),
          h('div', null, e.matches.pending ? h('span', { 'class': 'badge-n' }, e.matches.pending) : '', e.matches.confirmed ? h('span', { 'class': 'muted small' }, ' \u2713' + e.matches.confirmed) : '')),
          function () { openEntry(e); }));
      });
    }
    root.append(h('div', { 'class': 'toolbar' }, search), chips, list);
    drawChips(); fill();
    return root;
  };

  /* ----- entry dialog ----- */
  function openEntry(e, prefill) {
    var d = $('#dlg'), v = e || prefill || {};
    var err = h('div', { 'class': 'note bad', hidden: true });
    var form = h('form', { novalidate: true });
    var body = h('div', { 'class': 'dlg-body' });
    var sectors = ['Finance', 'Politics & public policy', 'Accountancy & consulting', 'Think tanks'];
    var dl = h('datalist', { id: 'sectors' }, sectors.map(function (s) { return h('option', { value: s }); }));
    function inp(name, type, val, extra) { return h('input', Object.assign({ type: type || 'text', name: name, value: val == null ? '' : val }, extra || {})); }
    var conf = h('select', { name: 'confidence', value: v.confidence || 'estimate' }, Object.keys(CONF).map(function (k) { return h('option', { value: k }, CONF[k]); }));
    var stg = h('select', { name: 'stage_override', value: v.stage_override || '' },
      [h('option', { value: '' }, 'Automatic (from the dates)')].concat(STAGES.map(function (s) { return h('option', { value: s }, s); })));
    body.append(err);
    if (e) {
      var pr = S.preds.filter(function (p) { return p.entry_ids.indexOf(e.id) >= 0; })[0];
      body.append(h('div', { 'class': 'actions' }, pill(e.stage), e.stage_note ? h('span', { 'class': 'muted small' }, e.stage_note) : null, confBadge(e.confidence)));
      if (pr) body.append(h('div', { 'class': 'note' }, h('b', null, 'Estimate: '), 'expected to open around ' + fmt(pr.expected_open) + (pr.expected_close ? ' and close around ' + fmt(pr.expected_close) : '') + '. Based on ' + plural(pr.cycles, 'cycle') + ' (' + pr.strength + '). Evidence: ' + pr.evidence.map(function (x) { return 'opened ' + fmt(x.opens) + ' (' + x.source + ')'; }).join('; ') + '.'));
    }
    body.append(h('div', { 'class': 'grid2' }, field('Employer', inp('name', 'text', v.name, { required: true, maxlength: 200 })), field('Scheme name', inp('scheme', 'text', v.scheme, { maxlength: 200 }))));
    body.append(field('Other spellings (one per line)', h('textarea', { name: 'aliases', value: (v.aliases || []).join('\n'), placeholder: 'Deloitte LLP\nDeloitte UK' }),
      'Whole names only: "Deloitte" will not catch "Deloitte Digital" unless you add it here.'));
    body.append(h('div', { 'class': 'grid3' }, field('Sector', inp('sector', 'text', v.sector, { list: 'sectors' })), field('Cycle year', inp('cycle_year', 'number', v.cycle_year, { min: 2000, max: 2100, placeholder: '2027' })), field('How sure are the dates?', conf)));
    body.append(h('div', { 'class': 'grid3' }, field('Opens', inp('opens', 'date', v.opens), 'Leave blank if unknown'), field('Closes', inp('closes', 'date', v.closes), 'Leave blank if unknown'), field('Stage', stg)));
    body.append(field('Source link', inp('source_url', 'text', v.source_url, { placeholder: 'https://\u2026' }), 'Where the dates came from (http or https only)'));
    body.append(field('Notes', h('textarea', { name: 'notes', value: v.notes || '' })));
    if (e) {
      var prog = h('span', { 'class': 'muted small' }, e.checklist_done + ' of ' + e.checklist_total);
      var cl = h('div', null, h('h2', null, 'Application readiness ', prog));
      S.checklist.forEach(function (it) {
        cl.append(h('label', { 'class': 'check' }, h('input', { type: 'checkbox', checked: e.checklist[it.key], onchange: function (ev) {
          e.checklist[it.key] = ev.target.checked;
          var n = S.checklist.filter(function (z) { return e.checklist[z.key]; }).length; e.checklist_done = n; prog.textContent = n + ' of ' + e.checklist_total;
          S.dirty = true;
          post('/api/entries/checklist', { id: e.id, key: it.key, done: ev.target.checked }).catch(function (x) { toast(x.message, 'err'); });
        } }), h('span', null, it.label)));
      });
      body.append(cl);
      if (e.matches.pending + e.matches.confirmed > 0) {
        body.append(h('div', null, btn('See ' + plural(e.matches.pending + e.matches.confirmed, 'matched advert'), function () { S.mf.emp = e.grp; S.mf.status = e.matches.pending ? 'pending' : 'confirmed'; d.close(); go('matches'); })));
      }
    }
    var foot = h('div', { 'class': 'dlg-foot' },
      h('div', null, e ? btn('Delete', function () {
        if (confirm('Remove "' + e.name + '" from your watchlist?')) post('/api/entries/delete', { id: e.id }).then(function () { d.close(); toast('Removed.'); show(); }).catch(function (x) { toast(x.message, 'err'); });
      }, 'danger') : null),
      h('div', { 'class': 'actions' }, btn('Cancel', function () { d.close(); }), btn(e ? 'Save' : 'Add to watchlist', null, 'primary', 'submit')));
    form.append(body, foot, dl);
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var data = Object.fromEntries(new FormData(form));
      if (e) data.id = e.id;
      if (data.cycle_year === '') delete data.cycle_year;
      post('/api/entries/save', data).then(function () { S.dirty = false; d.close(); toast('Saved.'); show(); })
        .catch(function (x) { err.textContent = x.message; err.hidden = false; });
    });
    d.replaceChildren(h('div', { 'class': 'dlg-head' }, h('h2', null, e ? e.name : 'Add a scheme to watch'), btn('Close', function () { d.close(); }, 'small')), form);
    d.onclose = function () { if (S.dirty) { S.dirty = false; show(); } };
    if (!d.open) d.showModal();
  }

  /* ----- matches ----- */
  function decide(m, decision, applyDates) {
    post('/api/matches/decide', { ids: [m.id], decision: decision, apply_dates: !!applyDates }).then(function (r) {
      (r.messages || []).forEach(function (x) { toast(x); });
      if (!(r.messages || []).length) toast(decision === 'confirmed' ? 'Confirmed - remembered.' : decision === 'rejected' ? 'Rejected - it will not come back.' : 'Moved back to review.');
      show();
    }).catch(function (e) { toast(e.message, 'err'); });
  }
  function matchCard(m) {
    var sc = m.score;
    var scorePill = sc ? h('span', { 'class': 'pill band-' + (sc.band || 'No'), title: 'Score from your scoring tool (may be older than this advert)' }, (sc.band || 'Scored') + ' ' + sc.score)
      : h('span', { 'class': 'pill band-none', title: 'This advert has no score yet - not the same as a score of 0' }, 'not scored');
    var meta = h('div', { 'class': 'meta' }, h('span', null, m.site_label), m.location ? h('span', null, m.location) : null,
      h('span', null, 'Posted ' + (m.posted ? fmt(m.posted) : 'unknown')), m.closing ? h('span', null, 'Closes ' + fmt(m.closing)) : h('span', null, 'No closing date'),
      m.first_seen ? h('span', null, 'First seen ' + m.first_seen.slice(0, 10)) : null,
      m.closed ? h('span', { 'class': 'pill st-closed', title: m.closed_why }, 'closed \u2013 ' + m.closed_why) : null,
      m.shortlisted ? h('span', { 'class': 'badge conf' }, '\u2605 on your shortlist') : null,
      m.desk_status ? h('span', { 'class': 'badge adv' }, 'desk: ' + m.desk_status) : null,
      sc && sc.dup ? h('span', { 'class': 'badge' }, 'repeat of another advert') : null,
      sc && sc.dup_count ? h('span', { 'class': 'badge' }, sc.dup_count + ' copies elsewhere') : null,
      sc && sc.uk ? h('span', { 'class': 'badge' }, sc.uk) : null);
    var reasons = sc && sc.reasons.length ? h('details', { 'class': 'reasons' }, h('summary', null, 'Why it scored ' + sc.score),
      h('ul', null, sc.reasons.map(function (r) { return h('li', null, r); }))) : null;
    var acts = h('div', { 'class': 'actions' });
    if (m.status !== 'confirmed') {
      acts.append(btn('Confirm', function () { decide(m, 'confirmed', false); }, 'good small'));
      if (m.posted || m.closing) acts.append(btn('Confirm and use its dates', function () { decide(m, 'confirmed', true); }, 'small'));
    }
    if (m.status !== 'rejected') acts.append(btn('Not a match', function () { decide(m, 'rejected', false); }, 'danger small'));
    if (m.status !== 'pending') acts.append(btn('Move back to review', function () { decide(m, 'pending', false); }, 'small'));
    var a1 = ext(m.url, 'Open advert \u2197'), a2 = ext(m.apply_url, 'Apply page \u2197');
    if (a1) acts.append(a1); if (a2) acts.append(a2);
    return h('div', { 'class': 'match' + (m.closed ? ' closed' : '') },
      h('div', { 'class': 'actions', style: 'justify-content:space-between;align-items:flex-start' },
        h('div', null, h('h3', null, m.title || '(no title)'), h('div', { 'class': 'muted' }, m.company + (m.company !== m.employer ? '  \u2192 watched as ' + m.employer : ''))), scorePill),
      meta, h('div', { 'class': 'why' }, 'Proposed because: ' + m.why), reasons, acts);
  }
  VIEWS.matches = function () {
    var root = h('div', { 'class': 'view' }), M = S.matches;
    root.append(pageHead('Matches', 'Adverts from watched employers that look like graduate schemes. Confirm or reject - the radar remembers.', [
      S.mf.status === 'pending' && S.mcount.unseen ? btn('Mark all as seen', function () { post('/api/matches/seen', {}).then(show); }) : null].concat(checkButtons())));
    var chips = h('div', { 'class': 'chips' });
    ['pending', 'confirmed', 'rejected'].forEach(function (s) {
      chips.append(h('button', { 'class': 'chip' + (S.mf.status === s ? ' on' : ''), type: 'button', onclick: function () { S.mf.status = s; show(); } },
        { pending: 'To review', confirmed: 'Confirmed', rejected: 'Rejected' }[s], h('span', { 'class': 'c' }, M ? M.counts[s] : '')));
    });
    var items = M ? M.matches : [], hidden = { nonuk: 0, dups: 0, closed: 0 }, out = [];
    items.forEach(function (x) {
      var sc = x.score;
      if (S.mf.emp && x.grp !== S.mf.emp) return;
      if (S.mf.hideNonUk && sc && sc.uk === 'Not UK') { hidden.nonuk++; return; }
      if (S.mf.hideDups && sc && sc.dup) { hidden.dups++; return; }
      if (S.mf.hideClosed && x.closed) { hidden.closed++; return; }
      out.push(x);
    });
    function tog(key, label, n) {
      return h('button', { 'class': 'chip' + (S.mf[key] ? ' on' : ''), type: 'button', onclick: function () { S.mf[key] = !S.mf[key]; render(); } }, label, h('span', { 'class': 'c' }, n));
    }
    var filt = h('div', { 'class': 'chips' }, tog('hideNonUk', 'Hide non-UK', hidden.nonuk), tog('hideDups', 'Hide repeats', hidden.dups), tog('hideClosed', 'Hide closed', hidden.closed));
    if (S.mf.emp) filt.append(h('button', { 'class': 'chip on', type: 'button', onclick: function () { S.mf.emp = ''; render(); } }, 'Employer filter \u2715'));
    root.append(chips, filt);
    if (M && !M.have_scores) root.append(h('div', { 'class': 'note info' }, 'No scores file was found, so adverts show as "not scored". Matching by title words still works.'));
    else if (M && M.scored_at) root.append(h('div', { 'class': 'muted small' }, 'Scores were last refreshed ' + M.scored_at + '. Adverts added since then show as "not scored".'));
    if (M && M.limited) root.append(h('div', { 'class': 'note info' }, 'Showing the newest 1,500 only.'));
    var list = h('div', { 'class': 'stack' });
    if (!out.length) list.append(empty(S.mf.status === 'pending' ? 'Nothing to review.' : 'Nothing here yet.', S.mf.status === 'pending' ? 'Run a check to look for new adverts from your watched employers.' : '', S.mf.status === 'pending' ? btn('Check for new adverts', function () { runCheck(false); }, 'primary') : null));
    out.forEach(function (m) { list.append(matchCard(m)); });
    root.append(list);
    return root;
  };

  /* ----- calendar ----- */
  function yfrac(iso, year) {
    var a = new Date(year, 0, 1), b = new Date(year + 1, 0, 1), d = pd(iso);
    return Math.max(0, Math.min(1, (d - a) / (b - a)));
  }
  VIEWS.calendar = function () {
    var root = h('div', { 'class': 'view' }), Y = S.calYear;
    root.append(pageHead('Calendar', 'Your year at a glance. Dashed shapes are estimates, not facts.', [
      btn('\u2190 ' + (Y - 1), function () { S.calYear--; render(); }, 'small'), h('b', null, String(Y)), btn((Y + 1) + ' \u2192', function () { S.calYear++; render(); }, 'small'),
      h('a', { 'class': 'btn primary', href: '/api/calendar.ics', download: 'graduate-scheme-radar.ics' }, 'Download .ics calendar')]));
    var rows = [];
    S.entries.forEach(function (e) {
      var o = e.opens, c = e.closes, yo = o ? Number(o.slice(0, 4)) : 0, yc = c ? Number(c.slice(0, 4)) : 0;
      var vis = (o && c) ? (yo <= Y && Y <= yc) : o ? yo === Y : c ? yc === Y : false;
      if (vis) rows.push({ e: e, start: o || c });
    });
    var preds = S.preds.filter(function (p) { return p.expected_open.slice(0, 4) === String(Y); });
    var grid = h('div', { 'class': 'tl-grid' });
    var mh = h('div', { 'class': 'tl-months' }, MONTHS.map(function (m) { return h('span', null, m); }));
    grid.append(h('div', { 'class': 'tl-head' }, h('div'), mh));
    var showToday = S.today.slice(0, 4) === String(Y);
    function track() {
      var t = h('div', { 'class': 'tl-track' });
      if (showToday) { var td = h('div', { 'class': 'tl-today' }); td.style.left = (yfrac(S.today, Y) * 100) + '%'; t.append(td); }
      return t;
    }
    rows.sort(function (a, b) { return a.start.localeCompare(b.start); }).forEach(function (r) {
      var e = r.e, t = track();
      var estCls = e.estimate ? ' est' : '';
      if (e.opens && e.closes) {
        var s = yfrac(e.opens, Y), f = yfrac(e.closes, Y), b = h('div', { 'class': 'tl-bar' + estCls + (e.stage === 'applied' ? ' applied' : e.stage === 'closed' ? ' closed' : ''), title: fmt(e.opens) + ' \u2192 ' + fmt(e.closes) + (e.estimate ? ' (estimate)' : '') }, fmt(e.opens, true) + ' \u2192 ' + fmt(e.closes, true));
        b.style.left = (s * 100) + '%'; b.style.width = Math.max((f - s) * 100, 1.2) + '%';
        clickable(b, function () { openEntry(e); }); t.append(b);
      } else {
        var pin = h('div', { 'class': 'tl-pin' + estCls, title: (e.opens ? 'Opens ' + fmt(e.opens) : 'Closes ' + fmt(e.closes)) + (e.estimate ? ' (estimate)' : '') });
        pin.style.left = (yfrac(e.opens || e.closes, Y) * 100) + '%'; clickable(pin, function () { openEntry(e); }); t.append(pin);
      }
      grid.append(h('div', { 'class': 'tl-row' }, h('div', { 'class': 'tl-label' }, h('b', null, e.name), h('span', { 'class': 'muted small' }, e.scheme || '')), t));
    });
    preds.forEach(function (p) {
      var t = track(), s = yfrac(p.expected_open, Y), f = p.expected_close ? yfrac(p.expected_close, Y) : s + 0.03;
      var b = h('div', { 'class': 'tl-bar est', title: 'Estimate from ' + plural(p.cycles, 'cycle') + ' (' + p.strength + ')' }, 'expected ' + fmt(p.expected_open, true));
      b.style.left = (s * 100) + '%'; b.style.width = Math.max((f - s) * 100, 6) + '%'; t.append(b);
      grid.append(h('div', { 'class': 'tl-row' }, h('div', { 'class': 'tl-label' }, h('b', null, p.name), h('span', { 'class': 'muted small' }, 'expected (estimate)')), t));
    });
    var card = h('div', { 'class': 'card tl' });
    if (!rows.length && !preds.length) card.append(empty('Nothing dated in ' + Y + '.', 'Add opening or closing dates on the watchlist.'));
    else card.append(grid);
    root.append(card, h('div', { 'class': 'legend' }, h('span', null, h('i', { 'class': 'sw' }), 'Confirmed or from an advert'), h('span', null, h('i', { 'class': 'sw est' }), 'Estimate'),
      h('span', null, 'Red line = today')));
    root.append(h('div', { 'class': 'card' }, h('h2', null, 'Next 60 days'), agenda(60)));
    return root;
  };

  /* ----- insights ----- */
  VIEWS.insights = function () {
    var root = h('div', { 'class': 'view' }), I = S.insights;
    root.append(pageHead('Insights', 'Clashes, what you missed, and what the dates seen so far suggest.'));
    if (!I) return root;
    var c1 = h('div', { 'class': 'card' }, h('h2', null, 'Deadline clashes'));
    if (!I.clashes.length) c1.append(h('div', { 'class': 'muted' }, 'No deadlines within three days of each other in the next 200 days.'));
    I.clashes.forEach(function (c) {
      c1.append(h('div', { 'class': 'note', style: 'margin-bottom:8px' }, h('b', null, fmt(c.from, true) + (c.to !== c.from ? ' \u2013 ' + fmt(c.to, true) : '') + ': '),
        c.items.map(function (i) { return i.name + (i.scheme ? ' (' + i.scheme + ')' : '') + ' closes ' + fmt(i.closes, true) + (i.estimate ? ' (estimate)' : ''); }).join(' \u00b7 '),
        '. Start the longer application first.'));
    });
    var c2 = h('div', { 'class': 'card' }, h('h2', null, 'What did I miss, and when does it return?'));
    if (!I.missed.length) c2.append(h('div', { 'class': 'muted' }, 'No closed schemes on your watchlist yet.'));
    else {
      var t = h('table', { 'class': 't' }, h('thead', null, h('tr', null, ['Scheme', 'Closed', 'Likely to return (estimate)', 'Evidence'].map(function (x) { return h('th', null, x); }))));
      var tb = h('tbody');
      I.missed.forEach(function (m) {
        var r = m.returns;
        tb.append(h('tr', null, h('td', null, h('b', null, m.name), h('div', { 'class': 'muted small' }, m.scheme || '')), h('td', null, fmt(m.closes)),
          h('td', null, r ? [dchip(r.expected_open, true), ' ', h('span', { 'class': 'muted small' }, r.strength)] : h('span', { 'class': 'muted' }, 'No evidence yet - not guessing')),
          h('td', { 'class': 'small muted' }, r ? r.evidence.map(function (x) { return fmt(x.opens); }).join(', ') : '\u2014')));
      });
      t.append(tb); c2.append(t);
    }
    var c3 = h('div', { 'class': 'card' }, h('h2', null, 'Expected, but nothing recorded'));
    if (!I.due_unrecorded.length) c3.append(h('div', { 'class': 'muted' }, 'Nothing overdue.'));
    I.due_unrecorded.forEach(function (p) { c3.append(h('div', { 'class': 'note', style: 'margin-bottom:8px' }, h('b', null, p.name), ' was expected to open around ' + fmt(p.expected_open) + ' (' + p.strength + '). Worth a look at their site.')); });
    var c4 = h('div', { 'class': 'card' }, h('h2', null, 'Patterns learnt so far'),
      h('p', { 'class': 'muted small' }, 'Your data has little history, so these are estimates, each with its evidence. One cycle is not a pattern. They sharpen as dates are confirmed year after year.'));
    if (!I.patterns.length) c4.append(h('div', { 'class': 'muted' }, 'Nothing to learn from yet. Confirm dates on schemes (or confirm matched adverts) and past cycles will start to appear here.'));
    else {
      var t2 = h('table', { 'class': 't' }, h('thead', null, h('tr', null, ['Employer', 'Expected opening', 'Based on', 'Dates seen'].map(function (x) { return h('th', null, x); }))));
      var b2 = h('tbody');
      I.patterns.forEach(function (p) {
        b2.append(h('tr', null, h('td', null, h('b', null, p.name), h('div', { 'class': 'muted small' }, p.scheme || '')), h('td', null, dchip(p.expected_open, true)),
          h('td', null, plural(p.cycles, 'cycle'), h('div', { 'class': 'muted small' }, p.strength + (p.cycles > 1 ? '; spread ' + p.spread_days + ' days' : ''))),
          h('td', { 'class': 'small' }, p.evidence.map(function (x) { return x.year + ': ' + fmt(x.opens, true) + ' (' + x.source + ')'; }).join(' | '))));
      });
      t2.append(b2); c4.append(t2);
    }
    root.append(c1, c2, c3, c4);
    return root;
  };

  /* ----- seeds ----- */
  VIEWS.seeds = function () {
    var root = h('div', { 'class': 'view' }), seeds = S.seeds || [];
    var left = seeds.filter(function (s) { return s.state === 'new'; }).length;
    root.append(pageHead('Seed list', 'Well-known UK graduate routes in finance and politics / public policy. Add the ones you want; remove the rest. No dates are pre-filled - I did not invent any.', [
      btn('Add all ' + left + ' remaining', function () { post('/api/seeds/add', { all: true }).then(function (r) { toast('Added ' + r.added + '.'); show(); }).catch(function (e) { toast(e.message, 'err'); }); }, 'primary')]));
    var sectors = ['all'].concat(Array.from(new Set(seeds.map(function (s) { return s.sector; }))));
    var chips = h('div', { 'class': 'chips' }), list = h('div', { 'class': 'stack' });
    var search = h('input', { type: 'search', placeholder: 'Search the seed list\u2026', value: S.sf.q, oninput: function (ev) { S.sf.q = ev.target.value; fill(); } });
    function drawChips() { chips.replaceChildren(); sectors.forEach(function (s) { chips.append(h('button', { 'class': 'chip' + (S.sf.sector === s ? ' on' : ''), type: 'button', onclick: function () { S.sf.sector = s; drawChips(); fill(); } }, s === 'all' ? 'All sectors' : s)); }); }
    function fill() {
      list.replaceChildren(); var q = S.sf.q.toLowerCase();
      seeds.filter(function (s) { return (S.sf.sector === 'all' || s.sector === S.sf.sector) && (!q || (s.name + ' ' + s.scheme + ' ' + s.aliases.join(' ')).toLowerCase().indexOf(q) >= 0); }).forEach(function (s) {
        var acts = h('div', { 'class': 'actions' });
        if (s.state === 'new') { acts.append(btn('Add', function () { post('/api/seeds/add', { ids: [s.id] }).then(function () { toast('Added ' + s.name); show(); }); }, 'primary small'), btn('Remove', function () { post('/api/seeds/dismiss', { id: s.id }).then(show); }, 'small')); }
        else if (s.state === 'added') acts.append(h('span', { 'class': 'badge conf' }, '\u2713 on your watchlist'));
        else acts.append(h('span', { 'class': 'muted small' }, 'Removed'), btn('Bring back', function () { post('/api/seeds/restore', { id: s.id }).then(show); }, 'small'));
        list.append(h('div', { 'class': 'card', style: s.state === 'dismissed' ? 'opacity:.55' : '' }, h('div', { 'class': 'actions', style: 'justify-content:space-between' },
          h('div', null, h('b', null, s.name), h('div', { 'class': 'muted small' }, s.scheme + ' \u00b7 ' + s.sector),
            s.aliases.length ? h('div', { 'class': 'muted small' }, 'Also: ' + s.aliases.join(', ')) : null, s.note ? h('div', { 'class': 'small' }, s.note) : null,
            ext(s.url, 'Official site \u2197', 'lnk small')), acts)));
      });
    }
    root.append(h('div', { 'class': 'toolbar' }, search), chips, list); drawChips(); fill();
    return root;
  };

  /* ----- sources and settings ----- */
  function fmtSize(n) { return n > 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n > 1e6 ? (n / 1e6).toFixed(1) + ' MB' : n > 1e3 ? Math.round(n / 1e3) + ' KB' : n + ' B'; }
  VIEWS.sources = function () {
    var root = h('div', { 'class': 'view' }), D = S.sources;
    root.append(pageHead('Sources and settings', 'Which databases the radar reads (never writes), and how it behaves.', [
      btn(S.check.running ? 'Checking\u2026' : 'Check for new adverts', function () { runCheck(false); }, 'primary'), btn('Deep check (re-read everything)', function () { runCheck(true); })]));
    if (!D) return root;
    var t = h('table', { 'class': 't' }, h('thead', null, h('tr', null, ['Source', 'Status', 'Size', 'Last read', 'Where'].map(function (x) { return h('th', null, x); }))));
    var tb = h('tbody');
    D.sources.forEach(function (s) {
      var st = !s.found ? h('span', { 'class': 'pill st-closed' }, 'not found') : s.status === 'ok' ? h('span', { 'class': 'pill st-open' }, 'ok') : s.status ? h('span', { 'class': 'pill st-closing-soon', title: s.detail }, s.status) : h('span', { 'class': 'pill st-not-open' }, 'not read yet');
      tb.append(h('tr', null, h('td', null, h('b', null, s.label), h('div', { 'class': 'muted small' }, s.key + ' \u00b7 ' + s.origin)), h('td', null, st), h('td', null, s.found ? fmtSize(s.size) : '\u2014'), h('td', { 'class': 'small' }, s.last_at || '\u2014'), h('td', { 'class': 'small muted', style: 'word-break:break-all' }, s.path)));
    });
    t.append(tb);
    root.append(h('div', { 'class': 'card' }, h('h2', null, 'Job databases (read-only)'), t,
      h('p', { 'class': 'muted small' }, 'A missing database is normal and is simply skipped. Your tool files: scores ' + (D.tools.scores ? 'found' + (D.scored_at ? ' (refreshed ' + D.scored_at + ')' : '') : 'not found') + ', shortlist ' + (D.tools.shortlist ? 'found' : 'not found') + ', application desk ' + (D.tools.desk ? 'found' : 'not found') + '.')));
    var r = S.check.result;
    if (r) root.append(h('div', { 'class': 'card' }, h('h2', null, 'Last check from this page'),
      h('div', { 'class': 'muted small' }, r.at + ' \u00b7 ' + r.elapsed + 's \u00b7 ' + plural(r.new_count, 'new advert')),
      r.conflicts && r.conflicts.length ? h('div', { 'class': 'note', style: 'margin-top:8px' }, 'Name clashes on your watchlist: ' + r.conflicts.join('; ')) : null,
      h('table', { 'class': 't' }, h('tbody', null, r.sources.map(function (s) { return h('tr', null, h('td', null, s.label), h('td', null, s.status), h('td', null, s.mode), h('td', null, s.scanned + ' rows read')); })))));
    var s = D.settings, f = h('form', { 'class': 'grid3' });
    function num(name, label, hint) { return field(label, h('input', { type: 'number', name: name, min: 1, max: 365, value: s[name] }), hint); }
    f.append(num('close_days', 'Alert when closing within (days)'), num('open_days', 'Alert when opening within (days)'), num('expect_days', 'Alert on estimated openings within (days)'),
      h('label', { 'class': 'check' }, h('input', { type: 'checkbox', name: 'notify', checked: !!s.notify }), h('span', null, 'macOS notification when I run ', h('code', null, 'python radar.py check'), ' (Mac only, off by default)')),
      h('div', null, btn('Save settings', null, 'primary', 'submit')));
    f.addEventListener('submit', function (ev) {
      ev.preventDefault(); var fd = new FormData(f);
      post('/api/settings', { close_days: fd.get('close_days'), open_days: fd.get('open_days'), expect_days: fd.get('expect_days'), notify: fd.get('notify') ? 1 : 0 })
        .then(function () { toast('Saved.'); show(); }).catch(function (e) { toast(e.message, 'err'); });
    });
    root.append(h('div', { 'class': 'card' }, h('h2', null, 'Alert settings'), f));
    var out = h('div');
    var file = h('input', { type: 'file', accept: '.csv,text/csv,text/plain', onchange: function (ev) {
      var fl = ev.target.files[0]; if (!fl) return;
      fl.text().then(function (text) { return post('/api/import', { csv: text }); }).then(function (r) {
        out.replaceChildren(h('div', { 'class': 'note info' }, 'Added ' + r.added + ', updated ' + r.updated + ', skipped ' + r.skipped + '.'), r.messages.length ? h('ul', { 'class': 'small' }, r.messages.map(function (m) { return h('li', null, m); })) : null);
        show();
      }).catch(function (e) { out.replaceChildren(h('div', { 'class': 'note bad' }, e.message)); });
    } });
    root.append(h('div', { 'class': 'card' }, h('h2', null, 'Import or export the watchlist'),
      h('p', { 'class': 'muted small' }, 'Columns: name (required), aliases (separate with ;), sector, scheme, cycle_year, opens, closes (YYYY-MM-DD), source_url, confidence (confirmed / advert / estimate), notes. Dates in any other format are left blank, never guessed.'),
      h('div', { 'class': 'actions' }, file, h('a', { 'class': 'btn', href: '/api/export.csv', download: 'radar-watchlist.csv' }, 'Export CSV')), out));
    root.append(h('div', { 'class': 'card' }, h('h2', null, 'How the radar decides'),
      h('ul', { 'class': 'small muted' },
        h('li', null, 'An advert is proposed when its company name equals a watched name or spelling (ignoring Ltd, LLP, plc, UK, Group and similar endings) and its title has words like graduate, scheme, programme, trainee, junior - or your scoring tool says level Graduate or Trainee.'),
        h('li', null, 'A job is closed if its closing date has passed, or if the site keeps a latest-list table and the job is missing from it.'),
        h('li', null, 'Estimates (expected opening dates) use only dates you confirmed or took from adverts, and always list their evidence.'))));
    return root;
  };

  /* ----- add from a job / from a company ----- */
  VIEWS.job = function () {
    var root = h('div', { 'class': 'view' }), j = S.job;
    root.append(pageHead('Add to radar', 'Nothing is saved until you press the button.'));
    if (S.jobErr || !j) { root.append(h('div', { 'class': 'note bad' }, S.jobErr || 'Advert not found.'), btn('Go to the watchlist', function () { go('watchlist'); })); return root; }
    root.append(h('div', { 'class': 'card' }, h('h3', { style: 'margin:0 0 4px' }, j.title || '(no title)'), h('div', { 'class': 'muted' }, j.company + ' \u00b7 ' + j.site_label + (j.location ? ' \u00b7 ' + j.location : '')),
      h('div', { 'class': 'meta', style: 'margin-top:8px' }, h('span', null, 'Posted ' + (j.posted ? fmt(j.posted) : 'unknown')), h('span', null, j.closing ? 'Closes ' + fmt(j.closing) : 'No closing date'),
        j.score ? h('span', { 'class': 'pill band-' + (j.score.band || 'No') }, (j.score.band || '') + ' ' + j.score.score) : h('span', { 'class': 'pill band-none' }, 'not scored'),
        j.desk_status ? h('span', { 'class': 'badge adv' }, 'desk: ' + j.desk_status) : null, ext(j.url, 'Open advert \u2197'))));
    var err = h('div', { 'class': 'note bad', hidden: true }), f = h('form', { 'class': 'card stack' });
    function inp(n, t, v) { return h('input', { type: t || 'text', name: n, value: v || '' }); }
    f.append(h('h2', null, 'Watchlist entry'), err,
      h('div', { 'class': 'grid2' }, field('Employer', inp('name', 'text', j.company)), field('Scheme name', inp('scheme', 'text', j.title))),
      h('div', { 'class': 'grid3' }, field('Opens (posted date)', inp('opens', 'date', j.posted), 'Blank = unknown'), field('Closes', inp('closes', 'date', j.closing), 'Blank = unknown'),
        field('How sure', h('select', { name: 'confidence', value: (j.posted || j.closing) ? 'advert' : 'estimate' }, Object.keys(CONF).map(function (k) { return h('option', { value: k }, CONF[k]); })))),
      field('Notes', h('textarea', { name: 'notes' })), h('div', null, btn('Add to radar', null, 'primary', 'submit')));
    f.addEventListener('submit', function (ev) {
      ev.preventDefault(); var data = Object.fromEntries(new FormData(f)); data.site = j.site; data.job_id = j.job_id;
      post('/api/entries/from_job', data).then(function () { toast('Added to your radar.'); history.replaceState(null, '', '/#watchlist'); S.view = 'watchlist'; show(); })
        .catch(function (e) { err.textContent = e.message; err.hidden = false; });
    });
    root.append(f);
    return root;
  };
  VIEWS.company = function () {
    var root = h('div', { 'class': 'view' }), c = S.company || { name: '', watched: [] };
    root.append(pageHead('Watch this employer', c.name || 'No name given'));
    if (c.watched.length) {
      var box = h('div', { 'class': 'card stack' }, h('h2', null, 'Already on your radar'));
      c.watched.forEach(function (w) { box.append(clickable(h('div', { 'class': 'row', style: 'grid-template-columns:1fr' }, h('b', null, w.name + (w.scheme ? ' \u00b7 ' + w.scheme : '') + (w.cycle_year ? ' (' + w.cycle_year + ')' : ''))), function () { var e = S.entries.filter(function (x) { return x.id === w.id; })[0]; if (e) openEntry(e); })); });
      root.append(box);
    }
    root.append(h('div', { 'class': 'actions' }, c.name ? btn(c.watched.length ? 'Add another scheme for ' + c.name : 'Add ' + c.name + ' to my watchlist', function () { openEntry(null, { name: c.name }); }, 'primary') : null, btn('Go to the watchlist', function () { go('watchlist'); })));
    return root;
  };

  /* ---------- shell ---------- */
  var NAV = [['today', 'Today'], ['watchlist', 'Watchlist'], ['matches', 'Matches'], ['calendar', 'Calendar'], ['insights', 'Insights'], ['seeds', 'Seed list'], ['sources', 'Sources & settings']];
  function renderNav() {
    var nav = $('#nav'); nav.replaceChildren();
    var urgent = S.alerts.filter(function (a) { return a.level === 'urgent' || a.level === 'warn'; }).length;
    NAV.forEach(function (n) {
      var badge = n[0] === 'matches' && S.mcount.unseen ? S.mcount.unseen : n[0] === 'today' && urgent ? urgent : null;
      var a = h('a', { 'class': S.view === n[0] ? 'on' : '', href: '/#' + n[0], onclick: function (ev) { ev.preventDefault(); go(n[0]); } }, h('span', null, n[1]), badge ? h('span', { 'class': 'badge-n' }, badge) : null);
      nav.append(a);
    });
  }
  function renderFoot() {
    var f = $('#sidefoot'); f.replaceChildren();
    if (S.check.running) { f.append(h('div', null, 'Checking ', h('b', null, S.check.current || '\u2026'))); return; }
    if (S.lastCheck) f.append(h('div', null, 'Last check ', h('b', null, S.lastCheck.at.slice(0, 16)), ' \u00b7 ', plural(S.lastCheck.new_count, 'new advert')));
    else f.append(h('div', null, 'No check run yet.'));
    f.append(h('div', { style: 'margin-top:6px;opacity:.8' }, 'Runs only on this computer.'));
  }
  function render() {
    renderNav(); renderFoot();
    var main = $('#main'); main.replaceChildren();
    try { main.append((VIEWS[S.view] || VIEWS.today)()); }
    catch (e) { main.append(h('div', { 'class': 'note bad' }, 'Something went wrong drawing this page: ' + e.message)); }
  }

  window.addEventListener('popstate', route);
  api('/api/check/status').then(function (st) { S.check = st; if (st.running) pollCheck(); }).catch(function () { }).then(route);
})();
