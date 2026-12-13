"""Find the real application page (and its platform) behind each Strong job that only has a job-board link.

  resolve_portals.py                      offline step, then plain requests, then browser (if Chrome is running)
  resolve_portals.py --site adzuna        only one site (repeatable: --site adzuna --site reed)
  resolve_portals.py --limit 5            at most 5 network look-ups per site (offline step is always complete)
  resolve_portals.py --delay 2            seconds between requests (minimum 1)
  resolve_portals.py --offline-only       no network at all
  resolve_portals.py --no-employer        skip fetching employer career pages (only boards + ad links)
  resolve_portals.py --redo               look again at jobs already checked
  resolve_portals.py report               rewrite PORTALS_REPORT.md from portals.sqlite

Order:
 1. offline, no requests: the job's own links, the source's raw_record and the description
    (eFinancialCareers isExternalApplication, Reed detail.externalUrl, Milkround directApply/externalApply,
    UniHub applicationUrl, links in the advert text).
 2. plain requests (UA PersonalJobFinder/1.0, delay >= 1 s, redirects followed, final URL recorded):
    Adzuna job page -> its "apply" link; Reed job page (externalUrl); TARGETjobs ad.doubleclick links;
    employer career pages whose link shows no platform (platform read from the page's own links).
 3. real browser, only if already running: Bright Network on 127.0.0.1:9222, Milkround on 127.0.0.1:9223.
    Opens its own tab, closes only that tab, never closes the browser. Not running -> skipped and reported.

Read-only on every source DB and on scores.sqlite / lifecycle.sqlite. Writes only portals.sqlite and PORTALS_REPORT.md.
Resumable: a job with a finished answer is not looked at again (use --redo). Descriptions are never stored.
"""
import argparse
import collections
import json
import re
import sqlite3
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import apply as A  # noqa: E402  (PLATFORMS, platform_of, candidate_jobs)
import sources  # noqa: E402

DB = HERE / "portals.sqlite"
REPORT = HERE / "PORTALS_REPORT.md"
UA = "PersonalJobFinder/1.0"
CDP = {"brightnetwork": "http://127.0.0.1:9222", "milkround": "http://127.0.0.1:9223"}

# Boards: a link to one of these is not the employer's application page.
BOARDS = [("brightnetwork.co.uk", "Bright Network"), ("efinancialcareers", "eFinancialCareers"), ("milkround.com", "Milkround"),
          ("totaljobs.com", "Totaljobs"), ("adzuna.", "Adzuna"), ("reed.co.uk", "Reed"), ("targetjobs.co.uk", "TARGETjobs"),
          ("prospects.ac.uk", "Prospects"), ("gradcracker.com", "Gradcracker"), ("indeed.", "Indeed"), ("linkedin.com", "LinkedIn"),
          ("studentjob.co.uk", "StudentJob"), ("cv-library.co.uk", "CV-Library"), ("jobs.ac.uk", "Jobs.ac.uk"),
          ("unihub", "UniHub"), ("jooble", "Jooble"), ("doubleclick.net", "ad link"),
          ("charityjob.co.uk", "CharityJob"), ("jobsgopublic.com", "Jobsgopublic"), ("gradfind.co.uk", "Gradfind"),
          ("jobs.workable.com", "Workable")]
# Platforms apply.py does not know yet. Checked after apply.py's list. Taleo is split from Oracle on purpose.
EXTRA = [("jobvite", "Jobvite"), ("teamtailor", "Teamtailor"), ("recruitee", "Recruitee"), ("bamboohr", "BambooHR"),
         ("tribepad", "Tribepad"), ("jobtrain", "Jobtrain"), ("applytojob", "JazzHR"), ("breezy.hr", "Breezy"),
         ("personio", "Personio"), ("dayforcehcm", "Dayforce"), ("ultipro", "UKG"), ("brassring", "BrassRing"),
         ("kenexa", "BrassRing"), ("csod.com", "Cornerstone"), ("cornerstoneondemand", "Cornerstone"), ("hibob", "HiBob"),
         ("eploy.co", "Eploy"), ("eploy.net", "Eploy"), ("talentlink", "TalentLink"), ("pageuppeople", "PageUp"), ("zohorecruit", "Zoho Recruit"),
         ("phenompeople", "Phenom"), ("eightfold.ai", "Eightfold"), ("hirehive", "HireHive"), ("rippling", "Rippling"),
         ("jobs.gartner", "Gartner"), ("webitrent", "iTrent"), ("itrent", "iTrent"),
         ("cezanneondemand", "Cezanne"), ("hireroad", "HireRoad"), ("webrecruit", "Webrecruit"), ("hirehive", "HireHive")]
