"""The Desk's Test tab: paste any application link, watch the filler work, keep a verdict per site.

The test_runs table (in desk.sqlite) is both the queue and the log. Desk's one fill worker runs these, so a test never
drives the apply Chrome at the same time as another fill. Nothing here writes answers, fill records or job status.
"""
import base64
import html
import json
import queue
import threading
import time
import traceback
import urllib.parse
from datetime import datetime

import apply
import fillers
from fillers import engine

e = html.escape
MARKS = ("works", "problems", "doesn't work")
MODES = {"script": "Script (stored answers and rules)", "ai": "AI (the model answers each box)"}
MARK_CLASS = {"works": "st-ready", "problems": "st-interview", "doesn't work": "st-todo"}
FILL_FAILURES = ("Could not fill", "Box threw", "Platform hook", "Box did not")   # the filler failing, not a missing answer


def now():
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS test_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, platform TEXT,
        status TEXT DEFAULT 'pending', result TEXT, reason TEXT, mark TEXT DEFAULT '', filled TEXT, left TEXT,
        watch INTEGER DEFAULT 1, created_at TEXT, finished_at TEXT, mode TEXT DEFAULT 'script')""")
    if "mode" not in {r[1] for r in c.execute("pragma table_info(test_runs)")}:      # tables made before the toggle
        c.execute("alter table test_runs add column mode TEXT DEFAULT 'script'")


def recover(c):
    """At Desk start: a test left 'running' was cut off."""
    init(c)
    c.execute("update test_runs set status='done', result='error', reason='Desk restarted during the test', finished_at=? "
              "where status='running'", (now(),))
    c.commit()


def add(c, url, platform="", watch=True, mode="script"):
    url = (url or "").strip()
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError("Paste a full link starting with http:// or https://")
    if mode not in MODES:
        raise ValueError("Fill with must be Script or AI")
    init(c)
    cur = c.execute("insert into test_runs(url, platform, watch, mode, created_at) values(?,?,?,?,?)",
                    (url, platform or apply.platform_of(url), int(watch), mode, now()))
    c.commit()
    return cur.lastrowid


def verdict(result, reason, filled, left):
    """Suggested mark. Blank = nothing to judge (job closed, or stopped before any box for a sign-in or check)."""
    if result == "closed":
        return ""
    failed = any(str(i.get("why", "")).startswith(FILL_FAILURES) for i in left)
    if not filled:
        return "" if result == "needs_you" and not failed else "doesn't work"
    return "problems" if failed or result in ("stuck", "error") else "works"


FRAME = {"run": None, "jpg": b"", "n": 0}       # newest picture of the filler's tab (one test runs at a time)
NEW = threading.Condition()                      # signalled for every new picture
REMOTE = {}                                      # the one live session: run, stop, filled, pinned, events, thread
KEYS = {"Enter", "Tab", "Shift+Tab", "Backspace", "Delete", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
        "Meta+a"}


def act(page, ev):
    """Do in the real tab what Alex did on the picture. x and y are fractions of the picture."""
    if ev["t"] in ("click", "scroll"):
        w, h = page.evaluate("[innerWidth, innerHeight]")
        x, y = min(max(ev["x"], 0), 1) * w, min(max(ev["y"], 0), 1) * h
        if ev["t"] == "click":
            page.mouse.click(x, y)
        else:
            page.mouse.move(x, y)
            page.mouse.wheel(0, ev["dy"])
    elif ev["t"] == "text":
        (page.keyboard.type if len(ev["v"]) == 1 else page.keyboard.insert_text)(ev["v"])
    elif ev["t"] == "key" and ev["v"] in KEYS:
        page.keyboard.press(ev["v"])


def put_frame(run, jpg):
    with NEW:
        FRAME.update(run=run, jpg=jpg, n=FRAME["n"] + 1)
        NEW.notify_all()


def screencast(run, page):
    """Chrome's own video feed of one tab: a JPEG each time the page changes. Returns the session, to stop it."""
    cdp = page.context.new_cdp_session(page)

    def on_frame(ev):
        put_frame(run, base64.b64decode(ev["data"]))
        try:
            cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})   # Chrome waits for this before the next
        except Exception:
            pass                                       # feed already stopped

    cdp.on("Page.screencastFrame", on_frame)
    put_frame(run, page.screenshot(type="jpeg", quality=70, caret="initial", timeout=5000))   # a still page sends nothing
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 70, "maxWidth": 1800, "maxHeight": 1400})
    return cdp


