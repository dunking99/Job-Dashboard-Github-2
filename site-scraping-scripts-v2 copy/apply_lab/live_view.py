"""The live view of the apply Chrome tab, lifted from apply/link_test.py (the Test tab) with only the URLs renamed
(/test-frame -> /lab-frame, /test-input -> /lab-input, /test-status -> /lab-status). The code between the two markers
below is a straight copy: Chrome's own video feed, the newest-tab follower, and clicks/keys passed back to the tab.
Do not tidy it; it took a lot of refining there.
"""
import base64
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apply"))
import apply  # noqa: E402  (the real apply.py: only apply.CDP is used here)

# ======== copied from apply/link_test.py: start ========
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



IMG = "alt='The apply Chrome tab' style='width:100%;border:1px solid var(--line);border-radius:10px'"
CANVAS = "role='img' aria-label='The apply Chrome tab' style='display:block;width:100%;border:1px solid var(--line);border-radius:10px'"
LIVE_JS = """<script>
(function(){var img=document.getElementById('live'),w=document.getElementById('wait'),g=img.getContext('2d'),n=-1;
 function later(){return new Promise(function(ok){setTimeout(ok,500)})}
 function draw(){          /* a canvas keeps the last picture until the next one is ready, so it never goes blank */
  fetch('/lab-frame?run=RUN&after='+n,{cache:'no-store'}).then(function(r){
   if(r.status===204)return;
   if(!r.ok)return later();
   var k=+r.headers.get('X-Frame');
   return r.blob().then(createImageBitmap).then(function(b){n=k;
    if(img.width!==b.width||img.height!==b.height){img.width=b.width;img.height=b.height}
    g.drawImage(b,0,0);b.close();img.hidden=false;if(w)w.hidden=true})
  }).catch(later).then(function(){draw()})}
 draw();
 if(!CONTROL)setInterval(function(){
  fetch('/lab-status?run=RUN').then(function(r){return r.text()}).then(function(s){if(s==='done')location.reload()})
 },700);
 if(!CONTROL)return;
 var sent=Promise.resolve(),note=document.getElementById('lost');
 function send(o){o.run='RUN';sent=sent.then(function(){
  return fetch('/lab-input',{method:'POST',body:new URLSearchParams(o)}).then(function(r){note.hidden=r.ok})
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

# ======== copied from apply/link_test.py: end ========


# ---- the only new code in this file: one session at a time, started and ended by the lab server ----
def start_session(run):
    """Same set-up as link_test.run_next: reset the picture, make the session, start the tab follower."""
    if REMOTE:
        REMOTE["stop"].set()
        REMOTE["thread"].join(timeout=15)
    FRAME.update(run=run, jpg=b"")
    REMOTE.update(run=run, live=False, stop=threading.Event(), filled=threading.Event(), pinned=threading.Event(),
                  events=queue.Queue())
    REMOTE["thread"] = threading.Thread(target=watch_chrome, args=(REMOTE,), daemon=True)
    REMOTE["thread"].start()


def end_session():
    """Same as the end of link_test.run_next: tells the follower the work is done so the picture becomes clickable."""
    REMOTE["filled"].set()
    REMOTE["pinned"].wait(timeout=15)


def open_link(run, url):
    """Open the link in a new tab of the apply Chrome and leave it there. Reads and clicks nothing on the page."""
    from playwright.sync_api import sync_playwright
    try:
        if not apply.ensure_apply_chrome():
            print("The apply Chrome is not open.", flush=True)
            return
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(apply.CDP)
            page = browser.contexts[0].new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(1500)
    except Exception:
        traceback.print_exc()
    finally:
        end_session()
