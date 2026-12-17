"""Apply Lab: a page to refine the one-message-per-page AI fill, apart from the Apply Desk.

Run from this folder:  ../../venv-mac/bin/python -u server.py     Open: http://127.0.0.1:8540
Steps built so far: the live view of the apply Chrome tab (lifted from the Test tab), the real code it imports, and a
preview of the message the AI would be sent. Nothing here clicks Apply, Next or Submit, or sends a request to the AI.
"""
import html
import os
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "apply"))

import live_reload  # noqa: E402
import live_view  # noqa: E402
import lab_ai  # noqa: E402
import flow  # noqa: E402
import apply  # noqa: E402
from fillers import engine  # noqa: E402
import json  # noqa: E402
import traceback  # noqa: E402

PORT = int(os.environ.get("LAB_PORT", "8542"))
e = html.escape
CSS = (HERE / "lab.css").read_text(encoding="utf-8")
RUNS = {"n": 0}
RESULT = {"run": 0, "running": False, "res": None, "mode": "script"}   # the last full fill, like a Test tab row
MODES = {"script": "Script (stored answers and rules)", "ai": "AI (the model answers each box)"}

# What the lab uses from the real apply/ code (imported, not copied). Shown on the page so a missing one is visible.
REAL = [("apply", "ensure_apply_chrome", "starts or reaches the apply Chrome (9224)"),
        ("apply", "platform_of", "picks the platform from a link"),
        ("apply", "load_me", "your stored details"),
        ("engine", "scan", "reads every question on the open page"),
        ("engine", "fill_field", "types, picks or ticks one box"),
        ("engine", "find_next", "finds the Next button"),
        ("engine", "looks_like_review", "spots the Review page"),
        ("engine", "SKIP_RE", "page furniture the filler ignores"),
        ("workday", "start", "Workday: job advert, Apply, Apply Manually"),
        ("keychain", "get", "passwords from the macOS Keychain")]

SAMPLE = [{"n": 3, "label": "Phone Device Type", "kind": "choice", "opts": ["Landline (Personal)", "Mobile (Personal)"]},
          {"n": 5, "label": "Highest level of education", "kind": "choice",
           "opts": ["GCSE or equivalent", "A-level or equivalent", "Undergraduate degree", "Postgraduate degree"]},
          {"n": 6, "label": "Why do you want to join us?", "kind": "written"},
          {"n": 7, "label": "I agree to the data protection notice", "kind": "checkbox"}]


def real_code_rows():
    import apply
    import fillers
    from fillers import engine
    mods = {"apply": apply, "engine": engine, "workday": fillers.get("Workday")}
    try:
        import keychain
        mods["keychain"] = keychain
    except Exception:
        mods["keychain"] = None
    rows = []
    for mod, name, what in REAL:
        ok = mods.get(mod) is not None and hasattr(mods[mod], name)
        rows.append(f"<tr><td><code>{mod}.{name}</code></td><td>{e(what)}</td>"
                    f"<td><span class='pill {'st-ready' if ok else 'st-todo'}'>{'found' if ok else 'MISSING'}</span></td></tr>")
    return "".join(rows)


def page(body):
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Apply Lab</title><style>{CSS}</style></head><body>"
            "<header><div class='brand'><span class='mark'><i></i><i></i><i></i></span>Apply Lab</div>"
            "<span class='sp'></span><span class='meta'>Not connected to the Apply Desk</span></header>"
            f"<main>{body}</main></body></html>")


def run_card(run):
    s = live_view.REMOTE
    if str(run) != str(s.get("run")):
        return ""
    if not s["pinned"].is_set():
        return ("<div class='card'><h2>Chrome tab</h2><p id='wait' class='muted'>Waiting for the first picture...</p>"
                f"<canvas id='live' {live_view.CANVAS} hidden></canvas></div>" + live_view.live_js(run, False))
    if live_view.live_session(run):
        return ("<div class='card'><h2>Chrome tab (live)</h2><p class='small muted'>Click in the picture, then type, scroll "
                "or paste. It is the real page.</p><p id='lost' class='banner' hidden>That did not reach Chrome. "
                f"Reload this page.</p><canvas id='live' {live_view.CANVAS}></canvas></div>" + live_view.live_js(run, True))
    if live_view.frame(run):
        return f"<div class='card'><h2>Last view of Chrome</h2><img src='/lab-frame?run={int(run)}' {live_view.IMG}></div>"
    return "<div class='card'><p>The tab could not be shown. Is the apply Chrome open?</p></div>"


def go(run, url, mode):
    """Same as link_test.run_next: live view on, apply.fill_job does everything (open, reach the form, fill, next pages)."""
    live_view.start_session(run)
    RESULT.update(run=run, running=True, res=None, mode=mode)
    token = engine.ANSWER_MODE.set(mode)
    try:
        RESULT["res"] = apply.fill_job(url=url, platform=None, watch=True)
    except Exception as ex:
        traceback.print_exc()
        RESULT["res"] = {"status": "error", "reason": f"Fill error: {ex}", "filled": [], "left": []}
    finally:
        engine.ANSWER_MODE.reset(token)
    live_view.end_session()
    RESULT["running"] = False