def watch_chrome(s, cdp=apply.CDP):
    """Its own connection to the apply Chrome. While the fill runs it shows the newest tab; afterwards it stays on that
    tab, passes on Alex's clicks and keys, and ends when another test starts or the tab is closed."""
    from playwright.sync_api import sync_playwright

    def newest(browser):
        browser.contexts[0].cookies()            # any round trip: without one, tabs opened since are never seen
        tabs = [t for t in browser.contexts[0].pages if t.url.startswith("http")]
        front = [t for t in tabs if t.evaluate("document.visibilityState") == "visible"] or tabs
        return front[-1] if front else None

    try:
        with sync_playwright() as p:
            browser = page = feed = None
            looked = 0.0
            while not s["stop"].is_set():
                try:
                    if not s["live"]:                        # filling: follow the filler from tab to tab
                        filled = s["filled"].is_set()
                        if filled or time.time() - looked > 0.5:
                            looked = time.time()
                            browser = browser or p.chromium.connect_over_cdp(cdp, timeout=5000)
                            latest = newest(browser)
                            if latest and latest != page:
                                if feed:
                                    feed.detach()
                                    feed = None
                                page = latest
                                feed = screencast(s["run"], page)
                        if filled:
                            if not page:
                                return
                            s["live"] = True                  # from here Alex can click in it
                            s["pinned"].set()
                    elif page.is_closed() or not browser.is_connected():
                        return
                    while s["live"] and not s["events"].empty():
                        act(page, s["events"].get())
                    if page:
                        page.wait_for_timeout(15)             # Playwright delivers the pictures while it waits
                    else:
                        s["filled"].wait(0.2)
                except Exception:
                    if s["live"]:
                        if not page.is_closed():              # closing the tab just ends the session
                            traceback.print_exc()
                            time.sleep(0.2)
                    else:
                        browser = page = feed = None          # Chrome not up yet, or the tab changed: try again
                        if s["filled"].is_set():
                            traceback.print_exc()
                            return
                        s["filled"].wait(0.5)
    except Exception:
        traceback.print_exc()
    finally:
        s["live"] = False
        s["pinned"].set()


def next_frame(tid, after):
    """(number, jpg) of a picture the page has not had yet, waiting up to 2s for one. (after, b"") if none came."""
    with NEW:
        NEW.wait_for(lambda: FRAME["n"] != after, timeout=2)
        if str(FRAME["run"]) != str(tid) or FRAME["n"] == after:
            return after, b""
        return FRAME["n"], FRAME["jpg"]


def live_session(tid):
    """The session Alex can click in: this run's, after the fill has finished and while its tab is open."""
    return REMOTE if str(REMOTE.get("run")) == str(tid) and REMOTE.get("live") else None


def send_input(f):
    s = live_session(f.get("run", ""))
    try:
        ev = {"t": f["t"], "v": f.get("v", "")[:5000], "x": float(f.get("x") or 0), "y": float(f.get("y") or 0),
              "dy": max(-3000.0, min(3000.0, float(f.get("dy") or 0)))}
    except (KeyError, ValueError):
        return False
    if s:
        s["events"].put(ev)
    return bool(s)


def frame(tid):
    return FRAME["jpg"] if str(FRAME["run"]) == str(tid) else b""


def status_of(c, tid):
    init(c)
    r = c.execute("select status from test_runs where id=?", (tid,)).fetchone()
    return r[0] if r else "done"


def run_next(connect):
    """Run the oldest waiting test. False when there is none. `connect` opens desk.sqlite."""
    c = connect()
    init(c)
    row = c.execute("select id, url, platform, watch, mode from test_runs where status='pending' order by id limit 1").fetchone()
    if not row:
        c.close()
        return False
    tid, url, plat, watch, mode = row
    c.execute("update test_runs set status='running' where id=?", (tid,))
    c.commit()
    c.close()
    if REMOTE:
        REMOTE["stop"].set()
        REMOTE["thread"].join(timeout=15)
    FRAME.update(run=tid, jpg=b"")
    REMOTE.update(run=tid, live=False, stop=threading.Event(), filled=threading.Event(), pinned=threading.Event(),
                  events=queue.Queue())
    REMOTE["thread"] = threading.Thread(target=watch_chrome, args=(REMOTE,), daemon=True)
    REMOTE["thread"].start()
    token = engine.ANSWER_MODE.set(mode or "script")
    try:
        res = apply.fill_job(url=url, platform=plat or None, watch=bool(watch), create_account=True)
        result, reason = res.get("status", "error"), res.get("reason", "")
        filled, left = res.get("filled", []), res.get("left", [])
    except Exception as ex:
        traceback.print_exc()
        result, reason, filled, left = "error", f"Fill error: {ex}", [], []
    finally:
        engine.ANSWER_MODE.reset(token)
    REMOTE["filled"].set()
    REMOTE["pinned"].wait(timeout=15)
    c = connect()
    c.execute("update test_runs set status='done', result=?, reason=?, mark=?, filled=?, left=?, finished_at=? where id=?",
              (result, reason, verdict(result, reason, filled, left), json.dumps(filled), json.dumps(left), now(), tid))
    c.commit()
    c.close()
    return True


