'use strict';
/* Pages: interviews, mock, job practice, examples, dates, progress, assessment centre, crib sheet, data. */
const cleanups = [];
{ const base = clearTimers; clearTimers = () => { base(); cleanups.splice(0).forEach(f => { try { f(); } catch (e) { /* ignore */ } }); }; }

let IB = null, JOB = null;
async function loadIB() { if (!IB) IB = await api('/api/interview/bank'); return IB; }
const chips = (l, cls) => (l || []).map(x => `<span class="chip ${cls || ''}">${esc(x)}</span>`).join('');
const TYPE_LABEL = t => ((IB && IB.types.find(x => x.key === t)) || {label: t}).label;
const fmtWhen = w => { if (!w) return ''; const d = new Date(w.length > 10 ? w : w + 'T12:00:00'); return d.toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}) + (w.length > 10 ? ', ' + w.slice(11, 16) : ''); };
const countdown = n => n == null ? '' : n < 0 ? Math.abs(n) + ' day(s) ago' : n === 0 ? 'today' : n === 1 ? 'tomorrow' : 'in ' + n + ' days';
const hl = (line, kw) => { if (!kw) return esc(line); const i = line.toLowerCase().indexOf(kw.toLowerCase()); return i < 0 ? esc(line) : esc(line.slice(0, i)) + '<mark>' + esc(line.slice(i, i + kw.length)) + '</mark>' + esc(line.slice(i + kw.length)); };
const hash = s => { let h = 5381; for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0; return (h >>> 0).toString(16); };
const rubricHtml = () => `<details open class="small"><summary><b>Marking rubric</b> (what good looks like)</summary><table class="plain">${IB.rubric.map(r => `<tr><td><b>${esc(r.label)}</b></td><td>${esc(r.desc)}</td></tr>`).join('')}</table></details>`;

/* ---------- recording (audio or video, replayed in this tab only; no speech recognition) ---------- */
function recorderHtml() {
  return `<div class="card tint noprint" style="padding:12px 16px"><div class="row"><b>Record yourself (optional)</b><button class="btn sm" data-rec="audio">● Audio</button><button class="btn sm" data-rec="video">● Video</button><button class="btn sm" data-rec="stop" disabled>■ Stop</button><span class="muted small" data-recst></span></div><div data-recout></div>
  <p class="muted small" style="margin:6px 0 0">Recorded and replayed only in this browser tab. It is not uploaded or saved by the gym and is lost when you leave, unless you press Download. No speech recognition is used.</p></div>`;
}
function wireRecorder(root) {
  let mr = null, stream = null, chunks = [];
  const st = $('[data-recst]', root), out = $('[data-recout]', root), stop = $('[data-rec=stop]', root);
  const cleanup = () => { if (stream) stream.getTracks().forEach(t => t.stop()); stream = null; };
  $$('[data-rec=audio],[data-rec=video]', root).forEach(b => {
    b.onclick = async () => {
      if (!navigator.mediaDevices || !window.MediaRecorder) { toast('This browser cannot record here.', true); return; }
      try { stream = await navigator.mediaDevices.getUserMedia(b.dataset.rec === 'video' ? {audio: true, video: true} : {audio: true}); }
      catch (e) { toast('Could not use the microphone or camera: ' + e.name, true); return; }
      chunks = []; mr = new MediaRecorder(stream);
      mr.ondataavailable = e => chunks.push(e.data);
      mr.onstop = () => {
        const isV = b.dataset.rec === 'video', url = URL.createObjectURL(new Blob(chunks, {type: mr.mimeType || 'video/webm'}));
        out.innerHTML = (isV ? `<video controls src="${url}" style="max-width:100%;max-height:260px"></video>` : `<audio controls src="${url}"></audio>`) + `<div><a class="btn sm" href="${url}" download="my-answer.webm">Download</a></div>`;
        cleanup(); st.textContent = 'Recorded. Play it back below.'; stop.disabled = true;
      };
      mr.start(); st.textContent = 'Recording…'; stop.disabled = false;
    };
  });
  stop.onclick = () => { if (mr && mr.state !== 'inactive') mr.stop(); };
  cleanups.push(() => { if (mr && mr.state !== 'inactive') mr.stop(); cleanup(); });
}

