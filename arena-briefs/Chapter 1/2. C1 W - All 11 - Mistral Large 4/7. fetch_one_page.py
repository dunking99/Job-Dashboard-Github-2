"""
=====================================================================
PIECE 1.7  -  CHAPTER 1: FINDING
REQUIREMENT: Politely fetch ONE job page's HTML (to feed piece 1.6). One request per call, honest User-Agent, robots.txt respected, stops on blocks - never retries or evades.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python fetch_one_page.py --demo     |     python fetch_one_page.py --selftest
            python fetch_one_page.py <url>   (saves HTML into pages/)
Depends on: nothing (Python standard library only)
=====================================================================
"""

import hashlib
import ipaddress
import re
import socket
import sys
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser

# We identify honestly. We are NOT pretending to be a browser.
UA = "PersonalJobFinder/1.0 (personal use)"
TIMEOUT = 20            # seconds
MAX_REDIRECTS = 3
MAX_BYTES = 2 * 1024 * 1024   # keep at most 2 MB of the response
# statuses where we STOP immediately: no retry, no changed headers, no proxies
STOP_STATUS = {403, 429, 503}
# small copy of piece 1.6's blocked-phrase list
BLOCK_PHRASES = ["verify you are human", "captcha", "access denied", "unusual traffic",
                 "enable javascript and cookies", "just a moment", "are you a robot"]


def _host_is_private(host):
    """True for localhost / private / loopback / link-local addresses.
    We refuse to fetch those (except in the local demo, see allow_local)."""
    if host in ("localhost",) or host.endswith((".local", ".internal", ".lan")):
        return True
    try:
        ip = ipaddress.ip_address(socket.gethostbyname(host))
    except Exception:
        return True  # cannot resolve -> treat as unsafe, refuse
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved


class _LimitedRedirects(HTTPRedirectHandler):
    """Redirect handler that gives up after MAX_REDIRECTS."""

    def __init__(self):
        self.count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.count += 1
        if self.count > MAX_REDIRECTS:
            raise HTTPError(newurl, code, "too many redirects", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, timeout):
    """One HTTP GET. Returns (status, body_bytes, content_type, truncated, redirects)."""
    req = Request(url, headers={"User-Agent": UA})
    handler = _LimitedRedirects()
    opener = build_opener(handler)
    with opener.open(req, timeout=timeout) as resp:
        data = b""
        while len(data) <= MAX_BYTES:
            chunk = resp.read(65536)
            if not chunk:
                break
            data += chunk
        truncated = len(data) > MAX_BYTES
        if truncated:
            data = data[:MAX_BYTES]
        return resp.status, data, resp.headers.get("Content-Type", ""), truncated, handler.count


def fetch_page(url, timeout=TIMEOUT, allow_local=False):
    """Fetch ONE page. Returns {"ok", "status", "html", "note"}.
    allow_local=True exists ONLY so the offline demo/selftest can use a local
    test server; normal calls keep it False and refuse local/private addresses."""
    out = {"ok": False, "status": 0, "html": "", "note": ""}
    if not url:
        out["note"] = "empty url"
        return out
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        out["note"] = f"rejected: scheme {p.scheme!r} is not http/https"
        return out
    host = p.hostname or ""
    if not allow_local and _host_is_private(host):
        out["note"] = f"rejected: {host} is a local/private address"
        return out
    # robots.txt: one extra request for this site only. If it disallows the
    # path for everyone, we do NOT fetch the page.
    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    try:
        rstatus, rdata, _, _, _ = _get(robots_url, timeout)
        if rstatus == 200:
            rp = RobotFileParser()
            rp.parse(rdata.decode("utf-8", "replace").splitlines())
            if not rp.can_fetch("*", url):
                out["note"] = "disallowed by robots.txt"
                return out
    except HTTPError as e:
        if e.code in (404, 410):
            pass  # no robots.txt means allowed
        else:
            out["note"] = f"robots.txt gave HTTP {e.code}; not fetching the page to be safe"
            return out
    except Exception:
        out["note"] = "could not read robots.txt; not fetching the page to be safe"
        return out
    # the one real request
    try:
        status, data, ctype, truncated, redirects = _get(url, timeout)
    except HTTPError as e:
        out["status"] = e.code
        if e.code in STOP_STATUS:
            out["note"] = f"HTTP {e.code}; stopped (no retry, no changed headers, no proxies)"
        else:
            out["note"] = f"HTTP error {e.code}"
        return out
    except Exception as e:
        out["note"] = f"request failed: {type(e).__name__}: {e}"
        return out
    if "text/html" not in ctype.lower():
        out["status"] = status
        out["note"] = f"not HTML (Content-Type: {ctype}); ignored"
        return out
    text = data.decode("utf-8", "replace")
    if any(ph in text.lower() for ph in BLOCK_PHRASES):
        out["status"] = status
        out["note"] = "page looks like a verification/CAPTCHA page; stopped, nothing else done"
        return out
    out.update(ok=True, status=status, html=text,
               note=("truncated at 2 MB" if truncated
                     else f"ok, {len(text)} chars, {redirects} redirect(s)"))
    return out