def set_mark(c, tid, mark):
    if mark in MARKS or mark == "":
        c.execute("update test_runs set mark=? where id=?", (mark, tid))
        c.commit()


# ---------------------------------------------------------------- pages (bodies only; desk.page wraps them)
IMG = "alt='The apply Chrome tab' style='width:100%;border:1px solid var(--line);border-radius:10px'"
CANVAS = "role='img' aria-label='The apply Chrome tab' style='display:block;width:100%;border:1px solid var(--line);border-radius:10px'"
LIVE_JS = """<script>
(function(){var img=document.getElementById('live'),w=document.getElementById('wait'),g=img.getContext('2d'),n=-1;
 function later(){return new Promise(function(ok){setTimeout(ok,500)})}
 function draw(){          /* a canvas keeps the last picture until the next one is ready, so it never goes blank */
  fetch('/test-frame?run=RUN&after='+n,{cache:'no-store'}).then(function(r){
   if(r.status===204)return;
   if(!r.ok)return later();
   var k=+r.headers.get('X-Frame');
   return r.blob().then(createImageBitmap).then(function(b){n=k;
    if(img.width!==b.width||img.height!==b.height){img.width=b.width;img.height=b.height}
    g.drawImage(b,0,0);b.close();img.hidden=false;if(w)w.hidden=true})
  }).catch(later).then(function(){draw()})}
 draw();
 if(!CONTROL)setInterval(function(){
  fetch('/test-status?run=RUN').then(function(r){return r.text()}).then(function(s){if(s==='done')location.reload()})
 },700);
 if(!CONTROL)return;
 var sent=Promise.resolve(),note=document.getElementById('lost');
 function send(o){o.run='RUN';sent=sent.then(function(){
  return fetch('/test-input',{method:'POST',body:new URLSearchParams(o)}).then(function(r){note.hidden=r.ok})
 }).catch(function(){note.hidden=false})}
 function at(ev){return{x:ev.offsetX/img.clientWidth,y:ev.offsetY/img.clientHeight}}
 img.tabIndex=0;
 img.addEventListener('mousedown',function(ev){ev.preventDefault();img.focus({preventScroll:true})});
 img.addEventListener('click',function(ev){var o=at(ev);o.t='click';send(o)});
 var dy=0,timer=null;
 img.addEventListener('wheel',function(ev){ev.preventDefault();dy+=ev.deltaY;var o=at(ev);
  if(!timer)timer=setTimeout(function(){o.t='scroll';o.dy=dy;dy=0;timer=null;send(o)},30)},{passive:false});
 img.addEventListener('keydown',function(ev){
  if((ev.metaKey||ev.ctrlKey)&&ev.key!=='a')return;          /* copy, paste, reload stay the browser's own */
  ev.preventDefault();
  if(ev.metaKey||ev.ctrlKey)send({t:'key',v:'Meta+a'});
  else if(ev.key.length===1)send({t:'text',v:ev.key});
  else send({t:'key',v:(ev.shiftKey&&ev.key==='Tab'?'Shift+':'')+ev.key})});
 document.addEventListener('paste',function(ev){
  if(document.activeElement!==img)return;ev.preventDefault();send({t:'text',v:ev.clipboardData.getData('text')})});
})();
</script>"""


def live_js(tid, control):
    return LIVE_JS.replace("RUN", str(int(tid))).replace("CONTROL", "true" if control else "false")


def site_of(platform, url):
    return platform or urllib.parse.urlparse(url).netloc


def pill(mark, status="done"):
    if status != "done":
        return f"<span class='pill'>{'waiting' if status == 'pending' else 'running'}</span>"
    return f"<span class='pill {MARK_CLASS.get(mark, '')}'>{e(mark or 'not judged')}</span>"