GONE = "Gone (page removed)"
NEEDS_BROWSER = "Unknown (needs browser)"
EMPLOYER = "Employer site (platform not seen)"


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def platform(*urls):
    """Platform name from any of the URLs, '' if none. Taleo before apply.py's list (which calls it Oracle)."""
    for u in urls:
        low = (u or "").lower()
        if "taleo" in low:
            return "Taleo"
    p = A.platform_of(*urls)
    if p:
        return p
    for u in urls:
        if re.search(r"[?&]gh_jid=", u or ""):   # Greenhouse embed on an employer page
            return "Greenhouse"
    for u in urls:
        low = (u or "").lower()
        for key, name in EXTRA:
            if key in low:
                return name
    return ""


def board_of(url):
    host = urllib.parse.urlparse(url or "").netloc.lower()
    for key, name in BOARDS:
        if key in host:
            return name
    return ""


def host(url):
    return urllib.parse.urlparse(url or "").netloc.lower().removeprefix("www.")


def jid_prefix(j):
    return (j.get("job_id") or "").split(":", 1)[0]


def links_in(text):
    return [u.rstrip(".,;") for u in re.findall(r"https?://[^\s\"'<>()\[\]\\]+", text or "")]


def is_guide_or_nav(href, text=""):
    low_h = (href or "").lower().strip()
    low_t = (text or "").lower().strip()
    if not low_h or low_h.startswith("#") or low_h.startswith("javascript:"):
        return True
    if re.search(r"\.(pdf|docx?|zip|xlsx?)(\?|$)", low_h):
        return True
    if re.search(r"/(?:guides?|advice|career-advice|tips|how-to|articles?|news|blog|about|contact|login|signin|register|privacy|terms|cookie|guidance|faq)/", low_h):
        return True
    if re.search(r"how\s+to\s+(?:avoid|write|prepare|apply\s+early)|career\s+advice|browse\s+jobs|all\s+jobs|view\s+similar|vetting\s+charter|cookie|privacy|terms|about\s+us|contact\s+us|share", low_t):
        return True
    return False


