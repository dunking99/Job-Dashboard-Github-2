"""Full advert text. Fetched only from a job's own public page (JSON-LD or a public job-board API first, the visible page last),
politely, never past a block, kept in our own table with where and when it came from."""
import html
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from . import core, settings, textutil

UA = "PersonalJobFinder/1.0"
MAX_BYTES = 1_500_000
TIMEOUT = 15
OPENER = None                                    # tests replace this with a function(url) -> (status, headers, body_bytes)
LAST_HIT, BLOCKED = {}, {}
BOILER = re.compile(r"(skip to (main )?content|cookie|accept all|manage preferences|privacy policy|terms (and|&) conditions|sign in|log in|"
                    r"create an account|subscribe|follow us|back to (top|search|results)|share this (job|page)|©|all rights reserved|javascript (is|must)|"
                    r"enable javascript|menu\b|search jobs|my account|toggle navigation|apply now|save job|print this)", re.I)
CHALLENGE = re.compile(r"(captcha|verify you are (a )?human|just a moment|cf-chl|access denied|unusual traffic|are you a robot|enable cookies to continue|attention required)", re.I)


def advert_state(text):
    from .compose import advert_state as s
    return s(text)


# ------------------------------------------------------------------ is this address safe to fetch?
def check_url(url):
    """-> (ok, reason). Only http/https, no user:pass, no local or private addresses (checked after DNS too)."""
    try:
        u = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False, "That is not a web address."
    if u.scheme not in ("http", "https"):
        return False, "Only http and https addresses can be fetched."
    if u.username or u.password:
        return False, "Addresses with a user name or password are not fetched."
    host = (u.hostname or "").lower()
    if not host or host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
        return False, "Local addresses are not fetched."
    try:
        infos = socket.getaddrinfo(host, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return False, "That address could not be found."
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False, "Addresses on a local or private network are not fetched."
    return True, ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _get(url, headers=None):
    """One request, no automatic redirects. -> (status, headers, bytes)"""
    if OPENER:
        return OPENER(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.5", **(headers or {})})
    op = urllib.request.build_opener(_NoRedirect)
    try:
        with op.open(req, timeout=TIMEOUT) as r:
            return r.status, dict(r.headers), r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), (e.read(20000) if e.fp else b"")


def _polite(host):
    wait = float(settings.get()["fetch_delay_seconds"])
    last = LAST_HIT.get(host)
    if last is not None and time.monotonic() - last < wait:
        time.sleep(wait - (time.monotonic() - last))
    LAST_HIT[host] = time.monotonic()


def fetch_page(url, hops=3):
    """-> {'status': 'ok'|'blocked'|'error', 'body': str, 'note': str, 'final': url}. Stops at 429, 403 or a challenge page."""
    for _ in range(hops + 1):
        ok, why = check_url(url)
        if not ok:
            return {"status": "error", "body": "", "note": why, "final": url}
        host = urllib.parse.urlparse(url).hostname
        if BLOCKED.get(host, 0) > time.monotonic():
            return {"status": "blocked", "body": "", "note": f"{host} refused earlier; not asking again for now.", "final": url}
        _polite(host)
        try:
            code, hdr, body = _get(url)
        except (urllib.error.URLError, socket.timeout, OSError) as ex:
            return {"status": "error", "body": "", "note": f"Could not fetch it ({type(ex).__name__}).", "final": url}
        if code in (301, 302, 303, 307, 308):
            loc = {k.lower(): v for k, v in hdr.items()}.get("location", "")
            if not loc:
                return {"status": "error", "body": "", "note": "A redirect without a place to go.", "final": url}
            url = urllib.parse.urljoin(url, loc)
            continue
        text = body[:MAX_BYTES].decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
        if code in (429, 403, 401, 407) or (code in (503,) and CHALLENGE.search(text[:5000])) or (code == 200 and CHALLENGE.search(text[:3000]) and len(text) < 20000):
            BLOCKED[host] = time.monotonic() + 3600
            return {"status": "blocked", "body": "", "note": f"{host} answered {code} or showed a check page. Stopped, as it should. Paste the advert instead.", "final": url}
        if code != 200:
            return {"status": "error", "body": "", "note": f"The site answered {code}.", "final": url}
        return {"status": "ok", "body": text, "note": "", "final": url, "truncated": len(body) > MAX_BYTES}
    return {"status": "error", "body": "", "note": "Too many redirects.", "final": url}


# ------------------------------------------------------------------ reading what came back
def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def from_jsonld(page):
    for m in re.finditer(r"(?is)<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", page):
        raw = m.group(1).strip()
        try:
            data = json.loads(raw)
        except ValueError:
            try:
                data = json.loads(html.unescape(raw))
            except ValueError:
                continue
        for o in _walk(data):
            t = o.get("@type")
            if (t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t)) and o.get("description"):
                txt = textutil.to_text(str(o["description"]))
                if len(txt) >= 150:
                    return txt
    return ""


def api_url(url):
    """The public job-board API address for a Greenhouse or Lever advert address, if it is one."""
    u = urllib.parse.urlparse(url)
    host, parts = (u.hostname or "").lower(), [p for p in u.path.split("/") if p]
    if host.endswith("greenhouse.io"):
        qs = urllib.parse.parse_qs(u.query)
        if "jobs" in parts and parts.index("jobs") + 1 < len(parts) and parts[0] != "jobs":
            return f"https://boards-api.greenhouse.io/v1/boards/{parts[0]}/jobs/{parts[parts.index('jobs') + 1]}"
        if qs.get("for") and qs.get("token"):
            return f"https://boards-api.greenhouse.io/v1/boards/{qs['for'][0]}/jobs/{qs['token'][0]}"
    if host == "jobs.lever.co" and len(parts) >= 2:
        return f"https://api.lever.co/v0/postings/{parts[0]}/{parts[1]}"
    return ""


