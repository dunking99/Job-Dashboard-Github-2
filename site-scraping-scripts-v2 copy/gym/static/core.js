'use strict';
/* Core: helpers, router, charts, the test runner, Today and Tests pages. All text from outside goes through esc(). */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const main = document.getElementById('main');
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const safeUrl = u => (typeof u === 'string' && /^https?:\/\//i.test(u.trim())) ? u.trim() : '';
const link = (u, t) => safeUrl(u) ? `<a href="${esc(safeUrl(u))}" target="_blank" rel="noopener noreferrer">${esc(t || u)}</a>` : '';
const mmss = s => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const pctText = x => x == null ? '–' : Math.round(x * 100) + '%';
const LET = 'ABCDE';
const PAGES = {};
let AIST = null, timers = [];

async function api(path, body) {
  const opt = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  try {
    const r = await fetch(path, opt);
    let j;
    try { j = await r.json(); } catch (e) { j = {}; }
    if (!r.ok && !j.error) j.error = 'Error ' + r.status;
    return j;
  } catch (e) { return {ok: false, error: 'Could not reach the gym server. Is it still running?'}; }
}
function toast(msg, bad) {
  const t = $('#toast'); t.textContent = msg; t.className = bad ? 'bad' : ''; t.style.display = 'block';
  clearTimeout(toast.h); toast.h = setTimeout(() => { t.style.display = 'none'; }, bad ? 5000 : 2600);
}
function setTimer(fn, ms) { const id = setInterval(fn, ms); timers.push(id); return id; }
function clearTimers() { timers.forEach(clearInterval); timers = []; }
function go(h) { if (location.hash === h) router(); else location.hash = h; }

async function refreshAi() {
  const s = await api('/api/status');
  AIST = s.ai || {};
  $('#aichip').innerHTML = AIST.ready
    ? `<b>AI ready</b><br>${esc(AIST.used_today)} of ${esc(AIST.daily_limit)} requests used today`
    : `<b>AI is off</b><br>${esc(AIST.reason || 'not set up')}.<br>Everything else still works.`;
  return s;
}
function aiConfirm(what, n = 1) {
  if (!AIST || !AIST.ready) { toast('AI is off: ' + ((AIST && AIST.reason) || 'not set up'), true); return false; }
  return confirm(`${what}\n\nThis uses ${n} AI request${n > 1 ? 's' : ''} (${AIST.used_today} of ${AIST.daily_limit} used today). Continue?`);
}
function aiNote(text) { return `<p class="muted small">${AIST && AIST.ready ? esc(text) : 'AI is off, so this button is disabled. ' + esc((AIST && AIST.reason) || '')}</p>`; }
const aiDis = () => (AIST && AIST.ready ? '' : 'disabled');

/* ---------- router ---------- */
function parseHash() {
  const h = location.hash.replace(/^#\/?/, ''), i = h.indexOf('?');
  const route = (i < 0 ? h : h.slice(0, i)) || 'home';
  return {route, q: Object.fromEntries(new URLSearchParams(i < 0 ? '' : h.slice(i + 1)))};
}
async function router() {
  clearTimers();
  const {route, q} = parseHash();
  const nav = {run: 'tests', result: 'tests', company: 'job', drill: 'home', review: 'home'}[route] || route;
  $$('#nav a').forEach(a => a.classList.toggle('on', a.dataset.r === nav));
  try { await (PAGES[route] || PAGES.home)(q); }
  catch (e) { main.innerHTML = `<div class="card warn"><h2>Something went wrong</h2><p>${esc(e && e.message)}</p><a class="btn" href="#/home">Back to Today</a></div>`; }
  window.scrollTo(0, 0);
}
function start() {
  const p = location.pathname.replace(/^\/+|\/+$/g, '');
  if (p && !location.hash) history.replaceState(null, '', '/#/' + p + location.search);
  window.addEventListener('hashchange', router);
  document.addEventListener('keydown', e => {
    if (!T.s || T.locked || /INPUT|TEXTAREA|SELECT/.test((e.target || {}).tagName || '')) return;
    const i = 'abcde'.indexOf(e.key.toLowerCase()), j = '12345'.indexOf(e.key);
    const k = i >= 0 ? i : j;
    if (k >= 0 && k < T.s.questions[T.i].options.length) pick(k);
  });
  refreshAi().then(router);
}

/* ---------- charts and question display ---------- */
function niceMax(v) { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p; }
function chartHtml(d) {
  const W = 580, H = 280, ml = 50, mr = 16, mt = 38, mb = 40, pw = W - ml - mr, ph = H - mt - mb;
  const max = niceMax(Math.max(...d.series.flatMap(s => s.values))), n = d.labels.length, band = pw / n;
  const y = v => mt + ph - (v / max) * ph, colors = ['oklch(0.62 0.22 18)', '#b4570a', '#5b34b5'];
  let g = `<text x="${ml}" y="18" style="font-weight:700">${esc(d.title)}</text>`;
  for (let i = 0; i <= 4; i++) { const v = max * i / 4, yy = y(v); g += `<line class="ax" x1="${ml}" x2="${W - mr}" y1="${yy}" y2="${yy}"/><text x="${ml - 6}" y="${yy + 4}" text-anchor="end">${+v.toFixed(2)}</text>`; }
  d.labels.forEach((l, i) => { g += `<text x="${ml + band * i + band / 2}" y="${H - mb + 18}" text-anchor="middle">${esc(l)}</text>`; });
  if (d.kind === 'bar') {
    d.series[0].values.forEach((v, i) => { const bw = band * .55, x = ml + band * i + (band - bw) / 2; g += `<rect x="${x}" y="${y(v)}" width="${bw}" height="${mt + ph - y(v)}" fill="${colors[0]}" rx="3"/><text x="${x + bw / 2}" y="${y(v) - 5}" text-anchor="middle">${esc(v)}</text>`; });
  } else {
    d.series.forEach((s, k) => {
      const pts = s.values.map((v, i) => [ml + band * i + band / 2, y(v)]);
      g += `<polyline fill="none" stroke="${colors[k]}" stroke-width="2.5" points="${pts.map(p => p.join(',')).join(' ')}"/>`;
      pts.forEach((p, i) => { g += `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="${colors[k]}"/><text x="${p[0]}" y="${p[1] + (k ? 16 : -8)}" text-anchor="middle" style="font-size:11px;fill:${colors[k]}">${esc(s.values[i])}</text>`; });
      g += `<text x="${ml + 230 + k * 120}" y="18" style="fill:${colors[k]};font-weight:700">● ${esc(s.name)}</text>`;
    });
  }
  return `<div class="chartwrap"><svg class="chart" viewBox="0 0 ${W} ${H}" width="${W}" role="img" aria-label="${esc(d.title)}">${g}</svg></div>`;
}
function tableHtml(d) {
  return `<div class="chartwrap"><table class="data"><caption style="text-align:left;font-weight:700;padding:4px 0">${esc(d.title)}</caption><tr>${d.cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr>${d.rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</table>${d.note ? `<div class="muted small">${esc(d.note)}</div>` : ''}</div>`;
}
const dataHtml = d => !d ? '' : d.kind === 'table' ? tableHtml(d) : chartHtml(d);
function qHtml(q, st) {
  st = st || {};
  const opts = q.options.map((o, i) => {
    let cls = 'opt';
    if (st.answer != null) { if (i === st.answer) cls += ' correct'; else if (i === st.picked) cls += ' wrong'; } else if (i === st.picked) cls += ' picked';
    return `<button class="${cls}" data-o="${i}" ${st.locked ? 'disabled' : ''}><span class="l">${LET[i]}</span><span>${esc(o)}</span></button>`;
  }).join('');
  return `${q.ai ? '<span class="chip ai">AI-written, not checked</span>' : ''}<span class="chip">${esc(q.skill)}</span>${q.stem ? `<p class="qstem">${esc(q.stem)}</p>` : ''}${dataHtml(q.data)}<div class="qq">${esc(q.question)}</div>${opts}`;
}
const explHtml = list => `<div class="expl">${(list || []).map(x => `<p>${esc(x)}</p>`).join('')}</div>`;

/* ---------- test runner ---------- */
const T = {s: null, i: 0, picked: [], qStart: 0, t0: 0, locked: false, result: null, finishing: false};
async function startTest(body) {
  const r = await api('/api/test/start', body);
  if (!r.ok) { toast(r.error || 'Could not start the test.', true); return false; }
  Object.assign(T, {s: r, i: 0, picked: [], qStart: Date.now(), t0: Date.now(), locked: false, result: null, finishing: false});
  go('#/run');
  return true;
}
PAGES.drill = async () => { if (!(await startTest({kind: 'drill', level: 2}))) go('#/home'); };
PAGES.review = async () => { if (!(await startTest({kind: 'review', n: 10, level: 2}))) go('#/home'); };
PAGES.run = async () => { if (!T.s) { go('#/tests'); return; } drawQ(); setTimer(tick, 250); };
function drawQ() {
  const s = T.s, q = s.questions[T.i], n = s.questions.length;
  main.innerHTML = `<div class="card"><div class="row sp"><div><span class="chip">${s.mode === 'exam' ? 'Exam mode' : s.kind === 'drill' ? 'Daily drill' : 'Practice mode'}</span> <b>Question ${T.i + 1} of ${n}</b></div>
    <div class="row"><span class="muted small" id="paceTxt"></span><span class="timer" id="clk"></span></div></div>
    <div class="bar" style="margin:10px 0 16px"><i style="width:${T.i / n * 100}%"></i></div>
    <div id="qbox">${qHtml(q, {})}</div><div id="fb"></div>
    <div class="row" style="margin-top:14px" id="skiprow"><button class="btn sm" id="skip">Skip this one</button><span class="muted small">Suggested time: ${q.secs}s <span id="qt"></span> · keys A–E or 1–5 also work</span></div></div>`;
  $$('#qbox .opt').forEach(b => { b.onclick = () => pick(+b.dataset.o); });
  $('#skip').onclick = () => pick(-1);
  T.qStart = Date.now(); T.locked = false; tick();
}
async function pick(choice) {
  if (!T.s || T.locked) return;
  T.locked = true;
  const s = T.s, q = s.questions[T.i], secs = (Date.now() - T.qStart) / 1000;
  const r = await api('/api/test/answer', {session: s.id, index: T.i, choice, secs});
  T.picked[T.i] = choice;
  if (s.mode === 'practice' && r.ok) {
    $('#qbox').innerHTML = qHtml(q, {picked: choice, answer: r.answer, locked: true});
    const verdict = r.score >= .999 ? 'Correct.' : r.score > 0 ? 'Partly right (half marks).' : choice < 0 ? 'Skipped.' : 'Not quite.';
    $('#fb').innerHTML = `<div class="expl"><p><b>${verdict}</b> You took ${Math.round(secs)}s; suggested ${q.secs}s.</p></div>${explHtml(r.explanation)}
      ${r.ai ? '<div class="row" style="margin-top:8px"><button class="btn sm danger" id="flag">This question is wrong</button></div>' : ''}
      <div class="row" style="margin-top:12px"><button class="btn primary" id="next">${T.i + 1 < s.questions.length ? 'Next question' : 'Finish and see results'}</button></div>`;
    $('#skiprow').style.display = 'none';
    if (r.ai) $('#flag').onclick = async () => { await api('/api/ai/flag', {id: r.ai_row}); toast('Thanks. That question will not be used again.'); $('#flag').disabled = true; };
    $('#next').onclick = advance;
  } else {
    if (!r.ok) toast(r.error || 'That answer was not counted.', true);
    advance();
  }
}
function advance() { if (!T.s) return; if (T.i + 1 >= T.s.questions.length) { finishTest(); return; } T.i++; drawQ(); }
function tick() {
  const clk = $('#clk');
  if (!T.s || !clk) return;
  const s = T.s, el = (Date.now() - T.t0) / 1000;
  if (s.limit) {
    const left = s.limit - el;
    clk.textContent = mmss(left); clk.classList.toggle('low', left < 60);
    if (left <= 0) { toast("Time's up."); finishTest(); return; }
    const done = T.i / s.questions.length, used = el / s.limit;
    $('#paceTxt').textContent = used > done + .15 ? 'Behind pace: move faster' : used < done - .15 ? 'Ahead of pace' : 'On pace';
  } else clk.textContent = mmss(el);
  const qt = $('#qt'), q = s.questions[T.i], qe = (Date.now() - T.qStart) / 1000;
  if (qt) qt.textContent = `· ${Math.round(qe)}s so far` + (qe > q.secs * 1.3 ? ' (over time: consider moving on)' : '');
}
async function finishTest() {
  if (!T.s || T.finishing) return;
  T.finishing = true;
  const r = await api('/api/test/finish', {session: T.s.id});
  T.finishing = false;
  if (!r.ok) { toast(r.error || 'Could not finish.', true); return; }
  T.result = r; T.s = null; go('#/result');
}
PAGES.result = async () => {
  const r = T.result;
  if (!r) { go('#/tests'); return; }
  const kinds = Object.entries(r.by_kind).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v.answered}/${v.n}</td><td>${v.answered ? Math.round(v.score / v.answered * 100) + '%' : '–'}</td><td>${v.answered ? Math.round(v.secs / v.answered) + 's' : '–'} (suggested ${Math.round(v.expected / v.n)}s)</td></tr>`).join('');
  const items = r.items.map(it => {
    const mark = it.late ? '⏱ late' : it.score == null ? '– not answered' : it.score >= .999 ? '✓' : it.score > 0 ? '½' : '✗';
    return `<details class="card" style="padding:12px 16px;margin-bottom:10px"><summary><b>${it.i + 1}.</b> ${esc(it.q.skill)} <span class="muted">${esc(mark)}${it.secs != null ? ' · ' + Math.round(it.secs) + 's' : ''}</span></summary>
      ${qHtml(it.q, {picked: it.choice, answer: it.answer, locked: true})}${explHtml(it.explanation)}
      ${it.ai ? `<button class="btn sm danger" data-flag="${esc(it.ai_row)}">This question is wrong</button>` : ''}</details>`;
  }).join('');
  main.innerHTML = `<h1>Results</h1><div class="grid3"><div class="card tint"><div class="muted small">Score</div><div class="big">${r.pct}%</div><div class="muted small">${r.score} of ${r.n} marks</div></div>
    <div class="card"><div class="muted small">Answered</div><div class="big">${r.answered}/${r.n}</div><div class="muted small">${r.mode === 'exam' ? 'Exam mode' : 'Practice mode'}</div></div>
    <div class="card"><div class="muted small">Time on answers</div><div class="big">${mmss(r.secs)}</div><div class="muted small">${r.limit ? 'Limit ' + mmss(r.limit) : 'No limit'}</div></div></div>
    <div class="card" style="margin-top:18px"><h2>Pace coaching</h2>${r.pace.length ? r.pace.map(p => `<p>${esc(p)}</p>`).join('') : '<p class="muted">Answer a few more questions of each type to get pace advice.</p>'}
    <table class="plain"><tr><th>Type</th><th>Answered</th><th>Accuracy</th><th>Average time</th></tr>${kinds}</table></div>
    <p class="muted">Missed questions have been added to your spaced-repetition review: they come back after a day, then at growing gaps.</p>
    <div class="row" style="margin:12px 0"><a class="btn primary" href="#/tests">Another test</a><a class="btn" href="#/review">Review missed questions</a><a class="btn" href="#/home">Back to Today</a></div>
    <h2>Every question, with explanations</h2>${items}`;
  $$('[data-flag]').forEach(b => { b.onclick = async () => { await api('/api/ai/flag', {id: +b.dataset.flag}); toast('Thanks. That question will not be used again.'); b.disabled = true; }; });
};

/* ---------- Today ---------- */
PAGES.home = async () => {
  const h = await api('/api/home');
  if (h.error) { main.innerHTML = `<div class="card warn">${esc(h.error)}</div>`; return; }
  AIST = h.ai || AIST;
  const hr = new Date().getHours(), greet = hr < 12 ? 'Good morning' : hr < 18 ? 'Good afternoon' : 'Good evening';
  const nx = h.next;
  const nextCard = nx
    ? `<div class="stat">${nx.days_left === 0 ? 'Today' : nx.days_left === 1 ? 'Tomorrow' : 'In ' + nx.days_left + ' days'}</div><div>${esc(nx.company || 'Interview')} ${nx.role ? '· ' + esc(nx.role) : ''}</div><a href="#/dates" class="btn sm" style="margin-top:10px">See your plan</a>`
    : `<div class="muted">No interview date yet.</div><a href="#/dates" class="btn sm" style="margin-top:10px">Add a date</a>`;
  const wk = h.week;
  main.innerHTML = `<h1>${greet}.</h1>
  <div class="card hero"><div class="row sp"><div><h2 style="color:#fff">Today's practice</h2><p class="muted" style="margin:0">${h.drill_done ? '✓ Daily drill done. Nice work.' : 'Five minutes: a few numbers, words and judgement calls, plus anything you got wrong before.'}</p></div>
    <div class="row"><a class="btn primary" href="#/drill">${h.drill_done ? 'Another drill' : 'Start the 5-minute drill'}</a>${h.due ? `<a class="btn" href="#/review">Review ${h.due} missed</a>` : ''}</div></div></div>
  <div class="grid3"><div class="card"><div class="muted small">Next interview</div>${nextCard}</div>
    <div class="card"><div class="muted small">Last 7 days</div><div class="stat">${wk.n ? Math.round(wk.acc * 100) + '%' : '–'}</div><div class="muted small">${wk.n} questions answered</div></div>
    <div class="card"><div class="muted small">Practice streak</div><div class="stat">${h.streak} day${h.streak === 1 ? '' : 's'}</div><div class="muted small">${h.streak ? 'Keep it going today' : 'Start one today'}</div></div></div>
  ${h.auto.length ? `<div class="card warn" style="margin-top:18px"><h3>Applications marked “interview”</h3><p class="small muted">These came from your application desk. Add a date to get a countdown plan.</p>${h.auto.map(a => `<div class="rec"><span>${esc(a.company || a.job_id)} ${a.role ? '· ' + esc(a.role) : ''}</span><a class="btn sm" href="#/dates?prefill=${encodeURIComponent(a.job_key)}">Set a date</a></div>`).join('')}</div>` : ''}
  <div class="card" style="margin-top:18px"><h2>What to practise next</h2>${h.recs.length ? h.recs.map(r => `<div class="rec"><div><b>${esc(r.label)}</b><div class="muted small">${esc(r.why)}</div></div><a class="btn sm primary" href="${esc(r.link)}">Go</a></div>`).join('') : '<p class="muted">You are all caught up. Try a mock interview.</p>'}</div>
  <h2 style="margin-top:24px">Quick start</h2><div class="grid3">
  ${[['#/tests?kind=numerical', 'Numerical reasoning', 'Tables, charts, percentages'], ['#/tests?kind=verbal', 'Verbal reasoning', 'True, False, Cannot say'], ['#/tests?kind=sjt', 'Situational judgement', 'What would you do?'], ['#/tests?kind=logical', 'Logical reasoning', 'Series, deduction, ordering'], ['#/mock', 'Mock interview', 'Timed, one question at a time'], ['#/job', 'Practise for a job', 'Questions built from the advert']].map(c => `<a class="card" style="text-decoration:none;color:inherit" href="${c[0]}"><h3>${c[1]}</h3><span class="muted small">${c[2]}</span></a>`).join('')}</div>`;
};

/* ---------- Tests setup ---------- */
PAGES.tests = async q => {
  const o = await api('/api/test/options');
  const kinds = [['numerical', 'Numerical reasoning', 'Tables and charts: percentages, ratios, currency, growth'], ['verbal', 'Verbal reasoning', 'Read a passage: True, False or Cannot say'],
    ['sjt', 'Situational judgement', 'Pick the most effective response'], ['logical', 'Logical reasoning', 'Number series, deduction, ordering, codes'], ['mixed', 'Mixed test', 'A bit of each']];
  const kind0 = kinds.some(k => k[0] === q.kind) ? q.kind : 'numerical';
  main.innerHTML = `<h1>Online tests</h1><p class="muted">Numerical and logical questions are generated by code, with answers worked out by code, so they never repeat exactly. Verbal and judgement questions come from a bank written for this app (${o.bank.verbal} verbal statements, ${o.bank.sjt} scenarios); unseen ones are used first.</p>
  <div class="card"><h3>1. Type</h3><div class="row">${kinds.map(k => `<label class="pill"><input type="radio" name="kind" value="${k[0]}" ${k[0] === kind0 ? 'checked' : ''}>${esc(k[1])}</label>`).join('')}</div><p class="muted small" id="kdesc"></p>
  <h3 style="margin-top:14px">2. Mode</h3><div class="row"><label class="pill"><input type="radio" name="mode" value="practice" ${q.mode !== 'exam' ? 'checked' : ''}>Practice: explanation after every question</label><label class="pill"><input type="radio" name="mode" value="exam" ${q.mode === 'exam' ? 'checked' : ''}>Exam: timed, no feedback until the end</label></div>
  <h3 style="margin-top:14px">3. Details</h3><div class="row"><div><label for="n">Questions</label><input id="n" type="number" min="1" max="40" value="${esc(q.n || 10)}" style="width:90px"></div>
  <div><label for="lvl">Difficulty</label><select id="lvl"><option value="1">Easier</option><option value="2" selected>Standard</option><option value="3">Harder</option></select></div>
  <div id="genbox"><label for="gen">Topic</label><select id="gen"></select></div>
  <div><label for="mins">Time limit (minutes)</label><input id="mins" type="number" min="1" max="180" placeholder="automatic" style="width:130px"></div></div>
  <label class="inl" style="margin-top:12px"><input type="checkbox" id="ai"> Include my saved AI-written extra questions (verbal and judgement) <span class="muted small">(${o.ai_questions.verbal + o.ai_questions.sjt} saved)</span></label>
  <div class="row" style="margin-top:16px"><button class="btn primary" id="go">Start</button><span class="muted small" id="hint"></span></div></div>
  <div class="card"><h3>AI-written extra questions (optional)</h3><p class="small muted">The built-in bank is written by hand. If you want more variety, the AI helper can write extra verbal or judgement questions. They are labelled “AI-written, not checked”, may be wrong, and every one has a “this question is wrong” button. Numbers questions are never written by AI.</p>
  <div class="row"><select id="vt">${o.v_topics.map((t, i) => `<option value="${i}">${esc(t)}</option>`).join('')}</select><button class="btn" id="mkv" ${aiDis()}>Write 1 verbal passage (1 request)</button></div>
  <div class="row" style="margin-top:8px"><select id="st">${o.s_topics.map((t, i) => `<option value="${i}">${esc(t)}</option>`).join('')}</select><button class="btn" id="mks" ${aiDis()}>Write 1 judgement question (1 request)</button></div>
  <p class="small muted" id="aimsg"></p></div>`;
  const val = n => { const e = document.querySelector(`input[name=${n}]:checked`); return e ? e.value : ''; };
  const fill = () => {
    const k = val('kind'), d = kinds.find(x => x[0] === k);
    $('#kdesc').textContent = d[2];
    const gens = o.gens.filter(g => g.kind === k);
    $('#genbox').style.display = gens.length ? '' : 'none';
    $('#gen').innerHTML = '<option value="">Any topic</option>' + gens.map(g => `<option value="${esc(g.id)}">${esc(g.label)}</option>`).join('');
    if (q.gen && gens.some(g => g.id === q.gen)) $('#gen').value = q.gen;
    const m = val('mode'); $('#hint').textContent = m === 'exam' ? 'Exam mode: the clock runs for the whole test, and late answers do not count.' : 'Practice mode: no time limit; pace is shown.';
  };
  $$('input[name=kind],input[name=mode]').forEach(e => { e.onchange = fill; });
  fill();
  $('#go').onclick = () => startTest({kind: val('kind'), mode: val('mode'), n: +$('#n').value || 10, level: +$('#lvl').value, gen: $('#gen').value || undefined, include_ai: $('#ai').checked, minutes: +$('#mins').value || undefined});
  const mk = (kind, sel, label) => async () => {
    if (!aiConfirm(`Write one ${label} question with AI?`)) return;
    $('#aimsg').textContent = 'Asking the AI helper… this can take up to a minute.';
    const r = await api('/api/ai/extra', {kind, topic: +$(sel).value, confirm: true});
    await refreshAi();
    $('#aimsg').textContent = r.ok ? 'Saved. Tick “include my saved AI-written extras” to use it.' : 'The AI could not do that: ' + (r.error || 'unknown problem') + '. Nothing was saved.';
  };
  $('#mkv').onclick = mk('verbal', '#vt', 'verbal reasoning');
  $('#mks').onclick = mk('sjt', '#st', 'judgement');
};