# ---------------------------------------------------------------- database
def db():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS portals(site TEXT, job_id TEXT, board_url TEXT, final_url TEXT, platform TEXT,
                 how TEXT, checked_at TEXT, error TEXT, PRIMARY KEY(site, job_id))""")
    return c


def save(c, site, jid, board_url, final_url, plat, how, error=""):
    c.execute("INSERT OR REPLACE INTO portals VALUES (?,?,?,?,?,?,?,?)",
              (site, jid, board_url, final_url or "", plat, how, now(), error or ""))


# ---------------------------------------------------------------- step 1: offline
def load_jobs(bands=None):
    """Strong (or requested bands), non-duplicate, not-closed jobs (apply.candidate_jobs) plus raw_record and description, read-only."""
    bands = bands or ["Strong"]
    jobs = list(A.candidate_jobs(bands))
    by_site = collections.defaultdict(dict)
    for site, jid, ju, au, *_ in jobs:
        by_site[site][jid] = {"site": site, "job_id": jid, "job_url": ju, "apply_url": au, "raw": None, "desc": ""}
    for site, d in by_site.items():
        try:
            path = sources.db_path(site)
        except Exception:
            path = None
        if not path or not Path(path).exists():
            cands = [p for p in (ROOT / site).glob("*.sqlite") if p.stat().st_size > 0]
            path = str(max(cands, key=lambda p: p.stat().st_size)) if cands else None
        if not path:
            continue
        s = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        for jid, raw, desc in s.execute("select job_id, raw_record, description from jobs"):
            if jid in d:
                try:
                    d[jid]["raw"] = json.loads(raw) if raw else {}
                except Exception:
                    d[jid]["raw"] = {}
                d[jid]["desc"] = desc or ""
        s.close()
    return by_site


def is_file_link(u):
    """True for an image or other file (e.g. a company logo), which is never an application page."""
    path = urllib.parse.urlparse(u or "").path.lower()
    if re.search(r"\.(?:png|jpe?g|gif|webp|svg|ico|bmp|pdf|docx?|zip)$", path):
        return True
    if "workablehr.s3.amazonaws.com" in (u or "").lower() and "/logo" in path:
        return True
    return bool(re.search(r"/uploads/account/logo/", path))


def offline(site, j):
    """(final_url, platform, how) from what is already stored. how starts with 'todo:' when a look-up is still needed."""
    ju, au, raw, desc = j.get("job_url") or "", j.get("apply_url") or "", j.get("raw") or {}, j.get("desc") or ""
    if is_file_link(au):
        au = ""
    if is_file_link(ju):
        ju = ""
    own = au if au and au != "_unknown_" else (ju if ju != "_unknown_" else "")
    if not own:
        return "", "No link stored", "offline: no job link in the source data"
    if site == "workable":
        raw_dict = raw if isinstance(raw, dict) else {}
        u = raw_dict.get("linkoutUrl") or (raw_dict.get("raw_links") or {}).get("linkoutUrl") or ""
        if u and not is_file_link(u):
            p = platform(u)
            return u, p or EMPLOYER, "offline: Workable linkoutUrl"
    p = platform(au, ju)
    if p and not board_of(own):
        return own, p, "own link"
    if site == "ats":
        name = {"greenhouse": "Greenhouse", "workday": "Workday", "lever": "Lever", "ashby": "Ashby"}.get(jid_prefix(j), "")
        if name:
            return own, name, "own link"
    if "ad.doubleclick.net" in own and "?" in own:
        m = re.search(r"\?(https?://.+)$", own)
        if m:
            dest = urllib.parse.unquote(m.group(1))
            p = platform(dest)
            return dest, p or EMPLOYER, "offline: TARGETjobs ad link destination"
    if own.startswith("mailto:"):
        return own, "Email application", "offline: mailto link"
    m_email = re.search(r"\b(?:apply\s+by\s+email|send\s+(?:your\s+)?[^\.\n]{0,40}?(?:cv|resume|application)[^\.\n]{0,30}?\bto|email\s+(?:your\s+)?[^\.\n]{0,40}?(?:cv|resume|application)[^\.\n]{0,30}?\bto|applications?\s+to)\s*[:\-]?\s*([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)\b", desc, re.I)
    if m_email:
        email = m_email.group(1)
        return f"mailto:{email}", "Email application", "offline: email application in description"
    if site == "unihub":
        u = ((raw.get("detail") or {}).get("job") or {}).get("applicationUrl") or ""
        if u:
            p = platform(u)
            if p:
                return u, p, "offline: UniHub applicationUrl"
            if not board_of(u):
                return u, "", "todo:request employer page"
    if site == "efinancialcareers":
        ext = raw.get("isExternalApplication")
        if ext is False:
            return own, "On the board: eFinancialCareers", "offline: isExternalApplication=false"
    if site == "reed":
        det = raw.get("detail")
        if det:
            ext = det.get("externalUrl") or ""
            if ext and "reed.co.uk" not in ext:
                return ext, platform(ext) or "", "offline: Reed externalUrl" if platform(ext) else "todo:request employer page"
            return own, "On the board: Reed", "offline: Reed externalUrl is the Reed page"
    if site == "milkround":
        det = raw.get("detail") or {}
        if det.get("externalApply"):
            u = det["externalApply"]
            return u, platform(u), "offline: Milkround externalApply" if platform(u) else "todo:request employer page"
        if det.get("directApply") is True:
            return own, "On the board: Milkround (easy apply)", "offline: Milkround directApply=true"
    # a link in the advert text that shows a platform
    for u in links_in(desc) + links_in(json.dumps(raw) if raw else ""):
        p = platform(u)
        if p and not board_of(u) and not is_file_link(u):
            if "ai_opt_out" in u:   # Greenhouse's AI opt-out link: the form is behind the job's own link
                return own, p, "offline: Greenhouse opt-out link in description"
            return u, p, "offline: link in description/raw"
    b = board_of(own)
    if b == "ad link":
        return own, "", "todo:request ad link"
    if not b:
        return own, "", "todo:request employer page"
    if site in ("adzuna", "prospects", "gradcracker", "gradfind", "charityjob", "jobsgopublic"):
        return own, "", "todo:request board page"
    if site == "reed":
        return own, "", "todo:request board page"
    if site in CDP:
        return own, NEEDS_BROWSER, "todo:browser"
    if site == "efinancialcareers":
        return own, NEEDS_BROWSER, "skipped: eFinancialCareers external apply, job page behind AWS WAF check (needs browser)"
    if site == "indeed":
        return own, "On the board: Indeed (no direct link stored)", "offline: only an Indeed link stored"
    return own, "Board link, not looked up: " + b, "skipped: board not in scope"


# ---------------------------------------------------------------- step 2: plain requests
def page_platform(html, base):
    """Most common platform among the page's own links (href/src/action), with the link."""
    found = collections.Counter()
    first = {}
    for v in re.findall(r'(?:href|src|action)\s*=\s*["\']([^"\']+)["\']', html or "", re.I):
        u = urllib.parse.urljoin(base, v.replace("&amp;", "&"))
        if is_guide_or_nav(u):
            continue
        p = platform(u)
        if p:
            found[p] += 1
            first.setdefault(p, u)
    if not found:
        return "", ""
    p = found.most_common(1)[0][0]
    link = first[p]
    if (re.search(r"\.(js|css|png|jpe?g|svg|gif|ico|woff2?)(\?|$)|cdn|cookie|/image/upload/", link, re.I)
            or urllib.parse.urlparse(link).path in ("", "/")):
        link = base   # only a script/image/style from the platform: the page itself is the platform's careers site
    return p, link


def fetch(sess, url, timeout=25):
    r = sess.get(url, timeout=timeout, allow_redirects=True)
    chain = [h.url for h in getattr(r, "history", [])] + [r.url]
    return r, chain