# ------------------------------------------------------------------
# offline demo / selftest: a tiny local HTTP server in a thread
# ------------------------------------------------------------------
def _start_server():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _html(self, code, body):
            self.send_response(code)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/robots.txt":
                body = b"User-agent: *\nDisallow: /secret\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/good":
                self._html(200, b"<html><body><h1>Graduate Analyst</h1><p>" + b"word " * 100 + b"</p></body></html>")
            elif self.path == "/forbidden":
                self._html(403, b"no")
            elif self.path == "/loop":
                self.send_response(302)
                self.send_header("Location", "/loop")
                self.end_headers()
            elif self.path == "/slow":
                time.sleep(5)
                self._html(200, b"slow")
            elif self.path == "/big":
                self._html(200, b"<html>" + b"x" * (3 * 1024 * 1024))
            elif self.path == "/secret":
                self._html(200, b"secret stuff")
            else:
                self._html(404, b"nope")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def demo():
    print("=== PIECE 1.7 DEMO (fetch_one_page.py) - local test server, no internet ===")
    srv, base = _start_server()
    for path in ("/good", "/forbidden", "/loop", "/secret", "/big"):
        r = fetch_page(base + path, timeout=3, allow_local=True)  # allow_local only for this demo server
        print(f"{path:<12} ok={r['ok']} status={r['status']} note={r['note']}")
    r = fetch_page(base + "/slow", timeout=1, allow_local=True)
    print(f"{'/slow':<12} ok={r['ok']} note={r['note']}")
    r = fetch_page("http://127.0.0.1:9/x")  # default allow_local=False -> refused before any request
    print(f"{'private':<12} ok={r['ok']} note={r['note']}")
    srv.shutdown()


def selftest():
    srv, base = _start_server()
    # good page
    r = fetch_page(base + "/good", timeout=5, allow_local=True)
    assert r["ok"] and r["status"] == 200 and "Graduate Analyst" in r["html"]
    # 403 stops without retry
    r = fetch_page(base + "/forbidden", timeout=5, allow_local=True)
    assert not r["ok"] and r["status"] == 403 and "stopped" in r["note"]
    # private address rejected
    r = fetch_page("http://127.0.0.1:9/x")
    assert not r["ok"] and "private" in r["note"]
    r = fetch_page("http://10.1.2.3/x")
    assert not r["ok"] and "private" in r["note"]
    # non-HTTP scheme rejected
    r = fetch_page("file:///etc/passwd")
    assert not r["ok"] and "scheme" in r["note"]
    # redirect limit
    r = fetch_page(base + "/loop", timeout=5, allow_local=True)
    assert not r["ok"] and ("redirect" in r["note"] or "HTTP" in r["note"])
    # timeout
    r = fetch_page(base + "/slow", timeout=1, allow_local=True)
    assert not r["ok"] and "failed" in r["note"]
    # robots.txt disallow
    r = fetch_page(base + "/secret", timeout=5, allow_local=True)
    assert not r["ok"] and "robots" in r["note"]
    # oversized body truncated to 2 MB
    r = fetch_page(base + "/big", timeout=5, allow_local=True)
    assert r["ok"] and len(r["html"].encode("utf-8")) <= MAX_BYTES and "truncated" in r["note"]
    srv.shutdown()
    print("SELFTEST PASSED")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--demo" in sys.argv:
        demo()
        return
    if "--selftest" in sys.argv:
        selftest()
        return
    if not args:
        print("usage: python fetch_one_page.py <url>   |   --demo   |   --selftest")
        return
    url = args[0]
    res = fetch_page(url)
    print(f"ok={res['ok']} status={res['status']} note={res['note']}")
    if res["ok"]:
        pages = Path(__file__).resolve().parent / "pages"
        pages.mkdir(exist_ok=True)
        name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".html"
        (pages / name).write_text(res["html"], encoding="utf-8")
        print(f"saved HTML to pages/{name} (feed it to piece 1.6: parse_job_page)")


if __name__ == "__main__":
    main()