def from_api(body):
    try:
        d = json.loads(body)
    except ValueError:
        return ""
    if isinstance(d, dict):
        if d.get("content"):
            return textutil.to_text(html.unescape(d["content"]))
        if d.get("descriptionPlain") or d.get("description"):
            parts = [d.get("descriptionPlain") or textutil.to_text(d.get("description", ""))]
            for lst in d.get("lists") or []:
                parts.append((lst.get("text") or "") + "\n" + textutil.to_text(lst.get("content") or ""))
            parts.append(d.get("additionalPlain") or "")
            return "\n".join(x for x in parts if x).strip()
    return ""


def strip_boilerplate(text):
    keep = []
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s:
            keep.append("")
            continue
        if BOILER.search(s) and len(s) < 120:
            continue
        keep.append(s)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()


def from_visible(page):
    """Last resort: the main text of the page, without menus, banners or 'Skip to content'."""
    p = re.sub(r"(?is)<(script|style|noscript|nav|header|footer|aside|form|svg|iframe|button|select)\b.*?</\1>", " ", page)
    p = re.sub(r"(?is)<!--.*?-->", " ", p)
    m = re.search(r"(?is)<(main|article)\b[^>]*>(.*)</\1>", p) or re.search(r"(?is)<div[^>]+(?:id|class)=[\"'][^\"']*(job.?desc\w*|description|posting|vacancy)[^\"']*[\"'][^>]*>(.*)", p)
    region = m.group(m.lastindex) if m else p
    txt = strip_boilerplate(textutil.to_text(region))
    return txt if len(txt) >= 300 and len(txt.split()) >= 60 else ""


def extract(url, page_body):
    """-> (text, method)"""
    if url and api_url(url) and page_body.lstrip().startswith(("{", "[")):
        t = from_api(page_body)
        if t:
            return t, "api"
    t = from_jsonld(page_body)
    if t:
        return strip_boilerplate(t), "jsonld"
    t = from_visible(page_body)
    return (t, "page") if t else ("", "")


# ------------------------------------------------------------------ the store
def get(key):
    c = core.connect()
    try:
        r = c.execute("SELECT * FROM adverts WHERE key=?", (key,)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def put(key, text, source, method, status, note=""):
    c = core.connect()
    try:
        c.execute("INSERT OR REPLACE INTO adverts VALUES(?,?,?,?,?,?,?)", (key, text, source, method, core.now(), status, note))
        c.commit()
    finally:
        c.close()


def best_text(key, source_text=""):
    """The best advert text we have for this job: our stored text if it is longer than what the source holds. -> (text, where from)"""
    src = textutil.to_text(source_text or "")
    mine = get(key)
    if mine and mine["status"] in ("ok", "pasted") and len(mine["text"] or "") > len(src):
        return mine["text"], ("pasted by you" if mine["status"] == "pasted" else f"fetched {mine['fetched_at'][:10]} ({mine['method']}) from {mine['source']}")
    return src, "the job site's own record" if src else "none"


def save_pasted(key, text):
    t = strip_boilerplate(textutil.to_text(text or ""))
    if len(t) < 40:
        raise ValueError("That is too short to be an advert.")
    put(key, t, "pasted", "pasted", "pasted")
    return t


def fetch_for(key, urls):
    """Try each address in turn. Saves the outcome either way, so a block is remembered. -> row dict"""
    last = {"status": "error", "note": "This job has no public address to fetch.", "text": ""}
    for url in [u for u in urls if u and u != core.UNK]:
        direct = api_url(url)
        r = fetch_page(direct or url)
        if r["status"] == "blocked":
            put(key, "", url, "", "blocked", r["note"])
            return get(key)
        if r["status"] == "ok":
            text, method = extract(direct or url, r["body"])
            if not text and direct:
                r2 = fetch_page(url)
                text, method = extract(url, r2["body"]) if r2["status"] == "ok" else ("", "")
            if text:
                put(key, text, r["final"], method, "ok")
                return get(key)
            last = {"status": "empty", "note": "The page had no advert text I could trust (only menus or nothing).", "text": ""}
        else:
            last = {"status": "error", "note": r["note"], "text": ""}
        last["source"] = url
    put(key, "", last.get("source", ""), "", last["status"], last["note"])
    return get(key)


def background_pass(items, limit=50, stop=None, per_site=3):
    """items: [(key, [urls])] for queued jobs only. Resumable (a job already tried today is skipped). Never more than per_site per host per pass."""
    done = {"ok": 0, "blocked": 0, "error": 0, "empty": 0, "skipped": 0}
    hosts = {}
    for key, urls in items:
        if stop and stop.is_set() or sum(v for k, v in done.items() if k != "skipped") >= limit:
            break
        have = get(key)
        if have and (have["status"] in ("ok", "pasted") or (have["fetched_at"] or "")[:10] == core.today()):
            done["skipped"] += 1
            continue
        host = urllib.parse.urlparse(next((u for u in urls if u and u != core.UNK), "")).hostname or ""
        if hosts.get(host, 0) >= per_site or BLOCKED.get(host, 0) > time.monotonic():
            done["skipped"] += 1
            continue
        hosts[host] = hosts.get(host, 0) + 1
        r = fetch_for(key, urls)
        done[r["status"] if r["status"] in done else "error"] += 1
    return done