def look_up_request(sess, site, jid, url, how):
    """(final_url, platform, how, error)."""
    if "ad.doubleclick.net" in url and "?" in url:
        m = re.search(r"\?(https?://.+)$", url)
        if m:
            dest = urllib.parse.unquote(m.group(1))
            p = platform(dest)
            return dest, p or EMPLOYER, "offline: TARGETjobs ad link destination", ""

    if site == "prospects":
        r, chain = fetch(sess, url)
        if r.status_code in (404, 410):
            return r.url, GONE, "request: Prospects page", f"HTTP {r.status_code}"
        if r.status_code != 200:
            return r.url, "", "request: Prospects page", f"HTTP {r.status_code}"
        m = (re.search(r'class="[^"]*redirect-block[^"]*"[^>]*data-url="([^"]+)"', r.text) or
             re.search(r'data-url="([^"]+)"[^>]*class="[^"]*redirect-block', r.text) or
             re.search(r'<div[^>]+data-url="([^"]+)"[^>]*class="[^"]*redirect-block', r.text) or
             re.search(r'<a\s+[^>]*href="([^"]+)"[^>]*class="[^"]*btn\s+btn-block[^"]*"[^>]*>\s*Go immediately', r.text))
        if m:
            dest = urllib.parse.urljoin(r.url, m.group(1).replace("&amp;", "&"))
            p = platform(dest)
            return dest, p or EMPLOYER, "request: Prospects redirect-block data-url", ""
        p, link = page_platform(r.text, r.url)
        if p:
            return link, p, "request: Prospects page link", ""
        return r.url, "On the board: Prospects", "request: Prospects page", ""

    if site == "gradcracker":
        r, chain = fetch(sess, url)
        if r.status_code in (404, 410):
            return r.url, GONE, "request: Gradcracker page", f"HTTP {r.status_code}"
        if r.status_code != 200:
            return r.url, "", "request: Gradcracker page", f"HTTP {r.status_code}"
        m = re.search(r'href="([^"]*/out/[^"]+)"', r.text)
        if not m:
            return r.url, "On the board: Gradcracker", "request: Gradcracker page", "no out link"
        time.sleep(DELAY)
        out_url = urllib.parse.urljoin(r.url, m.group(1).replace("&amp;", "&"))
        r2, chain2 = fetch(sess, out_url)
        if r2.status_code in (404, 410):
            return r2.url, GONE, "request: Gradcracker out link", f"HTTP {r2.status_code}"
        m2 = re.search(r'<meta\s+http-equiv=["\']refresh["\']\s+content=["\'][^"\']*url=[\'"]?([^\'"]+)', r2.text, re.I)
        if m2:
            dest = urllib.parse.urljoin(r2.url, m2.group(1).rstrip("'\"").replace("&amp;", "&"))
            p = platform(dest)
            return dest, p or EMPLOYER, "request: Gradcracker meta refresh", ""
        p = platform(*chain2)
        if p:
            return r2.url, p, "request: Gradcracker out redirect", ""
        if r2.status_code == 200 and not board_of(r2.url):
            return r2.url, EMPLOYER, "request: Gradcracker out redirect", ""
        return r2.url, "On the board: Gradcracker", "request: Gradcracker out link", ""

    if site == "gradfind":
        r, chain = fetch(sess, url)
        if r.status_code in (404, 410):
            return r.url, GONE, "request: Gradfind page", f"HTTP {r.status_code}"
        if r.status_code != 200:
            return r.url, "", "request: Gradfind page", f"HTTP {r.status_code}"
        m = (re.search(r'<a\s+[^>]*href="([^"]+)"[^>]*data-anon-apply="[^"]*"', r.text) or
             re.search(r'<a\s+[^>]*data-anon-apply="[^"]*"[^>]*href="([^"]+)"', r.text))
        dest = None
        if m:
            dest = urllib.parse.urljoin(r.url, m.group(1).replace("&amp;", "&"))
        if not dest:
            return r.url, "On the board: Gradfind", "request: Gradfind page", "no data-anon-apply link"
        if is_guide_or_nav(dest):
            return r.url, "On the board: Gradfind", "request: Gradfind page", "guide link ignored"
        if "adzuna.co.uk" in dest:
            time.sleep(DELAY)
            return look_up_request(sess, "adzuna", jid, dest, "request: Adzuna page")
        p = platform(dest)
        return dest, p or EMPLOYER, "request: Gradfind data-anon-apply", ""

    if site in ("charityjob", "jobsgopublic"):
        r, chain = fetch(sess, url)
        if r.status_code in (404, 410):
            return r.url, GONE, f"request: {site} page", f"HTTP {r.status_code}"
        if r.status_code != 200:
            return r.url, "", f"request: {site} page", f"HTTP {r.status_code}"
        m_email = (re.search(r'href=["\']mailto:([^"?\'\s]+)["\']', r.text, re.I) or
                  re.search(r'\b(?:apply|applications?|send\s+(?:your\s+)?cv)\s*[:\-]?\s*(?:to\s+)?([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)\b', r.text, re.I))
        if m_email:
            email = m_email.group(1)
            return f"mailto:{email}", "Email application", f"request: {site} email application", ""
        anchors = re.findall(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r.text, re.I | re.DOTALL)
        for h, t in anchors:
            h_clean = urllib.parse.urljoin(r.url, h.replace("&amp;", "&"))
            t_clean = re.sub(r"<[^>]+>", " ", t).strip()
            if is_guide_or_nav(h_clean, t_clean):
                continue
            p = platform(h_clean)
            if p:
                return h_clean, p, f"request: {site} page link", ""
            if re.search(r"\bapply\b", t_clean, re.I) and h_clean.startswith("http") and not board_of(h_clean):
                return h_clean, EMPLOYER, f"request: {site} page apply link", ""
        return r.url, NEEDS_BROWSER, f"request: {site} apply control has no direct link (needs browser)", ""

    if site == "adzuna" and "/jobs/details/" in url:
        if "utm_medium" not in url:
            url += ("&" if "?" in url else "?") + "utm_medium=api"
        r, chain = fetch(sess, url)
        if r.status_code in (404, 410):
            return r.url, GONE, "request: Adzuna page", f"HTTP {r.status_code}"
        if r.status_code != 200:
            return r.url, "", "request: Adzuna page", f"HTTP {r.status_code}"
        m = re.search(r'href="([^"]*/jobs/land/ad/[^"]+)"', r.text)
        if not m:
            return r.url, "On the board: Adzuna (no apply link found)", "request: Adzuna page", ""
        time.sleep(DELAY)
        land = urllib.parse.urljoin(r.url, m.group(1).replace("&amp;", "&"))
        r2, chain2 = fetch(sess, land)
        if r2.status_code in (404, 410):
            return land, GONE, "request: Adzuna apply link", f"HTTP {r2.status_code}"
        if r2.status_code >= 400 and board_of(r2.url) == "Adzuna":
            return land, "Unknown (Adzuna apply link refused)", "request: Adzuna apply link", f"HTTP {r2.status_code}"
        p = platform(*chain2)
        if not p and r2.status_code == 200 and board_of(r2.url) not in ("Adzuna",):
            p, link = page_platform(r2.text, r2.url)
            if p:
                return link, p, "request: Adzuna apply link -> link on page " + host(r2.url), ""
        if not p:
            b = board_of(r2.url)
            p = ("Via another board: " + b) if b and b != "Adzuna" else (EMPLOYER if not b else "On the board: Adzuna")
        return r2.url, p, "request: Adzuna apply link", "" if r2.status_code < 400 else f"HTTP {r2.status_code}"

    if site == "reed" and "reed.co.uk" in url:
        r, chain = fetch(sess, url)
        if r.status_code in (404, 410):
            return r.url, GONE, "request: Reed page", f"HTTP {r.status_code}"
        if r.status_code != 200:
            return r.url, "", "request: Reed page", f"HTTP {r.status_code}"
        m = re.search(r'"externalUrl"\s*:\s*"(https?:[^"]+)"', r.text)
        if m and "reed.co.uk" not in m.group(1):
            u = m.group(1).encode().decode("unicode_escape")
            return u, platform(u) or EMPLOYER, "request: Reed page externalUrl", ""
        if re.search(r'"externalUrl"\s*:\s*null', r.text):
            return r.url, "On the board: Reed", "request: Reed page externalUrl null", ""
        return r.url, "Unknown (Reed page has no externalUrl)", "request: Reed page", "externalUrl not found"

    # ad link or employer page: follow redirects, then read the page's links
    r, chain = fetch(sess, url)
    p = platform(*chain)
    good = [u for u, code in zip(chain, [h.status_code for h in r.history] + [r.status_code]) if code < 400]
    final = r.url
    if p:
        return final, p, "request: redirect to platform", "" if r.status_code < 400 else f"HTTP {r.status_code} at end"
    if r.status_code in (404, 410):
        return final, GONE, "request: followed link", f"HTTP {r.status_code}"
    if r.status_code == 200:
        b = board_of(final)
        if b and b != "ad link":
            return final, "Via another board: " + b, "request: followed link", ""
        p2, link = page_platform(r.text, final)
        if p2:
            return link, p2, "request: link on page " + host(final), ""
        return final, EMPLOYER, "request: followed link, no platform link on page", ""
    err = f"HTTP {r.status_code}"
    if good and good[-1] != final:
        err += " (last good URL kept in final_url)"
        final = good[-1]
    if board_of(final) == "ad link":
        return final, "", "request: followed link", err
    if board_of(final):
        return final, f"Unknown ({board_of(final)} apply link refused)", "request: followed link", err
    return final, EMPLOYER, "request: followed link", err