/* ---------- feedback card: code checks, self-marking, optional AI ---------- */
function aiBlock(ai) {
  const s = ai.scores || {};
  return `<div class="card tint" style="margin-top:10px"><span class="chip ai">AI feedback: a small model, it can be wrong</span>
  <div class="row" style="margin:6px 0">${IB.rubric.map(r => `<span class="chip">${esc(r.label)} ${esc(s[r.key])}/5</span>`).join('')}</div>
  ${ai.strengths.length ? `<p><b>Strengths</b></p><ul>${ai.strengths.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
  ${ai.improvements.length ? `<p><b>To improve</b></p><ul>${ai.improvements.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
  <p><b>Follow-up question to practise:</b> ${esc(ai.followup)}</p></div>`;
}
function fbHtml(a) {
  const checks = a.checks ? `<h4 style="margin:6px 0">Quick checks (counted by code, not AI)</h4>${a.checks.map(c => `<div class="check ${c.ok ? 'ok' : 'no'}"><span class="m">${c.ok ? '✓' : '!'}</span><span><b>${esc(c.label)}:</b> ${esc(c.detail)}</span></div>`).join('')}` : '';
  const sc = a.self_scores || {};
  return `<div class="card" data-fb="${esc(a.id)}" style="margin-top:14px">${checks}${rubricHtml()}
  <h4 style="margin:10px 0 4px">Mark yourself, 1 (weak) to 5 (strong)</h4><div class="row">${IB.rubric.map(r => `<label class="inl">${esc(r.label)} <select data-self="${esc(r.key)}"><option value="">–</option>${[1, 2, 3, 4, 5].map(n => `<option ${sc[r.key] === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`).join('')}<button class="btn sm" data-saveself>Save my marks</button></div>
  <div data-aiout>${a.ai ? aiBlock(a.ai) : ''}</div>
  <div class="row" style="margin-top:10px"><button class="btn sm" data-ai ${aiDis()}>Get AI feedback (1 request). This sends the question and my answer to the AI service.</button></div></div>`;
}
function wireFb(root, a) {
  const box = $(`[data-fb="${a.id}"]`, root);
  if (!box) return;
  $('[data-saveself]', box).onclick = async () => {
    const sc = {};
    for (const s of $$('[data-self]', box)) { if (!s.value) { toast('Mark all four criteria first.', true); return; } sc[s.dataset.self] = +s.value; }
    const r = await api('/api/answer/self', {id: a.id, scores: sc});
    toast(r.ok ? 'Marks saved.' : r.error, !r.ok);
  };
  const btn = $('[data-ai]', box);
  btn.onclick = async () => {
    if (!aiConfirm('Send this question and your written answer to the AI service for feedback?')) return;
    btn.disabled = true; btn.textContent = 'Asking the AI… (up to a minute)';
    const r = await api('/api/ai/feedback', {id: a.id, confirm: true});
    await refreshAi();
    if (r.ok) { $('[data-aiout]', box).innerHTML = aiBlock(r.feedback); btn.remove(); }
    else { toast('AI feedback did not work: ' + r.error, true); btn.disabled = false; btn.textContent = 'Try AI feedback again'; }
  };
}

/* ---------- answer panel (typed answer, timer, recording, checks) ---------- */
function answerPanelHtml(q) {
  return `<div class="card" data-ap><h3>${esc(q.q)}</h3><div data-sug class="small muted">Looking for examples you could use…</div>
  <details class="small" style="margin:8px 0"><summary>Tip: what a strong answer covers</summary><p>${esc(q.tip || 'Answer directly, give a specific example, and finish with the result and what you learned.')}</p></details>
  <textarea data-text placeholder="Type your answer as you would say it…"></textarea>
  <div class="row sp"><span class="muted small" data-wc>0 words</span><span class="timer" data-clock>0:00</span></div>
  ${recorderHtml()}<div class="row" style="margin-top:10px"><button class="btn primary" data-save>Save and check my answer</button></div><div data-fbout></div></div>`;
}
async function wireAnswerPanel(root, q, ctx) {
  ctx = ctx || {};
  const t0 = Date.now(), ta = $('[data-text]', root);
  ta.oninput = () => { $('[data-wc]', root).textContent = (ta.value.trim() ? ta.value.trim().split(/\s+/).length : 0) + ' words (aim for 150 to 250)'; };
  const clock = setTimer(() => { const c = $('[data-clock]', root); if (c) c.textContent = mmss((Date.now() - t0) / 1000); }, 500);
  wireRecorder(root);
  api(`/api/examples/suggest?q=${encodeURIComponent(q.q)}&skills=${encodeURIComponent((q.skills || []).join(','))}`).then(s => {
    const el = $('[data-sug]', root);
    if (!el) return;
    el.innerHTML = (s.suggestions && s.suggestions.length ? `<b>Examples you could use:</b> ${s.suggestions.map(e => `“${esc(e.title)}” <span class="muted">(${esc(e.why)})</span>`).join('; ')}. ` : '<b>You have no saved example for this yet.</b> ')
      + (s.missing && s.missing.length ? `No example covers: ${chips(s.missing, 'bad')} <a href="#/examples">Add one</a>` : '');
  });
  $('[data-save]', root).onclick = async () => {
    const text = ta.value.trim();
    if (!text) { toast('Write something first.', true); return; }
    const secs = (Date.now() - t0) / 1000;
    const r = await api('/api/answer/save', {qtype: q.type, qid: q.id, question: q.q, answer: text, secs, prep_secs: ctx.prep || 0, job_key: ctx.job_key || ''});
    if (!r.ok) { toast(r.error || 'Could not save', true); return; }
    clearInterval(clock);
    $('[data-save]', root).disabled = true; $('[data-save]', root).textContent = 'Saved ✓';
    $('[data-fbout]', root).innerHTML = fbHtml({id: r.id, checks: r.checks});
    wireFb(root, {id: r.id});
    if (ctx.onSaved) ctx.onSaved(r);
  };
}

/* ---------- interview questions ---------- */
PAGES.interview = async q => {
  const ib = await loadIB(), type = ib.types.some(t => t.key === q.type) ? q.type : ib.types[0].key;
  const list = ib.questions.filter(x => x.type === type);
  main.innerHTML = `<h1>Interview questions</h1><p class="muted">Pick a question, type your answer as you would say it, then check it against the rubric. Real examples beat clever phrasing.</p>
  <div class="tabs">${ib.types.map(t => `<a class="tab ${t.key === type ? 'on' : ''}" href="#/interview?type=${t.key}" style="text-decoration:none">${esc(t.label)}</a>`).join('')}</div>
  <p class="muted small">${esc(ib.types.find(t => t.key === type).desc)} Commercial awareness questions never rely on invented news: choose things you have genuinely followed.</p>
  <div id="panel"></div>
  ${list.map(x => `<div class="card" style="padding:14px 18px"><div class="row sp"><div><b>${esc(x.q)}</b><div>${chips(x.skills)}${x.answered ? `<span class="muted small">answered ${x.answered}×</span>` : ''}</div></div><button class="btn sm primary" data-p="${esc(x.id)}">Practise</button></div></div>`).join('')}
  <h2 style="margin-top:24px">My past answers</h2><div id="past" class="muted">Loading…</div>`;
  $$('[data-p]').forEach(b => {
    b.onclick = () => {
      const x = ib.questions.find(y => y.id === b.dataset.p), panel = $('#panel');
      clearTimers();
      panel.innerHTML = answerPanelHtml(x);
      wireAnswerPanel(panel, x, {});
      panel.scrollIntoView({behavior: 'smooth', block: 'start'});
    };
  });
  const a = await api('/api/answers?limit=40');
  $('#past').innerHTML = a.answers.length ? a.answers.map(r => pastHtml(r)).join('') : 'Nothing saved yet.';
  $$('[data-del]').forEach(b => { b.onclick = async () => { if (confirm('Delete this answer?')) { await api('/api/answer/delete', {id: +b.dataset.del}); router(); } }; });
};
function pastHtml(r) {
  const s = r.self_scores, mark = s ? Math.round(Object.values(s).reduce((x, y) => x + y, 0) / Object.keys(s).length * 10) / 10 : null;
  return `<details class="card" style="padding:10px 16px;margin-bottom:8px"><summary>${esc(r.at.slice(0, 10))} · <b>${esc(r.question.slice(0, 90))}</b> ${mark ? `<span class="chip">self ${mark}/5</span>` : ''}${r.ai ? '<span class="chip ai">AI feedback</span>' : ''}</summary>
  <p style="white-space:pre-wrap">${esc(r.answer)}</p>${r.ai ? aiBlock(r.ai) : ''}<button class="btn sm danger" data-del="${esc(r.id)}">Delete</button></details>`;
}

/* ---------- mock interview ---------- */
PAGES.mock = async q => {
  const ib = await loadIB();
  const hasJob = JOB && JOB.questions && JOB.questions.length;
  main.innerHTML = `<h1>Mock interview</h1><p class="muted">One question at a time. You get preparation time, then answer time. Type your answer; optionally record yourself to replay. No speech recognition is used.</p>
  <div class="card"><h3>Questions</h3>${hasJob ? `<label class="pill"><input type="radio" name="src" value="job" ${q.src === 'job' ? 'checked' : ''}>From the job I am preparing for (${esc(JOB.title || 'job')}, ${JOB.questions.length} questions)</label> <label class="pill"><input type="radio" name="src" value="bank" ${q.src === 'job' ? '' : 'checked'}>From the question bank</label>` : ''}
  <div id="typebox" style="margin-top:8px">${ib.types.map(t => `<label class="pill" style="margin:3px"><input type="checkbox" value="${t.key}" ${['motivation', 'competency', 'strengths'].includes(t.key) ? 'checked' : ''}>${esc(t.label)}</label>`).join('')}</div>
  <div class="row" style="margin-top:12px"><div><label for="mn">Number of questions</label><input id="mn" type="number" min="1" max="20" value="5" style="width:90px"></div>
  <div><label for="mp">Preparation (seconds)</label><input id="mp" type="number" min="0" max="300" value="60" style="width:110px"></div>
  <div><label for="ma">Answer time (seconds)</label><input id="ma" type="number" min="30" max="600" value="120" style="width:110px"></div></div>
  <div class="row" style="margin-top:14px"><button class="btn primary" id="mgo">Start the mock interview</button></div></div>`;
  $('#mgo').onclick = async () => {
    const srcEl = document.querySelector('input[name=src]:checked'), useJob = srcEl && srcEl.value === 'job';
    const n = Math.max(1, Math.min(20, +$('#mn').value || 5));
    let qs;
    if (useJob) qs = JOB.questions.slice(0, n).map((x, i) => ({id: 'job:' + i, type: x.qtype, q: x.question, tip: x.line ? 'This question came from the advert line: ' + x.line : '', skills: x.skill ? [x.skill] : []}));
    else {
      const types = $$('#typebox input:checked').map(e => e.value).join(',');
      qs = (await api(`/api/interview/pick?types=${types}&n=${n}`)).questions;
    }
    if (!qs || !qs.length) { toast('No questions to ask.', true); return; }
    runMock({qs, prep: Math.max(0, +$('#mp').value || 0), ans: Math.max(30, +$('#ma').value || 120), results: [], i: 0, job_key: useJob ? JOB.job_key || '' : ''});
  };
};
function runMock(M) {
  clearTimers();
  if (M.i >= M.qs.length) return mockSummary(M);
  const q = M.qs[M.i];
  let phase = M.prep > 0 ? 'prep' : 'answer', left = phase === 'prep' ? M.prep : M.ans, t0 = Date.now();
  const draw = () => {
    main.innerHTML = `<div class="card"><div class="row sp"><b>Question ${M.i + 1} of ${M.qs.length}</b><span class="chip">${esc(TYPE_LABEL(q.type))}</span></div>
    <h2 style="margin-top:10px">${esc(q.q)}</h2>
    ${phase === 'prep' ? `<p class="muted">Preparation time. Think about your example and your structure. You cannot type yet.</p><div class="row sp"><span class="timer" id="mclk"></span><button class="btn primary" id="mgo2">I am ready: start answering</button></div>`
      : `<textarea id="mta" placeholder="Type your answer as you would say it…"></textarea><div class="row sp"><span class="muted small" id="mwc">0 words</span><span class="timer" id="mclk"></span></div>${recorderHtml()}
      <div class="row" style="margin-top:10px"><button class="btn primary" id="mdone">Finish this answer</button><button class="btn" id="mskip">Skip</button></div>`}</div>`;
    if (phase === 'prep') $('#mgo2').onclick = () => { phase = 'answer'; left = M.ans; t0 = Date.now(); draw(); };
    else {
      const ta = $('#mta'); ta.focus();
      ta.oninput = () => { $('#mwc').textContent = (ta.value.trim() ? ta.value.trim().split(/\s+/).length : 0) + ' words'; };
      wireRecorder(main);
      $('#mdone').onclick = () => finish(false);
      $('#mskip').onclick = () => finish(true);
    }
    tickM();
  };
  const tickM = () => { const c = $('#mclk'); if (!c) return; const l = left - (Date.now() - t0) / 1000; c.textContent = mmss(l); c.classList.toggle('low', l < 15); };
  let done = false;
  const finish = async skipped => {
    if (done) return; done = true;
    const text = ($('#mta') || {value: ''}).value.trim(), secs = Math.min(M.ans, (Date.now() - t0) / 1000);
    if (!skipped && text) {
      const r = await api('/api/answer/save', {qtype: q.type, qid: q.id, question: q.q, answer: text, secs, prep_secs: M.prep, job_key: M.job_key});
      M.results.push(r.ok ? {q, id: r.id, checks: r.checks, text} : {q, skipped: true});
    } else M.results.push({q, skipped: true});
    M.i++; runMock(M);
  };
  setTimer(() => {
    const l = left - (Date.now() - t0) / 1000; tickM();
    if (l <= 0) { if (phase === 'prep') { phase = 'answer'; left = M.ans; t0 = Date.now(); draw(); } else { toast('Time is up for this answer.'); finish(false); } }
  }, 250);
  draw();
}
async function mockSummary(M) {
  await loadIB();
  const saved = M.results.filter(r => r.id);
  main.innerHTML = `<h1>Mock interview done</h1><p class="muted">${saved.length} of ${M.results.length} answers saved. Mark each against the rubric. That is free and works without AI.</p>
  <div class="card tint"><div class="row sp"><div><b>AI feedback on all answers</b><div class="muted small">Sends each question and your answer to the AI service: one request per answer.</div></div><button class="btn" id="allai" ${aiDis()}>Get AI feedback on ${saved.length} answers (${saved.length} requests)</button></div></div>
  <div id="rs">${M.results.map((r, i) => r.skipped ? `<div class="card muted">Q${i + 1}: ${esc(r.q.q)} (skipped)</div>` : `<div class="card"><h3>Q${i + 1}. ${esc(r.q.q)}</h3><p class="small muted">${esc(r.q.tip || '')}</p><p style="white-space:pre-wrap;background:var(--bg);padding:10px;border-radius:10px">${esc(r.text)}</p>${fbHtml({id: r.id, checks: r.checks})}</div>`).join('')}</div>
  <div class="row"><a class="btn primary" href="#/mock">Another mock</a><a class="btn" href="#/home">Back to Today</a></div>`;
  saved.forEach(r => wireFb(main, {id: r.id}));
  $('#allai').onclick = async () => {
    if (!aiConfirm(`Send ${saved.length} questions and your answers to the AI service for feedback?`, saved.length)) return;
    $('#allai').disabled = true;
    for (const r of saved) {
      const box = $(`[data-fb="${r.id}"]`);
      $('#allai').textContent = 'Working… ' + (saved.indexOf(r) + 1) + '/' + saved.length;
      const res = await api('/api/ai/feedback', {id: r.id, confirm: true});
      if (res.ok) { $('[data-aiout]', box).innerHTML = aiBlock(res.feedback); const b = $('[data-ai]', box); if (b) b.remove(); }
      else { toast('Stopped: ' + res.error, true); break; }
    }
    await refreshAi(); $('#allai').textContent = 'Finished';
  };
}

/* ---------- practise for one job ---------- */
function searchBoxHtml(v) {
  return `<div class="row"><input type="search" id="jq" placeholder="Job title or employer, e.g. policy analyst" value="${esc(v || '')}" style="flex:1;min-width:220px"><label class="inl"><input type="checkbox" id="jopen" checked> hide closed</label><button class="btn primary" id="jgo">Search</button></div><div id="jres" class="small" style="margin-top:10px"></div>`;
}
const jobRow = j => `<tr><td><a href="#/job?site=${encodeURIComponent(j.key || j.source)}&job_id=${encodeURIComponent(j.job_id)}"><b>${esc(j.title || '(no title)')}</b></a>${j.closed ? ' <span class="chip bad">closed</span>' : ''}<br><span class="muted">${esc(j.company)}${j.location ? ' · ' + esc(j.location) : ''}</span></td><td>${esc(j.source)}</td><td>${esc(j.status || j.salary || '')}</td></tr>`;
function wireSearch(initial) {
  const run = async () => {
    const v = $('#jq').value.trim();
    if (!v) return;
    $('#jres').textContent = 'Searching your job databases (read-only)…';
    const r = await api(`/api/jobs/search?q=${encodeURIComponent(v)}&open_only=${$('#jopen').checked ? 1 : 0}`);
    if (r.error) { $('#jres').textContent = r.error; return; }
    $('#jres').innerHTML = `<p class="muted">Searched ${r.searched} database(s)${r.skipped.length ? '; skipped: ' + r.skipped.map(s => esc(s.label) + ' (' + esc(s.why) + ')').join(', ') : ''}.</p>` + (r.results.length ? `<table class="plain">${r.results.map(jobRow).join('')}</table>` : '<p>No matches. Try fewer words.</p>');
  };
  $('#jgo').onclick = run;
  $('#jq').onkeydown = e => { if (e.key === 'Enter') run(); };
  if (initial) run();
}
PAGES.company = async q => {
  const name = q.name || '';
  main.innerHTML = `<h1>Prepare for ${esc(name || 'an employer')}</h1><p class="muted">Find one of their adverts in your databases, then build a question set from it. Nothing is sent anywhere.</p><div class="card">${searchBoxHtml(name)}</div>
  <div class="card tint"><h3>Questions to prepare for any employer</h3><ul><li>Why do you want to work for ${esc(name || 'us')}? Name two specific things from their own materials.</li><li>What do you know about their recent work? Only mention things you have actually read.</li><li>What are the biggest challenges for their sector, and what would you do about one?</li></ul></div>`;
  wireSearch(!!name);
};
PAGES.job = async q => {
  if (q.site && q.job_id) return showJob(q.site, q.job_id);
  main.innerHTML = `<h1>Practise for a job</h1><p class="muted">Choose a saved or tracked job, search all your databases, or paste an advert. The question set is built from the advert's own words using keyword rules, and works with AI off.</p>
  <div class="tabs"><button class="tab on" data-t="saved">Saved and tracked</button><button class="tab" data-t="search">Search</button><button class="tab" data-t="paste">Paste an advert</button></div><div id="tabbody"></div>`;
  const body = $('#tabbody');
  const show = async t => {
    $$('.tab').forEach(b => b.classList.toggle('on', b.dataset.t === t));
    if (t === 'saved') {
      body.innerHTML = '<p class="muted">Loading…</p>';
      const r = await api('/api/jobs/saved');
      const sec = (title, arr, found, why) => `<div class="card"><h3>${title}</h3>${!found ? `<p class="muted">${why}</p>` : arr.length ? `<table class="plain">${arr.map(jobRow).join('')}</table>` : '<p class="muted">Nothing here yet.</p>'}</div>`;
      body.innerHTML = sec('Shortlist', r.saved, r.shortlist_found, 'No shortlist database was found (shortlist.sqlite).') + sec('Applications being tracked', r.tracked, r.desk_found, 'No application desk was found (apply/desk.sqlite).');
    } else if (t === 'search') { body.innerHTML = `<div class="card">${searchBoxHtml('')}</div>`; wireSearch(false); }
    else {
      body.innerHTML = `<div class="card"><label for="pt">Job title</label><input id="pt" type="text" style="width:100%"><label for="pc">Employer</label><input id="pc" type="text" style="width:100%"><label for="px">Advert text</label><textarea id="px" style="min-height:220px"></textarea><div class="row" style="margin-top:10px"><button class="btn primary" id="pgo">Build my question set</button></div></div>`;
      $('#pgo').onclick = async () => {
        const job = {title: $('#pt').value.trim(), company: $('#pc').value.trim(), description: $('#px').value.trim()};
        if (!job.title && !job.description) { toast('Add a title or some advert text.', true); return; }
        const r = await api('/api/job/analyse', {title: job.title, company: job.company, text: job.description});
        showAnalysis(job, r.analysis, 'paste:' + hash(job.description + job.title), null, '');
      };
    }
  };
  $$('.tab').forEach(b => { b.onclick = () => show(b.dataset.t); });
  show('saved');
};
async function showJob(site, id) {
  main.innerHTML = '<p class="muted">Reading the advert (read-only)…</p>';
  const r = await api(`/api/job?site=${encodeURIComponent(site)}&job_id=${encodeURIComponent(id)}`);
  if (r.error || !r.found) { main.innerHTML = `<div class="card warn"><h2>Job not found</h2><p>${esc(r.error || r.message)}</p><a class="btn" href="#/job">Choose another job or paste the advert</a></div>`; return; }
  showAnalysis(r.job, r.analysis, r.job_key, r.ai_items, r.note, {site: r.job.key, job_id: id});
}
function showAnalysis(job, analysis, jobKey, aiItems, note, ref) {
  const all = () => analysis.questions.concat(aiItems || []);
  const draw = () => {
    JOB = {job_key: jobKey, title: job.title, company: job.company, questions: all()};
    const mixTotal = analysis.mix.reduce((a, m) => a + m.n, 0);
    main.innerHTML = `<div class="card"><div class="row sp"><div><h1 style="margin:0">${esc(job.title || 'Pasted advert')}</h1><div class="muted">${esc(job.company || '')}${job.location ? ' · ' + esc(job.location) : ''}${job.salary ? ' · ' + esc(job.salary) : ''}</div></div>
      <div>${job.closed ? '<span class="chip bad">This advert looks closed: you can still practise</span>' : ''}</div></div>
      <div class="row small" style="margin-top:8px">${job.closing_date ? `<span>Closes ${esc(job.closing_date)}</span>` : ''}${link(job.job_url, 'View the advert') ? ' ' + link(job.job_url, 'View the advert') : ''} ${link(job.apply_url, 'Apply page')}${job.source_label ? `<span class="muted">Source: ${esc(job.source_label)}</span>` : ''}</div>
      ${note || analysis.note ? `<p class="small" style="background:var(--amber);padding:8px 12px;border-radius:10px">${esc(note || analysis.note)}</p>` : ''}
      ${job.description ? `<details style="margin-top:8px"><summary><b>Read the advert</b></summary><div class="advert">${esc(job.description)}</div></details>` : ''}</div>
    <div class="card"><div class="row sp"><h2 style="margin:0">Interview questions for this job</h2><div class="row"><button class="btn primary" id="jm">Mock interview with these ${all().length}</button><button class="btn" id="js">Save this set</button></div></div>
      <p class="muted small">Each question shows the advert line that prompted it (the matched keyword is highlighted).</p>
      <table class="plain"><tr><th style="width:42%">Question</th><th>Prompted by</th></tr>${all().map(x => `<tr><td>${x.ai ? '<span class="chip ai">AI-chosen</span> ' : ''}<b>${esc(x.question)}</b><br>${chips([TYPE_LABEL(x.qtype)])}${x.skill ? chips([x.skill]) : ''}</td><td>${x.line ? `<div class="quote">${hl(x.line, x.keyword)}</div>` : '<span class="muted small">General question</span>'}</td></tr>`).join('')}</table>
      <div class="card tint" style="margin:12px 0 0"><div class="row sp"><div><b>Improve this set with AI</b> <span class="chip ai">optional</span><div class="muted small">AI reads the advert and picks requirements and questions. Each line it quotes is checked by code against the advert, and wrong ones are dropped. Uses 1 request and sends the advert text only (no writing of yours).</div></div><button class="btn" id="jai" ${aiDis() || !job.description ? 'disabled' : ''}>Ask AI (1 request)</button></div></div></div>
    <div class="card"><div class="row sp"><h2 style="margin:0">Suggested test mix</h2><button class="btn primary" id="jmix">Start the whole mix (${mixTotal} questions)</button></div><p class="muted small">Based on the same keyword rules.</p>
      <div class="grid2">${analysis.mix.map((m, i) => `<div class="card tint"><b>${esc(({numerical: 'Numerical reasoning', verbal: 'Verbal reasoning', sjt: 'Situational judgement', logical: 'Logical reasoning'})[m.kind])}: ${m.n} questions</b><p class="small">${esc(m.reason)}</p>${m.line ? `<div class="quote">${esc(m.line)}</div>` : ''}<button class="btn sm" data-mix="${i}">Start just this</button></div>`).join('')}</div></div>
    <div class="row"><a class="btn" href="#/dates?prefill=${encodeURIComponent(jobKey)}&company=${encodeURIComponent(job.company || '')}&role=${encodeURIComponent(job.title || '')}">Add an interview date for this job</a><a class="btn" href="#/job">Choose another job</a></div>`;
    $('#jm').onclick = () => go('#/mock?src=job');
    $('#js').onclick = async () => { const r = await api('/api/jobset/save', {job_key: jobKey, title: job.title, company: job.company, questions: all(), mix: analysis.mix}); toast(r.ok ? 'Saved. It will appear on your crib sheet.' : r.error, !r.ok); };
    const mixStart = list => startTest({kind: 'mixed', mix: list.map(m => ({kind: m.kind, n: m.n})), level: 2, mode: 'practice', job_key: jobKey});
    $('#jmix').onclick = () => mixStart(analysis.mix);
    $$('[data-mix]').forEach(b => { b.onclick = () => mixStart([analysis.mix[+b.dataset.mix]]); });
    $('#jai').onclick = async () => {
      if (!aiConfirm('Send this advert text (only) to the AI service to pick requirements and questions?')) return;
      $('#jai').disabled = true; $('#jai').textContent = 'Asking the AI… (up to a minute)';
      const body = ref ? {site: ref.site, job_id: ref.job_id, confirm: true} : {title: job.title, company: job.company, text: job.description, confirm: true};
      const r = await api('/api/ai/job', body);
      await refreshAi();
      if (r.ok) { aiItems = r.items; if (r.job_key) jobKey = r.job_key; toast(r.items.length + ' AI-chosen question(s) added.'); draw(); }
      else { toast('The AI could not do that: ' + r.error + ' The keyword-based set is unchanged.', true); $('#jai').disabled = false; $('#jai').textContent = 'Ask AI (1 request)'; }
    };
  };
  loadIB().then(draw);
}

/* ---------- examples ---------- */
PAGES.examples = async () => {
  await loadIB();
  const d = await api('/api/examples');
  let editing = null;
  const draw = () => {
    main.innerHTML = `<h1>My examples</h1><p class="muted">Your own stories, in STAR form (Situation, Task, Action, Result), tagged by skill. The gym suggests which one to use for a question, and shows skills with no example.</p>
    <div class="card ${d.gaps.missing.length ? 'warn' : 'tint'}"><h3>Skills with no example yet</h3>${d.gaps.missing.length ? d.gaps.missing.map(m => `<span class="chip bad btn2" data-need="${esc(m.skill)}" title="${m.questions} bank questions">${esc(m.skill)}${m.questions ? ' (' + m.questions + ')' : ''}</span>`).join('') + '<p class="muted small">Click a skill to start an example for it. The number is how many bank questions test it.</p>' : '<p>Every skill has at least one example. Well done.</p>'}</div>
    <div class="card" id="form"><h3>${editing ? 'Edit example' : 'Add an example'}</h3>
    <label for="et">Short title</label><input id="et" type="text" style="width:100%" value="${esc(editing ? editing.title : '')}">
    ${[['situation', 'Situation: where and when, what was happening'], ['task', 'Task: what you were responsible for'], ['action', 'Action: what YOU did, step by step'], ['result', 'Result: what happened, with numbers, and what you learned']].map(f => `<label for="e_${f[0]}">${f[1]}</label><textarea id="e_${f[0]}" style="min-height:70px">${esc(editing ? editing[f[0]] : '')}</textarea>`).join('')}
    <label>Skills it shows</label><div id="sk">${d.skills.map(s => `<span class="chip btn2 ${editing && editing.skills.includes(s) ? 'on' : ''}" data-s="${esc(s)}">${esc(s)}</span>`).join('')}</div>
    <div class="row" style="margin-top:12px"><button class="btn primary" id="esave">${editing ? 'Save changes' : 'Save example'}</button>${editing ? '<button class="btn" id="ecancel">Cancel</button>' : ''}</div></div>
    <div class="card"><h3>Which example for this question?</h3><div class="row"><input type="text" id="sq" placeholder="Paste or type an interview question" style="flex:1;min-width:240px"><button class="btn" id="sgo">Suggest</button></div><div id="sres" class="small" style="margin-top:8px"></div></div>
    <h2>${d.examples.length} saved</h2>${d.examples.map(e => `<div class="card"><div class="row sp"><h3 style="margin:0">${esc(e.title)}</h3><div class="row"><button class="btn sm" data-e="${esc(e.id)}">Edit</button><button class="btn sm danger" data-d="${esc(e.id)}">Delete</button></div></div>${chips(e.skills)}
    <p class="small"><b>S:</b> ${esc(e.situation)}<br><b>T:</b> ${esc(e.task)}<br><b>A:</b> ${esc(e.action)}<br><b>R:</b> ${esc(e.result)}</p></div>`).join('')}`;
    $$('#sk .chip').forEach(c => { c.onclick = () => c.classList.toggle('on'); });
    $$('[data-need]').forEach(c => { c.onclick = () => { $(`#sk [data-s="${c.dataset.need}"]`).classList.add('on'); $('#et').focus(); $('#form').scrollIntoView({behavior: 'smooth'}); }; });
    $('#esave').onclick = async () => {
      const body = {id: editing ? editing.id : undefined, title: $('#et').value, skills: $$('#sk .chip.on').map(c => c.dataset.s)};
      ['situation', 'task', 'action', 'result'].forEach(k => { body[k] = $('#e_' + k).value; });
      const r = await api('/api/examples/save', body);
      if (!r.ok) { toast(r.error, true); return; }
      toast('Saved.'); PAGES.examples();
    };
    if (editing) $('#ecancel').onclick = () => { editing = null; draw(); };
    $$('[data-e]').forEach(b => { b.onclick = () => { editing = d.examples.find(e => e.id === +b.dataset.e); draw(); window.scrollTo(0, 0); }; });
    $$('[data-d]').forEach(b => { b.onclick = async () => { if (confirm('Delete this example?')) { await api('/api/examples/delete', {id: +b.dataset.d}); PAGES.examples(); } }; });
    $('#sgo').onclick = async () => {
      const s = await api('/api/examples/suggest?q=' + encodeURIComponent($('#sq').value));
      $('#sres').innerHTML = (s.suggestions.length ? s.suggestions.map(e => `<p><b>${esc(e.title)}</b> <span class="muted">${esc(e.why)}</span></p>`).join('') : '<p>No saved example fits yet.</p>') + (s.needs.length ? `<p class="muted">This question tests: ${chips(s.needs)}</p>` : '') + (s.missing.length ? `<p>No example yet for: ${chips(s.missing, 'bad')}</p>` : '');
    };
  };
  draw();
};

/* ---------- interview dates and plans ---------- */
PAGES.dates = async q => {
  const r = await api('/api/interviews');
  const list = r.interviews;
  let pre = null;
  if (q.prefill) { const a = list.find(i => i.job_key === q.prefill); pre = {company: q.company || (a && a.company) || '', role: q.role || (a && a.role) || '', job_key: q.prefill}; }
  main.innerHTML = `<h1>Interview dates</h1><p class="muted">Add the date and get a day-by-day preparation plan. Applications you marked “interview” on your desk appear here automatically (they have no date until you add one).</p>
  <div class="card" id="form"><h3 id="ftitle">Add an interview, test or assessment centre</h3><div class="row">
  <div><label for="dc">Company</label><input id="dc" type="text"></div><div><label for="dr">Role</label><input id="dr" type="text"></div>
  <div><label for="dd">Date</label><input id="dd" type="date"></div><div><label for="dt">Time (optional)</label><input id="dt" type="time"></div>
  <div><label for="dk">Type</label><select id="dk">${r.kinds.map(k => `<option>${esc(k)}</option>`).join('')}</select></div></div>
  <label for="dn">Notes</label><input id="dn" type="text" style="width:100%" placeholder="Interviewers, format, where to go…"><input type="hidden" id="did"><input type="hidden" id="djk">
  <div class="row" style="margin-top:10px"><button class="btn primary" id="dsave">Save</button></div></div><div id="ilist"></div>`;
  const fill = v => { $('#dc').value = v.company || ''; $('#dr').value = v.role || ''; $('#dd').value = (v.when_at || '').slice(0, 10); $('#dt').value = (v.when_at || '').slice(11, 16); $('#dk').value = v.kind || 'interview'; $('#dn').value = v.notes || ''; $('#did').value = v.id || ''; $('#djk').value = v.job_key || ''; };
  if (pre) { fill(pre); $('#ftitle').textContent = 'Add the date for this interview'; }
  $('#dsave').onclick = async () => {
    const d = $('#dd').value, t = $('#dt').value;
    const res = await api('/api/interviews/save', {id: $('#did').value || undefined, company: $('#dc').value, role: $('#dr').value, when_at: d ? d + (t ? 'T' + t : '') : '', kind: $('#dk').value, notes: $('#dn').value, job_key: $('#djk').value});
    if (!res.ok) { toast(res.error, true); return; }
    toast('Saved.'); go('#/dates');
  };
  $('#ilist').innerHTML = list.length ? list.map((iv, n) => `<div class="card ${iv.auto ? 'warn' : ''}"><div class="row sp"><div><h3 style="margin:0">${esc(iv.company || 'Interview')}${iv.role ? ' · ' + esc(iv.role) : ''}</h3>
    <div class="muted small">${iv.auto ? 'From your application desk (marked “interview”) · no date set' : esc(fmtWhen(iv.when_at)) || 'No date set'} ${iv.kind ? '· ' + esc(iv.kind) : ''}</div>${iv.notes ? `<div class="small">${esc(iv.notes)}</div>` : ''}</div>
    <div class="row">${iv.days_left != null ? `<span class="stat">${esc(countdown(iv.days_left))}</span>` : ''}${iv.auto ? `<button class="btn sm primary" data-set="${n}">Set a date</button>` : `<button class="btn sm" data-edit="${n}">Edit</button><a class="btn sm" href="#/crib?interview_id=${esc(iv.id)}">Crib sheet</a><button class="btn sm danger" data-del="${esc(iv.id)}">Delete</button>`}</div></div>
    ${iv.plan ? planHtml(iv) : ''}</div>`).join('') : '<div class="card muted">No interviews yet.</div>';
  $$('[data-set]').forEach(b => { b.onclick = () => { const v = list[+b.dataset.set]; fill({company: v.company, role: v.role, job_key: v.job_key}); $('#ftitle').textContent = 'Add the date for this interview'; window.scrollTo(0, 0); }; });
  $$('[data-edit]').forEach(b => { b.onclick = () => { fill(list[+b.dataset.edit]); $('#ftitle').textContent = 'Edit'; window.scrollTo(0, 0); }; });
  $$('[data-del]').forEach(b => { b.onclick = async () => { if (confirm('Delete this interview and its plan progress?')) { await api('/api/interviews/delete', {id: +b.dataset.del}); router(); } }; });
  $$('[data-task]').forEach(c => { c.onchange = async () => { await api('/api/plan/toggle', {iid: c.dataset.iid, task: c.dataset.task, done: c.checked}); }; });
};
function planHtml(iv) {
  const p = iv.plan;
  if (!p) return '<p class="muted small">This date has passed.</p>';
  const iid = String(iv.id);
  return `<details open style="margin-top:10px"><summary><b>Preparation plan</b> <span class="muted small">(${p.days.reduce((a, d) => a + d.tasks.filter(t => t.done).length, 0)} of ${p.days.reduce((a, d) => a + d.tasks.length, 0)} tasks done)</span></summary>${p.note ? `<p class="muted small">${esc(p.note)}</p>` : ''}
  ${p.days.map(d => `<div class="day ${d.offset === p.days_left ? 'today' : ''}"><b>${esc(d.label)}</b> <span class="muted small">${esc(d.date)}${d.offset === p.days_left ? ' · today' : ''}</span>${d.tasks.map(t => `<label class="inl" style="display:flex;margin:3px 0;font-weight:400"><input type="checkbox" data-task="${esc(t.id)}" data-iid="${esc(iid)}" ${t.done ? 'checked' : ''}> <span>${esc(t.text)}${t.link ? ` <a href="${esc(t.link)}">open</a>` : ''}</span></label>`).join('')}</div>`).join('')}</details>`;
}

/* ---------- progress ---------- */
PAGES.progress = async () => {
  const [p, o] = await Promise.all([api('/api/progress'), api('/api/test/options')]);
  const genOf = sub => (o.gens.find(g => g.label === sub) || {}).id;
  const pad = n => String(n).padStart(2, '0'), days = [];
  for (let i = 13; i >= 0; i--) { const d = new Date(); d.setDate(d.getDate() - i); days.push(`${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`); }
  const byDay = Object.fromEntries(p.days.map(x => [x.day, x])), maxN = Math.max(1, ...p.days.map(x => x.n));
  main.innerHTML = `<h1>Progress</h1>
  <div class="grid3"><div class="card"><div class="muted small">Streak</div><div class="big">${p.streak}</div><div class="muted small">day(s) in a row</div></div>
  <div class="card"><div class="muted small">Missed questions due</div><div class="big">${p.srs_due}</div>${p.srs_due ? '<a class="btn sm primary" href="#/review" style="margin-top:8px">Review now</a>' : ''}</div>
  <div class="card"><div class="muted small">Interview answers</div><div class="big">${p.interview.answers}</div><div class="muted small">${p.interview.avg != null ? 'average mark ' + Math.round(p.interview.avg * 100) + '%' : 'not marked yet'}</div></div></div>
  <div class="card" style="margin-top:18px"><h2>What to practise next</h2>${p.recs.length ? p.recs.map(r => `<div class="rec"><div><b>${esc(r.label)}</b><div class="muted small">${esc(r.why)}</div></div><a class="btn sm primary" href="${esc(r.link)}">Go</a></div>`).join('') : '<p class="muted">Nothing urgent.</p>'}</div>
  <div class="card"><h2>Accuracy and speed by type</h2>${p.by_kind.length ? p.by_kind.map(k => { const slow = k.target && k.secs > k.target * 1.3; return `<div style="margin:12px 0"><div class="row sp"><b>${esc(k.label)}</b><span class="muted small">${k.n} answered · ${pctText(k.acc)} correct · ${Math.round(k.secs)}s average${k.target ? ' (target ' + k.target + 's)' : ''}${slow ? ' · slow' : ''}</span></div><div class="bar ${k.acc < .6 ? 'bad' : k.acc < .8 ? 'warm' : ''}"><i style="width:${Math.round(k.acc * 100)}%"></i></div></div>`; }).join('') : '<p class="muted">Take a test to see this.</p>'}</div>
  <div class="card"><h2>Weak spots</h2>${p.weak.length ? p.weak.map(w => `<div class="rec"><div><b>${esc(w.sub)}</b> <span class="muted small">${pctText(w.acc)} over ${w.n} questions · ${Math.round(w.secs)}s average</span></div><a class="btn sm" href="#/tests?kind=${esc(w.kind)}${genOf(w.sub) ? '&gen=' + esc(genOf(w.sub)) : ''}">Practise this</a></div>`).join('') : '<p class="muted">Weak spots appear once you have answered at least 3 questions on a topic.</p>'}</div>
  <div class="card"><h2>Last 14 days</h2><div class="row" style="align-items:flex-end;gap:6px;height:130px">${days.map(d => { const x = byDay[d]; return `<div style="flex:1;text-align:center" title="${esc(d)}: ${x ? x.n + ' questions, ' + Math.round(x.acc * 100) + '%' : 'no practice'}"><div style="height:${x ? Math.max(6, x.n / maxN * 90) : 3}px;background:${x ? (x.acc >= .8 ? 'var(--good)' : x.acc >= .6 ? 'var(--warm)' : 'var(--bad)') : 'var(--line)'};border-radius:5px"></div><div class="muted" style="font-size:.7rem">${d.slice(8)}</div></div>`; }).join('')}</div><p class="muted small">Bar height is questions answered; colour is accuracy.</p></div>
  <div class="card"><h2>Test history</h2>${p.history.length ? `<table class="plain"><tr><th>When</th><th>Type</th><th>Mode</th><th>Score</th><th>Time</th></tr>${p.history.map(h => `<tr><td>${esc(h.created.replace('T', ' ').slice(0, 16))}</td><td>${esc(h.kind)}</td><td>${esc(h.mode)}</td><td>${h.pct != null ? h.pct + '%' : '–'} of ${esc(h.n)}</td><td>${h.secs != null ? mmss(h.secs) : ''}</td></tr>`).join('')}</table>` : '<p class="muted">No finished tests yet.</p>'}</div>`;
};

/* ---------- assessment centre ---------- */
PAGES.ac = async () => {
  await loadIB();
  const bank = await api('/api/ac/bank');
  main.innerHTML = `<h1>Assessment centre</h1><p class="muted">Three common exercises. Practise each on its own.</p><div class="tabs"><button class="tab on" data-t="intray">In-tray</button><button class="tab" data-t="brief">Written briefing</button><button class="tab" data-t="group">Group case</button></div><div id="acb"></div>`;
  const body = $('#acb');
  const tabs = {
    async intray() {
      const d = await api('/api/ac/intray');
      let order = d.items.map(i => i.id); const actions = {}, t0 = Date.now();
      const draw = () => {
        body.innerHTML = `<div class="card"><h3>In-tray: put these 6 items in the order you would deal with them</h3><p class="muted small">Think about importance and deadlines. For each, choose what you would do. Score: 60% order, 40% actions.</p>
        ${order.map((id, k) => { const it = d.items.find(x => x.id === id); return `<div class="card" style="padding:10px 14px;margin-bottom:8px"><div class="row sp"><div><b>${k + 1}. ${esc(it.subject)}</b> <span class="muted small">from ${esc(it.from)}</span><div class="small">${esc(it.body)}</div></div>
          <div class="row"><button class="btn sm" data-up="${k}" ${k === 0 ? 'disabled' : ''}>↑</button><button class="btn sm" data-dn="${k}" ${k === order.length - 1 ? 'disabled' : ''}>↓</button><select data-act="${esc(id)}"><option value="">Action…</option>${d.actions.map(a => `<option ${actions[id] === a ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select></div></div></div>`; }).join('')}
        <button class="btn primary" id="isc">Score my in-tray</button><div id="ires"></div></div>`;
        $$('[data-up]').forEach(b => { b.onclick = () => { const k = +b.dataset.up; [order[k - 1], order[k]] = [order[k], order[k - 1]]; draw(); }; });
        $$('[data-dn]').forEach(b => { b.onclick = () => { const k = +b.dataset.dn; [order[k + 1], order[k]] = [order[k], order[k + 1]]; draw(); }; });
        $$('[data-act]').forEach(s => { s.onchange = () => { actions[s.dataset.act] = s.value; }; });
        $('#isc').onclick = async () => {
          const r = await api('/api/ac/intray/score', {order, actions, secs: (Date.now() - t0) / 1000});
          if (!r.ok) { toast(r.error, true); return; }
          $('#ires').innerHTML = `<div class="expl"><p><b>Score ${Math.round(r.score * 100)}%</b> (order ${Math.round(r.order_score * 100)}%, actions ${Math.round(r.action_score * 100)}%)</p><p class="muted small">This is our judgement: a different order can be defensible if you can explain it.</p>${r.reference.map((x, k) => `<p>${k + 1}. <b>${esc(x.subject)}</b>: ${esc(x.action)}. ${esc(x.why)}</p>`).join('')}</div><button class="btn" id="iagain">Try another set</button>`;
          $('#iagain').onclick = () => PAGES.ac();
          $('#isc').disabled = true;
        };
      };
      draw();
    },
    async brief() {
      body.innerHTML = `<div class="card"><h3>Choose a scenario</h3>${bank.briefings.map((b, i) => `<button class="btn" data-b="${i}" style="margin:3px">${esc(b.title)}</button>`).join('')}</div><div id="bb"></div>`;
      $$('[data-b]').forEach(btn => {
        btn.onclick = () => {
          clearTimers();
          const b = bank.briefings[+btn.dataset.b], t0 = Date.now(), LIM = 25 * 60;
          $('#bb').innerHTML = `<div class="card"><div class="row sp"><h3 style="margin:0">${esc(b.title)}</h3><span class="timer" id="bclk">25:00</span></div><p>${esc(b.task)}</p><div class="quote"><b>Fact pack (fictional)</b><ul>${b.facts.map(f => `<li>${esc(f)}</li>`).join('')}</ul></div>
          <p class="small muted">Aim for 350 to 500 words: recommendation first, then options, evidence, risks and next steps.</p><textarea id="bt" style="min-height:260px"></textarea><div class="row sp"><span class="muted small" id="bwc">0 words</span><button class="btn primary" id="bsave">Save and check</button></div><div id="bout"></div></div>`;
          const ta = $('#bt');
          ta.oninput = () => { $('#bwc').textContent = (ta.value.trim() ? ta.value.trim().split(/\s+/).length : 0) + ' words'; };
          setTimer(() => { const c = $('#bclk'); if (c) { const l = LIM - (Date.now() - t0) / 1000; c.textContent = mmss(l); c.classList.toggle('low', l < 120); } }, 500);
          $('#bsave').onclick = async () => {
            const text = ta.value.trim();
            if (!text) { toast('Write your briefing first.', true); return; }
            const r = await api('/api/answer/save', {qtype: 'briefing', qid: b.id, question: b.task, answer: text, secs: (Date.now() - t0) / 1000});
            if (!r.ok) { toast(r.error, true); return; }
            const nums = new Set((b.facts.join(' ').match(/\d[\d,.]*/g) || []).map(x => x.replace(/[.,]$/, ''))), cited = [...nums].filter(n => text.includes(n)).length;
            const own = [[/recommend/i.test(text), 'States a recommendation'], [/option/i.test(text), 'Compares options'], [/risk|downside|concern/i.test(text), 'Names risks'], [/next step|implement|action|timeline/i.test(text), 'Gives next steps'], [cited >= 3, `Uses figures from the fact pack (${cited} found)`]];
            r.checks = r.checks.concat(own.map(x => ({label: x[1], ok: x[0], detail: x[0] ? 'Found.' : 'Not found: check your briefing.'})));
            $('#bout').innerHTML = fbHtml({id: r.id, checks: r.checks}); wireFb($('#bout'), {id: r.id});
          };
        };
      });
    },
    async group() {
      body.innerHTML = `<div class="card"><h3>Choose a case</h3>${bank.groups.map((g, i) => `<button class="btn" data-g="${i}" style="margin:3px">${esc(g.title)}</button>`).join('')}</div><div id="gb"></div>`;
      $$('[data-g]').forEach(btn => {
        btn.onclick = () => {
          clearTimers();
          const g = bank.groups[+btn.dataset.g], t0 = Date.now();
          $('#gb').innerHTML = `<div class="card"><div class="row sp"><h3 style="margin:0">${esc(g.title)}</h3><span class="timer" id="gclk">20:00</span></div><p>${esc(g.case)}</p><ul class="small">${g.plan.map(p => `<li>${esc(p)}</li>`).join('')}</ul>
          <h4>While you discuss (tick as you go)</h4>${bank.group_checks.map(c => `<label class="inl" style="display:flex;font-weight:400;margin:3px 0"><input type="checkbox"> ${esc(c)}</label>`).join('')}
          <label for="gt">Write: your opening contribution (60 seconds), two questions you would ask the group, and your final recommendation</label><textarea id="gt" style="min-height:200px"></textarea><div class="row" style="margin-top:8px"><button class="btn primary" id="gsave">Save and check</button></div><div id="gout"></div></div>`;
          setTimer(() => { const c = $('#gclk'); if (c) { const l = 1200 - (Date.now() - t0) / 1000; c.textContent = mmss(l); c.classList.toggle('low', l < 120); } }, 500);
          $('#gsave').onclick = async () => {
            const text = $('#gt').value.trim();
            if (!text) { toast('Write something first.', true); return; }
            const r = await api('/api/answer/save', {qtype: 'group', qid: g.id, question: g.title + ': ' + g.case, answer: text, secs: (Date.now() - t0) / 1000});
            if (!r.ok) { toast(r.error, true); return; }
            $('#gout').innerHTML = fbHtml({id: r.id, checks: r.checks}); wireFb($('#gout'), {id: r.id});
          };
        };
      });
    }
  };
  const show = t => { clearTimers(); $$('.tab').forEach(b => b.classList.toggle('on', b.dataset.t === t)); tabs[t === 'brief' ? 'brief' : t](); };
  $$('.tab').forEach(b => { b.onclick = () => show(b.dataset.t); });
  show('intray');
};

/* ---------- crib sheet ---------- */
PAGES.crib = async q => {
  const ivs = (await api('/api/interviews')).interviews.filter(i => !i.auto);
  const c = await api(`/api/crib?interview_id=${encodeURIComponent(q.interview_id || '')}&job_key=${encodeURIComponent(q.job_key || '')}`);
  const sv = c.saved;
  main.innerHTML = `<h1 class="noprint">Interview crib sheet</h1><p class="muted noprint">One page to read the night before. Fill in the boxes; the sheet updates; then press Print (or save as PDF).</p>
  <div class="card noprint"><div class="row"><div><label for="ci">Interview</label><select id="ci"><option value="">General (no interview)</option>${ivs.map(i => `<option value="${esc(i.id)}" ${String(i.id) === String(q.interview_id) ? 'selected' : ''}>${esc(i.company || 'Interview')} ${esc(i.when_at.slice(0, 10))}</option>`).join('')}</select></div>
  <div><label for="cj">Question set from a job</label><select id="cj"><option value="">None</option>${c.jobsets.map(j => `<option value="${esc(j.job_key)}" ${j.job_key === q.job_key ? 'selected' : ''}>${esc(j.title || j.job_key)} ${esc(j.company)}</option>`).join('')}</select></div></div>
  <label>My three key messages (what they must remember about me)</label>${[0, 1, 2].map(i => `<input type="text" class="cm" style="width:100%;margin:3px 0" value="${esc(sv.messages[i] || '')}">`).join('')}
  <label for="ca">Questions I will ask them (one per line)</label><textarea id="ca" style="min-height:90px">${esc(sv.asks.join('\n'))}</textarea>
  <details class="small"><summary>Ideas for questions to ask</summary><ul>${c.ask_bank.map(a => `<li>${esc(a)}</li>`).join('')}</ul></details>
  <label for="cn">Facts about them and the role (from their own materials)</label><textarea id="cn" style="min-height:90px">${esc(sv.notes)}</textarea>
  <div class="row" style="margin-top:10px"><button class="btn primary" id="csave">Save</button><button class="btn" id="cprint">Print this sheet</button></div></div><div class="sheet" id="sheet"></div>`;
  $('#ci').onchange = () => go(`#/crib?interview_id=${encodeURIComponent($('#ci').value)}&job_key=${encodeURIComponent($('#cj').value)}`);
  $('#cj').onchange = $('#ci').onchange;
  const sheet = () => {
    const iv = c.interview, msgs = $$('.cm').map(x => x.value.trim()).filter(Boolean), asks = $('#ca').value.split('\n').map(x => x.trim()).filter(Boolean), notes = $('#cn').value.trim();
    const qs = c.tailored.length ? c.tailored.map(x => x.question) : ['Why do you want this role?', 'Why this organisation?', 'Tell me about a time you worked in a team.', 'Tell me about a time you solved a problem.'];
    $('#sheet').innerHTML = `<h2 style="margin:0">${esc(iv ? (iv.company || 'Interview') + (iv.role ? ' · ' + iv.role : '') : 'Interview crib sheet')}</h2>${iv && iv.when_at ? `<div>${esc(fmtWhen(iv.when_at))}</div>` : ''}
    <h3>My three messages</h3>${msgs.length ? `<ul>${msgs.map(m => `<li>${esc(m)}</li>`).join('')}</ul>` : '<i>(add them above)</i>'}
    <h3>My best examples</h3>${c.examples.length ? `<ul>${c.examples.map(e => `<li><b>${esc(e.title)}</b> (${esc((e.skills || []).join(', '))}): ${esc((e.result || '').slice(0, 140))}</li>`).join('')}</ul>` : '<i>(add examples on the My examples page)</i>'}
    <h3>Questions likely for this role</h3><ul>${qs.slice(0, 6).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
    ${notes ? `<h3>About them</h3><div style="white-space:pre-wrap">${esc(notes)}</div>` : ''}
    <h3>Questions to ask them</h3>${asks.length ? `<ul>${asks.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<i>(add some above)</i>'}
    ${c.weak.length ? `<h3>Watch out</h3><div>Practise more: ${esc(c.weak.map(w => w.sub).join(', '))}.</div>` : ''}
    <h3>Reminders</h3><div>Pause before answering. Use STAR: Situation, Task, Action, Result. Say “I” for what you did. Ask for a question to be repeated if needed. Breathe.</div>`;
  };
  $$('.cm,#ca,#cn').forEach(e => { e.oninput = sheet; });
  sheet();
  $('#cprint').onclick = () => window.print();
  $('#csave').onclick = async () => {
    const r = await api('/api/crib/save', {interview_id: q.interview_id || '', job_key: q.job_key || '', messages: $$('.cm').map(x => x.value), asks: $('#ca').value.split('\n').filter(x => x.trim()), notes: $('#cn').value});
    toast(r.ok ? 'Saved.' : r.error, !r.ok);
  };
};

/* ---------- data and settings ---------- */
PAGES.data = async () => {
  const s = await refreshAi(), a = s.ai;
  main.innerHTML = `<h1>Data and settings</h1>
  <div class="grid2"><div class="card"><h3>AI helper</h3><p>${a.ready ? '<b style="color:var(--good)">Ready</b>' : '<b style="color:var(--warm)">Off</b>: ' + esc(a.reason)}</p><p class="small muted">Model: ${esc(a.model || '–')}<br>Used today: ${esc(a.used_today)} of ${esc(a.daily_limit)}<br>Nothing is sent to AI unless you press a button that says so. The AI helper is shared with your other tools. “Ready” only means it is set up: it does not prove the service answers.</p></div>
  <div class="card"><h3>Your data</h3><p class="small">Your answers, examples, dates and results are stored only in this folder:<br><code>${esc(s.data_dir)}</code></p><div class="row"><a class="btn" href="/api/export" download>Export everything</a></div>
  <label for="dx" style="margin-top:12px">Delete everything: type DELETE EVERYTHING</label><div class="row"><input id="dx" type="text"><button class="btn danger" id="ddel">Delete everything</button></div></div></div>
  <div class="card"><h3>Job databases (read-only)</h3><table class="plain">${s.sources.map(x => `<tr><td>${esc(x.label)}</td><td class="muted">${esc(x.key)}</td><td>${x.found ? '<span class="chip">found</span>' : '<span class="chip bad">not found</span>'}</td></tr>`).join('')}</table>
  <p class="small muted">Shortlist: ${s.shortlist ? 'found' : 'not found'} · Application desk: ${s.desk ? 'found' : 'not found'}. A missing database is normal and is skipped. The gym never writes to any of these.</p></div>
  <div class="card tint"><h3>Good to know</h3><ul class="small"><li>Numerical and logical questions, answers and worked solutions are made by code, never AI.</li><li>Verbal and judgement answers are written by hand; judgement answers are opinion and the explanation says why.</li><li>Recordings never leave your browser tab. There is no speech recognition.</li></ul></div>`;
  $('#ddel').onclick = async () => {
    if (!confirm('This permanently deletes all your answers, examples, dates and progress from this app. Continue?')) return;
    const r = await api('/api/delete_all', {confirm: $('#dx').value});
    toast(r.ok ? 'Everything was deleted.' : r.error, !r.ok);
  };
};

start();