def list_body(c, msg=""):
    init(c)
    rows = c.execute("select id, url, platform, status, result, mark, created_at from test_runs order by id desc").fetchall()
    opts = "".join(f"<option>{e(p)}</option>" for p in fillers.supported())
    mode_opts = "".join(f"<option value='{m}'>Fill with: {e(label)}</option>" for m, label in MODES.items())
    out = [f"<div class='banner'>{e(msg)}</div>" if msg else "",
           "<div class='card'><h1>Test a link</h1><p class='muted small'>Fills the form in the apply Chrome with your real "
           "details and saved answers, with a general CV (not tailored) and no cover letter. It may sign in and press Next. "
           "It never creates an account or presses Submit, but some sites save drafts.</p>"
           "<form method='post' action='/test' class='row'><input type='text' name='url' required style='flex:1;min-width:320px' "
           "placeholder='Paste an application page link'>"
           f"<select name='platform'><option value=''>Site type: auto</option>{opts}</select>"
           f"<select name='mode' title='Who answers the questions'>{mode_opts}</select>"
           "<label class='chk'><input type='checkbox' name='watch' value='1' checked> Wait for me at sign-ins</label>"
           "<button class='go'>Fill</button></form></div>"]
    sites = {}                                   # newest judged mark per site (rows are newest first)
    for _, url, plat, status, _, mark, at in rows:
        s = sites.setdefault(site_of(plat, url), {"n": 0, "mark": "", "at": at})
        s["n"] += 1
        s["mark"] = s["mark"] or (mark if status == "done" else "")
    if rows:
        out.append("<div class='card'><h2>By site</h2><table class='list'><tr><th>Site</th><th>Latest verdict</th>"
                   "<th>Tests</th><th>Last tested</th></tr>")
        out += [f"<tr><td>{e(n)}</td><td>{pill(s['mark'])}</td><td>{s['n']}</td><td class='small'>{e(s['at'][:16])}</td></tr>"
                for n, s in sorted(sites.items())]
        out.append("</table></div><div class='card'><h2>Every test</h2><table class='list'><tr><th>When</th><th>Site</th>"
                   "<th>Link</th><th>Result</th><th>Verdict</th></tr>")
        out += [f"<tr><td class='small'>{e(at[:16])}</td><td>{e(site_of(plat, url))}</td>"
                f"<td class='small'><a href='/test?run={tid}'>{e(url[:80])}</a></td>"
                f"<td class='small'>{e((result or '').replace('_', ' '))}</td><td>{pill(mark, status)}</td></tr>"
                for tid, url, plat, status, result, mark, at in rows]
        out.append("</table></div>")
    return "".join(out)


def run_body(c, tid, msg="", teach=None):
    init(c)
    r = c.execute("select url, platform, status, result, reason, mark, filled, left, mode from test_runs where id=?", (tid,)).fetchone()
    if not r:
        return None
    url, plat, status, result, reason, mark, filled, left, mode = r
    out = [f"<p class='small'><a href='/test'>&larr; Test</a></p>",
           f"<div class='banner ok'>{e(msg)}</div>" if msg else "",
           f"<div class='card'><h1>{e(site_of(plat, url))} {pill(mark, status)}</h1>"
           f"<p class='small'><a href='{e(url)}' target='_blank' rel='noopener'>{e(url)}</a></p>"
           f"<p class='small muted'>Filled with: {e(MODES.get(mode or 'script', mode))}</p>"]
    if status != "done":
        out.append("<p>Watch while it fills; you can click and type here once it has finished. It may wait up to "
                   "10 minutes in the apply Chrome window for you to sign in or pass a check.</p>"
                    f"<p id='wait' class='muted'>Waiting for the first picture...</p><canvas id='live' {CANVAS} hidden></canvas></div>"
                   + live_js(tid, False))
        return "".join(out)
    options = "".join(f"<option value=\"{e(m)}\"{' selected' if m == mark else ''}>{e(m or 'not judged')}</option>"
                      for m in ("",) + MARKS)
    out.append(f"<p><b>{e((result or '').replace('_', ' '))}</b>: {e(reason or '')}</p>"
               f"<form method='post' action='/test-mark' class='row'><input type='hidden' name='run' value='{tid}'>"
               f"<span class='small muted'>Your verdict</span><select name='mark'>{options}</select><button>Save</button></form></div>")
    if live_session(tid):
        out.append("<div class='card'><h2>Chrome tab (live)</h2><p class='small muted'>Click in the picture, then type, "
                   "scroll or paste. It is the real form: pressing its Submit button here sends the application.</p>"
                   "<p id='lost' class='banner' hidden>That did not reach Chrome. Reload this page.</p>"
                    f"<canvas id='live' {CANVAS}></canvas></div>" + live_js(tid, True))
    elif frame(tid):
        out.append(f"<div class='card'><h2>Last view of Chrome</h2><img src='/test-frame?run={int(tid)}' {IMG}></div>")
    for title, items, col, field in (("Filled", json.loads(filled or "[]"), "Value", "value"),
                                     ("Left blank", json.loads(left or "[]"), "Why", "why")):
        out.append(f"<div class='card'><h2>{title} ({len(items)})</h2><table class='list'><tr><th>Question</th><th>{col}</th></tr>")
        for i in items:
            question = str(i.get("question", ""))
            # offered where the answer is missing or was the AI's choice of type
            unsure = field == "why" or i.get("source") == "guess"
            out.append(f"<tr><td>{e(question)}{' <span class=req>*</span>' if i.get('req') else ''}"
                       f"{teach(question, f'/test?run={int(tid)}') if teach and unsure else ''}</td>"
                       f"<td class='small'>{e(str(i.get(field, '')))}</td></tr>")
        out.append("</table></div>")
    return "".join(out)