def resolve(job, session=None):
    """(final_url, platform, how, error).
    job is a dict with site, job_id, job_url, apply_url, raw, desc.
    session is an optional requests.Session (or test dummy).
    """
    site = job.get("site") or ""
    jid = job.get("job_id") or ""
    fin, plat, how = offline(site, job)
    if not how.startswith("todo:"):
        return fin, plat, how, ""
    if how == "todo:browser" or plat == NEEDS_BROWSER:
        return fin, plat, how, ""
    if session is None:
        try:
            import requests
            session = requests.Session()
            session.headers.update({"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
        except ImportError:
            return fin, "", "request: failed", "requests module not installed"
    try:
        final_url, platform_name, how_res, err = look_up_request(session, site, jid, fin, how)
        return final_url, platform_name or "", how_res, err or ""
    except Exception as e:
        return fin, "", "request: failed", f"{type(e).__name__}: {str(e)[:150]}"


# ---------------------------------------------------------------- step 3: browser
def cdp_running(url):
    import requests
    try:
        return requests.get(url + "/json/version", timeout=3).ok
    except Exception:
        return False


def look_up_browser(ctx, page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)
    title = (page.title() or "").lower()
    for _ in range(60):   # a check page: wait up to ~2 minutes for the auto-clicker / Alex
        if not re.search(r"just a moment|access denied|attention required|verify|captcha", title):
            break
        page.wait_for_timeout(2000)
        title = (page.title() or "").lower()
    if page.url != url and re.search(r"404|not found|no longer", title):
        return page.url, GONE, "browser: job page", "page says not found"
    anchors = page.eval_on_selector_all(
        "a[href], button[data-href], a[data-href]",
        "els => els.map(e => [e.href || e.getAttribute('data-href') || '', (e.innerText || e.getAttribute('aria-label') || '').trim()])")
    cands = [h for h, t in anchors if h and re.search(r"\bapply\b", t, re.I)]
    for h in cands:
        p = platform(h)
        if p:
            return h, p, "browser: apply button link", ""
    for h in cands:
        if h.startswith("http") and h.rstrip("/") != url.rstrip("/"):
            try:
                resp = ctx.request.get(h, max_redirects=15, timeout=30000)
                fu = resp.url
            except Exception as e:
                return h, "", "browser: apply button link", f"follow failed: {type(e).__name__}"
            p = platform(fu, h)
            b = board_of(fu)
            if p:
                return fu, p, "browser: apply button -> redirect", ""
            if b and b not in ("ad link",):
                return fu, "On the board: " + b, "browser: apply button stays on board", ""
            return fu, EMPLOYER, "browser: apply button -> employer page", ""
    if cands:
        return url, "On the board: " + (board_of(url) or "?"), "browser: apply button has no outside link", ""
    return url, "", "browser: no apply button found", "no apply button"


# ---------------------------------------------------------------- main
DELAY = 1.5


def run(a):
    global DELAY
    DELAY = max(1.0, a.delay)
    c = db()
    by_site = load_jobs(a.band)
    done = {(s, j): (how, plat) for s, j, how, plat in c.execute("select site, job_id, how, platform from portals")}
    sites = set(a.site) if a.site else None

    # 1. offline (complete every time; never overwrites a network answer unless --redo)
    todo_req, todo_br = [], []
    n_off = 0
    for site, jobs in sorted(by_site.items()):
        for jid, j in jobs.items():
            prev = done.get((site, jid))
            fin, plat, how = offline(site, j)
            board_url = j["job_url"] or j["apply_url"]
            if prev and not prev[0].startswith(("offline", "own link", "todo", "skipped")) and prev[1] and not a.redo:
                continue   # already answered over the network (a failed look-up, platform '', is tried again)
            if not (prev and prev[0].startswith(("request", "browser")) and how.startswith("todo")):
                save(c, site, jid, board_url, fin, plat, how)
                n_off += 1
            if how.startswith("todo"):
                if sites and site not in sites and not ("employer" in sites and "employer" in how):
                    continue
                if "employer page" in how and a.no_employer:
                    continue
                (todo_br if how == "todo:browser" else todo_req).append((site, jid, board_url, fin, how))
    c.commit()
    print(f"Offline step: {n_off} rows written. Look-ups still needed: {len(todo_req)} by request, {len(todo_br)} by browser.")
    if a.offline_only:
        write_report(c)
        return

    # --limit applies per site
    def limit(rows):
        if not a.limit:
            return rows
        cnt, out = collections.Counter(), []
        for r in rows:
            key = "employer" if "employer" in r[4] else r[0]
            if cnt[key] < a.limit:
                cnt[key] += 1
                out.append(r)
        return out

    # 2. requests (board pages and ad links first, employer pages last)
    import requests
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
    rows = limit(sorted(todo_req, key=lambda r: ("employer" in r[4], r[0])))
    N = len(rows)
    if N:
        print(f"Requests: {N} jobs, delay {DELAY:.1f} s (Adzuna live jobs take 2 requests).")
    for i, (site, jid, board_url, url, how) in enumerate(rows, 1):
        job = by_site[site][jid]
        fin, plat, how2, err = resolve(job, sess)
        save(c, site, jid, board_url, fin, plat or "", how2, err)
        c.commit()
        print(f"[{i}/{N}] {site} {jid} -> {plat or '?'} {fin[:140]}{('  (' + err + ')') if err else ''}", flush=True)
        time.sleep(DELAY)

    # 3. browser
    if todo_br:
        from playwright.sync_api import sync_playwright
        for site in sorted({r[0] for r in todo_br}):
            rows = limit([r for r in todo_br if r[0] == site])
            if not cdp_running(CDP[site]):
                print(f"Browser: {site} skipped, no Chrome on {CDP[site]} ({len(rows)} jobs left). "
                      f"Open it with the site's open_chrome.command, then run: resolve_portals.py --site {site}")
                continue
            N = len(rows)
            print(f"Browser: {site} {N} jobs in a new tab of the Chrome on {CDP[site]}")
            with sync_playwright() as p:
                conn = p.chromium.connect_over_cdp(CDP[site])
                ctx = conn.contexts[0] if conn.contexts else conn.new_context()
                page = ctx.new_page()   # our own tab
                try:
                    for i, (s, jid, board_url, url, how) in enumerate(rows, 1):
                        try:
                            fin, plat, how2, err = look_up_browser(ctx, page, url)
                        except Exception as e:
                            fin, plat, how2, err = url, "", "browser: failed", f"{type(e).__name__}: {str(e)[:150]}"
                        save(c, s, jid, board_url, fin, plat or "", how2, err)
                        c.commit()
                        print(f"[{i}/{N}] {s} {jid} -> {plat or '?'} {fin[:140]}{('  (' + err + ')') if err else ''}", flush=True)
                        time.sleep(DELAY)
                finally:
                    try:
                        page.close()   # close only our tab; the browser stays open
                    except Exception:
                        pass
    write_report(c)


# ---------------------------------------------------------------- report
def write_report(c):
    rows = c.execute("select site, job_id, board_url, final_url, platform, how, error from portals").fetchall()
    # only report jobs still in the current Strong list
    current = {(s, j) for s, j, *_ in A.candidate_jobs(["Strong"])}
    rows = [r for r in rows if (r[0], r[1]) in current]
    total = len(rows)
    label = {"brightnetwork": "Bright Network", "efinancialcareers": "eFinancialCareers", "milkround": "Milkround",
             "adzuna": "Adzuna", "reed": "Reed", "targetjobs": "TARGETjobs", "indeed": "Indeed", "ats": "Employer ATS",
             "unihub": "UniHub", "prospects": "Prospects", "gradcracker": "Gradcracker", "smartrecruiters": "SmartRecruiters",
             "civilservice": "Civil Service Jobs", "workable": "Workable"}

    def group(plat, how=""):
        if how.startswith("todo:request employer"):
            return "Not looked up yet: employer page (run --site employer)"
        if how == "todo:browser":
            return "Not looked up yet: needs real Chrome (was not running)"
        if how.startswith("todo"):
            return "Not looked up yet"
        if not plat:
            return "Unknown (look-up failed)"
        return plat

    def src(how):
        if how == "own link":
            return "own link"
        if how.startswith("offline"):
            return "stored data"
        if how.startswith("request"):
            return "request"
        if how.startswith("browser"):
            return "browser"
        return "not measured"

    by = collections.defaultdict(collections.Counter)
    for site, jid, bu, fu, plat, how, err in rows:
        by[group(plat, how)][src(how)] += 1
    real = {k: v for k, v in by.items() if not k.startswith(("On the board", "Gone", "Unknown", "Board link", "Via another", "Employer site", "Not looked", "No link"))}
    other = {k: v for k, v in by.items() if k not in real}
    cols = ["own link", "stored data", "request", "browser", "not measured"]

    L = [f"# Where the Strong jobs are applied for (portal resolver)", "",
         f"Written {now()} by `apply/resolve_portals.py` from `apply/portals.sqlite`. "
         f"Jobs: {total} open, non-duplicate Strong jobs (relevance/scores.sqlite band Strong, dup 0, not closed in lifecycle.sqlite).", "",
         "How each answer was found: **own link** = the job's stored link already shows the platform; **stored data** = read from the "
         "source's raw record / description, no request; **request** = a plain web request (redirects followed); **browser** = "
         "real Chrome; **not measured** = not looked up yet.", "",
         "## Real application platforms (which filler to build next)", "",
         "| Platform | Jobs | " + " | ".join(cols) + " |", "|---|---:|" + "---:|" * len(cols)]
    for k, v in sorted(real.items(), key=lambda kv: -sum(kv[1].values())):
        L.append(f"| {k} | {sum(v.values())} | " + " | ".join(str(v.get(x, 0) or "") for x in cols) + " |")
    L.append(f"| **Total with a known platform** | **{sum(sum(v.values()) for v in real.values())}** | | | | | |")
    L += ["", "Notes: a platform found by **request** is either a redirect to the platform or the employer page's own links "
          "(an apply link, or the platform's script/stylesheet when the careers site itself runs on it, e.g. SuccessFactors "
          "career sites, Teamtailor, Eploy). Oleeo from rsmuk.com = RSM's page links to rsm-careers.tal.net. "
          "Taleo is counted on its own (apply.py counts it as Oracle). Civil Service Jobs is its own system.",
          "", "## Not on a known platform yet", "",
          "| Result | Jobs | " + " | ".join(cols) + " |", "|---|---:|" + "---:|" * len(cols)]
    for k, v in sorted(other.items(), key=lambda kv: -sum(kv[1].values())):
        L.append(f"| {k} | {sum(v.values())} | " + " | ".join(str(v.get(x, 0) or "") for x in cols) + " |")

    # per board site
    L += ["", "## Per source site", "", "| Site | Jobs | Known platform | On the board itself | Employer site, platform not seen | Gone | Not measured / unknown |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    ps = collections.defaultdict(collections.Counter)
    for site, jid, bu, fu, plat, how, err in rows:
        g = group(plat, how)
        k = ("known" if g in real else "board" if g.startswith(("On the board", "Via another")) else "employer" if g.startswith("Employer site")
             else "gone" if g.startswith("Gone") else "unknown")
        ps[site][k] += 1
    for site, v in sorted(ps.items(), key=lambda kv: -sum(kv[1].values())):
        L.append(f"| {label.get(site, site)} | {sum(v.values())} | {v['known']} | {v['board']} | {v['employer']} | {v['gone']} | {v['unknown']} |")

    # employer-site hosts (where a platform was not visible)
    hosts = collections.Counter(host(fu) for site, jid, bu, fu, plat, how, err in rows if (plat or "").startswith("Employer site"))
    if hosts:
        L += ["", "## Employer sites with no platform seen (top 25 hosts)", "",
              "These pages did not link to a known platform. Some are their own system (e.g. a careers site that hosts the form).", "",
              "| Host | Jobs |", "|---|---:|"]
        L += [f"| {h} | {n} |" for h, n in hosts.most_common(25)]
    errs = collections.Counter((site, (err or "").split(" (")[0]) for site, jid, bu, fu, plat, how, err in rows if err)
    if errs:
        L += ["", "## Errors met", "", "| Site | Error | Jobs |", "|---|---|---:|"]
        L += [f"| {label.get(s, s)} | {e} | {n} |" for (s, e), n in errs.most_common(20)]
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"Report: {REPORT}")


def reclassify(c):
    """Offline, no requests: re-read the stored links of jobs with no system (blank / employer site / needs browser) with the
    current patterns (apply.PLATFORMS + EXTRA) and set the platform where one is now recognised. Prints what changed."""
    n = 0
    rows = c.execute("select site, job_id, board_url, final_url, platform from portals where platform in "
                     "('', ?, ?)", (EMPLOYER, NEEDS_BROWSER)).fetchall()
    for site, jid, board, final, plat in rows:
        new = platform(final or "", board or "")
        if new and new != plat:
            c.execute("update portals set platform=?, how=how || ' + reclassified offline (new patterns)', checked_at=? where site=? and job_id=?",
                      (new, now(), site, jid))
            n += 1
            print(f"  {site}:{jid}  {plat or '(blank)'} -> {new}")
    c.commit()
    print(f"{n} of {len(rows)} jobs with no known system now have one.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "report", "reclassify"])
    ap.add_argument("--band", action="append", help="band to resolve (repeatable, default: Strong)")
    ap.add_argument("--site", action="append", help="only this site (repeatable); 'employer' = employer career pages")
    ap.add_argument("--limit", type=int, default=0, help="at most N network look-ups per site")
    ap.add_argument("--delay", type=float, default=1.5, help="seconds between requests (minimum 1)")
    ap.add_argument("--offline-only", action="store_true")
    ap.add_argument("--no-employer", action="store_true", help="don't fetch employer career pages")
    ap.add_argument("--redo", action="store_true", help="look again at jobs already checked")
    a = ap.parse_args()
    if a.cmd == "report":
        write_report(db())
    elif a.cmd == "reclassify":
        reclassify(db())
    else:
        run(a)


if __name__ == "__main__":
    main()