def result_card(run):
    if str(run) != str(RESULT["run"]):
        return ""
    if RESULT["running"] or not RESULT["res"]:
        return "<div class='card'><h2>Filling...</h2><p class='small muted'>Watch the picture below. This page updates when it stops.</p></div>"
    r = RESULT["res"]
    return ("<div class='card'><h2>Result: " + e(str(r.get("status", ""))) + "</h2><p>" + e(str(r.get("reason", ""))) + "</p>"
            f"<p class='small muted'>Mode: {e(RESULT['mode'])}. Page reached: {e(str(r.get('page', '')))}</p>"
            "<h2>Filled</h2>" + table([(x.get("page", ""), x.get("question", "")[:70], str(x.get("value", ""))[:60], x.get("source", ""))
                                       for x in r.get("filled", [])], ["Page", "Question", "Value", "Source"])
            + "<h2>Left for you</h2>" + table([(x.get("page", ""), x.get("question", "")[:70], "yes" if x.get("req") else "", x.get("why", ""))
                                               for x in r.get("left", [])], ["Page", "Question", "Required", "Why"]) + "</div>")


def table(rows, cols):
    head = "".join(f"<th>{c}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{e(str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return f"<table class='list'><tr>{head}</tr>{body}</table>" if rows else "<p class='muted small'>(none)</p>"


def flow_card():
    S = flow.STATE
    btn = lambda path, text, cls="": f"<form method='post' action='{path}' style='display:inline'><button class='{cls}'>{text}</button></form>"
    out = ["<div class='card'><h2>The flow, one button per step</h2><p class='small muted'>Nothing here presses Next, "
           "Submit or Apply. Work on the tab shown above: the newest tab in the apply Chrome.</p><div class='row'>"
           + btn("/start", "0. Start application (clicks Apply)", "ghost") + btn("/scan", "1. Scan page", "ghost") + btn("/fill", "2. Script fill", "go")
           + btn("/ask", "3. Ask AI (sends a request)", "go") + btn("/apply", "4. Type AI answers", "go") + "</div>"]
    if flow.busy():
        out.append("<p class='banner'>A step is running. Reload in a few seconds.</p>")
    if S["error"]:
        out.append(f"<p class='banner bad'>{e(S['error'])}</p>")
    if S["url"]:
        out.append(f"<p class='small muted'>{e(S['platform'])} - {e(S['title'][:80])}</p>")
    if S["fields"]:
        out.append("<h2>Boxes on the page</h2>" + table([(f["n"], f["label"][:70], f["kind"], "yes" if f["req"] else "",
                                                          " ; ".join(map(str, f["opts"]))[:80], f["value"][:40])
                                                         for f in S["fields"]], ["#", "Question", "Type", "Required", "Options", "Now holds"]))
    if S["left"]:
        out.append("<h2>Left for the AI (script had no answer)</h2>" + table(
            [(f["n"], lab_ai.question_line(f["n"], f["label"], f["kind"], f["opts"])) for f in S["left"]], ["#", "As it will be sent"]))
    if S["message"]:
        out.append("<h2>Exactly what was sent</h2><pre class='out'>" + e(S["message"]) + "</pre>"
                   "<h2>Exactly what came back</h2><pre class='out'>" + e(S["raw"]) + "</pre><h2>Match check</h2>"
                   + table([(n, a if a is not None else "-", why, S["applied"].get(n, "")) for n, (a, why) in S["answers"].items()],
                           ["#", "Usable answer", "Check", "Typed in?"]))
    if S["log"]:
        out.append("<h2>Filler log</h2><pre class='out'>" + e(S["log"][-3000:]) + "</pre>")
    return "".join(out) + "</div>"


def home(run="", msg=""):
    preview = lab_ai.build_message(SAMPLE, job="Example Graduate Scheme 2027 at Example Ltd")
    return page(
        (f"<div class='banner'>{e(msg)}</div>" if msg else "")
        + "<div class='card'><h1>Paste a link</h1><p class='muted small'>Opens it in the apply Chrome, gets to the form and fills it, "
          "like the Test tab in the Desk. It never presses Submit.</p><form method='post' action='/go' class='row'>"
          "<input type='text' name='url' required style='flex:1;min-width:320px' placeholder='Paste a link'>"
          "<select name='mode'>" + "".join(f"<option value='{m}'>Fill with: {e(t)}</option>" for m, t in MODES.items()) + "</select>"
          "<button class='go'>Fill</button></form></div>"
        + (result_card(run) if run else "")
        + (run_card(run) if run else "")
        + "<div class='card'><h2>Real code this page uses</h2><p class='small muted'>Imported from <code>apply/</code>, "
          "not copied.</p><table class='list'><tr><th>Function</th><th>What it does</th><th></th></tr>"
        + real_code_rows() + "</table></div>"
        + "<div class='card'><h2>The message the AI would get (example, not sent)</h2><p class='small muted'>Section 1 is "
          "<code>apply_lab/about_me.md</code> without its # lines. Section 2 is the numbered list of the boxes the script "
          "could not fill.</p><pre class='out'>" + e(preview) + "</pre>"
        + "<h2>What it must send back</h2><pre class='out'>" + e(lab_ai.SYSTEM) + "</pre></div>")


def origin_ok(value):
    host = (urllib.parse.urlparse(value).hostname or "").lower() if value else ""
    return host in ("127.0.0.1", "localhost")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="text/html; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def redirect(self, to):
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        try:
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            run = (q.get("run") or [""])[0]
            if u.path == "/":
                return self.send(200, home(run, (q.get("msg") or [""])[0]))
            if u.path == "/lab-frame":           # ?after=N waits for a newer picture than N (copied from the Desk's /test-frame)
                after = (q.get("after") or [""])[0]
                if not after:
                    jpg = live_view.frame(run)
                    return self.send(200, jpg, "image/jpeg") if jpg else self.send(404, "no picture yet", "text/plain")
                try:
                    n, jpg = live_view.next_frame(run, int(after))
                    if not jpg:
                        return self.send(204 if live_view.frame(run) else 404, "", "text/plain")
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(jpg)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Frame", str(n))
                    self.end_headers()
                    return self.wfile.write(jpg)
                except (BrokenPipeError, ConnectionResetError):
                    return
            if u.path == "/lab-status":
                s = live_view.REMOTE
                done = str(s.get("run")) != run or s["pinned"].is_set()
                return self.send(200, "done" if done else "running", "text/plain")
            self.send(404, "not found", "text/plain")
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        origin = self.headers.get("Origin") or self.headers.get("Referer")
        if origin and not origin_ok(origin):
            return self.send(403, "Untrusted origin", "text/plain")
        n = int(self.headers.get("Content-Length") or 0)
        f = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8")).items()}
        u = urllib.parse.urlparse(self.path)
        if u.path == "/go":
            url = (f.get("url") or "").strip()
            mode = f.get("mode") if f.get("mode") in MODES else "script"
            p = urllib.parse.urlparse(url)
            if p.scheme not in ("http", "https") or not p.netloc:
                return self.redirect("/?msg=" + urllib.parse.quote("Paste a full link starting with http:// or https://"))
            if RESULT["running"]:
                return self.redirect("/?msg=" + urllib.parse.quote("A fill is still running."))
            RUNS["n"] += 1
            threading.Thread(target=go, args=(RUNS["n"], url, mode), daemon=True).start()
            time.sleep(0.3)
            return self.redirect(f"/?run={RUNS['n']}")
        if u.path == "/open":
            url = (f.get("url") or "").strip()
            p = urllib.parse.urlparse(url)
            if p.scheme not in ("http", "https") or not p.netloc:
                return self.redirect("/?msg=" + urllib.parse.quote("Paste a full link starting with http:// or https://"))
            RUNS["n"] += 1
            live_view.start_session(RUNS["n"])
            threading.Thread(target=live_view.open_link, args=(RUNS["n"], url), daemon=True).start()
            return self.redirect(f"/?run={RUNS['n']}")
        if u.path in ("/start", "/scan", "/fill", "/ask", "/apply"):
            step = {"/start": flow.start_app, "/scan": flow.scan_page, "/fill": flow.script_fill, "/ask": flow.ask_ai, "/apply": flow.apply_ai}[u.path]
            name = {"/start": "Start application", "/scan": "Scan page", "/fill": "Script fill", "/ask": "Ask AI", "/apply": "Type AI answers"}[u.path]
            msg = step()
            RUNS["n"] += 1                       # show the tab that was just worked on, live
            live_view.start_session(RUNS["n"])
            threading.Thread(target=live_view.end_session, daemon=True).start()
            done = msg or f"Done: {name}. {len(flow.STATE['fields'])} boxes on the page, {len(flow.STATE['left'])} left for the AI. Results are below."
            return self.redirect(f"/?run={RUNS['n']}&msg=" + urllib.parse.quote(done))
        if u.path == "/lab-input":               # clicks and keys on the live picture (copied from the Desk's /test-input)
            return self.send(200, "ok") if live_view.send_input(f) else self.send(409, "not live", "text/plain")
        self.send(404, "not found", "text/plain")


def main():
    live_reload.watch(busy=lambda: RESULT["running"] or flow.busy() or (bool(live_view.REMOTE) and not live_view.REMOTE["pinned"].is_set()))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Apply Lab on http://127.0.0.1:{PORT}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
