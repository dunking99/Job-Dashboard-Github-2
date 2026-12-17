"""Readers for employers' public job feeds (applicant-tracking systems) and plain careers pages.

Used by policy_orgs.py (think tanks) and intl_orgs.py (international bodies). Every reader returns a list of jobs as
dicts: id, title, location, url, apply_url, description, posted, closing, salary, raw (the item as the feed gave it).
Nothing here writes to a database. Unknown values are "" (the caller stores _unknown_).

Readers (platform -> what the slug is):
  greenhouse   board token            boards-api.greenhouse.io/v1/boards/<slug>/jobs?content=true
  lever        site name              api.lever.co/v0/postings/<slug>   ("eu:<slug>" for api.eu.lever.co)
  ashby        board name             api.ashbyhq.com/posting-api/job-board/<slug>
  workable     account                apply.workable.com/api/v3/accounts/<slug>/jobs (+ one detail call per new job)
  smartrecruiters company id          api.smartrecruiters.com/v1/companies/<slug>/postings
  recruitee    subdomain              <slug>.recruitee.com/api/offers/
  teamtailor   subdomain              <slug>.teamtailor.com/jobs.rss
  personio     subdomain              <slug>.jobs.personio.de/xml
  bamboohr     subdomain              <slug>.bamboohr.com/careers/list (+ one detail call per new job)
  pinpoint     subdomain              <slug>.pinpointhq.com/postings.json
  workday      tenant/wdN/site        <tenant>.<wdN>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs (+ detail per new job)
  sfrmk        host                   SAP SuccessFactors career site (jobs2web): <host>/search/?q=&startrow=N  (HTML)
  icims        subdomain              <slug>.icims.com/jobs/search?ss=1&in_iframe=1  (HTML)
  page         careers page URL       links on the page that look like single vacancies; each linked page is read for
                                      its title, text and any JobPosting data
"""
import html as htmllib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime
from urllib.parse import urljoin, urlparse

import requests

UA = "Mozilla/5.0 (compatible; PersonalJobFinder/1.0)"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.8"})


class Blocked(Exception):
    """The site refused us (403/429/challenge page)."""


_last = [0.0]
CDP = {"url": None, "pw": None, "browser": None, "page": None}   # set CDP["url"] (e.g. http://127.0.0.1:9235) to read
                                                                # blocked pages through a real Chrome you opened yourself


class _Page:
    def __init__(self, url, html):
        self.url, self.text, self.status_code = url, html, 200

    def json(self):
        return json.loads(re.sub(r"(?s)^.*?<pre[^>]*>(.*)</pre>.*$", r"\1", self.text))


def chrome_get(url, wait_ms=4000):
    """Open url in its own tab of the Chrome on CDP["url"] and return the page HTML (waits for a check to clear)."""
    if CDP["browser"] is None:
        from playwright.sync_api import sync_playwright
        CDP["pw"] = sync_playwright().start()
        CDP["browser"] = CDP["pw"].chromium.connect_over_cdp(CDP["url"], timeout=15000)
        ctx = CDP["browser"].contexts[0]
        CDP["page"] = ctx.new_page()
    pg = CDP["page"]
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    for _ in range(30):   # up to ~60 s for a Cloudflare / bot check to pass (tick it in the window if it asks)
        pg.wait_for_timeout(2000 if _ else wait_ms)
        if not re.search(r"just a moment|attention required|security checkpoint|access denied", pg.title(), re.I):
            break
    else:
        raise Blocked(f"check did not clear in Chrome for {urlparse(url).netloc}")
    return _Page(pg.url, pg.content())


def chrome_close():
    if CDP["page"] is not None:
        try:
            CDP["page"].close()   # only our own tab; the Chrome window stays open
        except Exception:
            pass
    if CDP["pw"] is not None:
        CDP["pw"].stop()
    CDP.update(pw=None, browser=None, page=None)


def pause(delay):
    wait = delay - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()


def http(method, url, delay, **kw):
    """One polite request; retries twice on connection errors and 5xx; raises Blocked on 403/429/challenge.
    With CDP["url"] set, a blocked GET is tried once more through the real Chrome."""
    try:
        return _http(method, url, delay, **kw)
    except Blocked:
        if CDP["url"] and method == "GET":
            pause(delay)
            return chrome_get(url)
        raise


def _http(method, url, delay, **kw):
    kw.setdefault("timeout", 30)
    for attempt in range(3):
        pause(delay)
        try:
            r = SESSION.request(method, url, **kw)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code in (403, 429) or (r.status_code == 503 and "cf-" in r.text[:3000].lower()):
            raise Blocked(f"HTTP {r.status_code} from {urlparse(url).netloc}")
        if r.status_code >= 500 and attempt < 2:
            time.sleep(3 * (attempt + 1))
            continue
        r.raise_for_status()
        if re.search(r"<title>\s*(just a moment|attention required|access denied)", r.text[:3000], re.I):
            raise Blocked(f"challenge page from {urlparse(url).netloc}")
        return r
    raise RuntimeError("unreachable")


def text(h):
    """HTML -> readable plain text (keeps paragraph breaks)."""
    if not h:
        return ""
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article)>", "\n", h)
    h = re.sub(r"(?i)<li[^>]*>", "- ", h)
    h = htmllib.unescape(re.sub(r"<[^>]+>", " ", h)).replace("\xa0", " ")
    h = re.sub(r"[ \t\r\f\v]+", " ", h)
    h = re.sub(r"\n\s*\n+", "\n\n", re.sub(r" *\n *", "\n", h))
    return h.strip()


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def iso(v):
    """Many date spellings -> YYYY-MM-DD, or "" if it cannot be read for sure."""
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)):   # epoch milliseconds or seconds
        try:
            return datetime.utcfromtimestamp(v / 1000 if v > 1e11 else v).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return ""
    s = str(v).strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[ \-/.]+([A-Za-z]{3,9})\.?[ \-/.,]+(\d{4})\b", s)
    if m and m.group(2)[:3].lower() in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1))).isoformat()
        except ValueError:
            return ""
    m = re.search(r"\b([A-Za-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})\b", s)
    if m and m.group(1)[:3].lower() in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2))).isoformat()
        except ValueError:
            return ""
    m = re.match(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b", s)   # day first (European sites)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return ""
    return ""


def J(id_, title, location="", url="", description="", posted="", closing="", salary="", apply_url="", raw=None):
    return {"id": str(id_), "title": (title or "").strip(), "location": (location or "").strip(), "url": url or "",
            "apply_url": apply_url or "", "description": description or "", "posted": iso(posted),
            "closing": iso(closing), "salary": (salary or "").strip(), "raw": raw if raw is not None else {}}


# ----------------------------------------------------------------------------------------------- ATS readers
def greenhouse(slug, delay, known=()):
    d = http("GET", f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true", delay).json()
    out = []
    for p in d.get("jobs", []):
        out.append(J(p["id"], p.get("title"), (p.get("location") or {}).get("name", ""), p.get("absolute_url"),
                     text(htmllib.unescape(p.get("content") or "")), p.get("first_published") or p.get("updated_at"),
                     raw={k: v for k, v in p.items() if k != "content"}))
    return out


def lever(slug, delay, known=()):
    host = "api.eu.lever.co" if slug.startswith("eu:") else "api.lever.co"
    slug = slug.split(":", 1)[-1]
    d = http("GET", f"https://{host}/v0/postings/{slug}?mode=json", delay).json()
    out = []
    for p in d:
        cat = p.get("categories") or {}
        loc = "; ".join(cat.get("allLocations") or []) or cat.get("location", "")
        desc = "\n\n".join(filter(None, [p.get("descriptionPlain"), "\n\n".join(
            (l.get("text", "") + "\n" + text(l.get("content", ""))) for l in p.get("lists") or []), p.get("additionalPlain")]))
        sal = p.get("salaryRange") or {}
        salary = f"{sal.get('currency', '')} {sal.get('min', '')} - {sal.get('max', '')} {sal.get('interval', '')}".strip() if sal else ""
        out.append(J(p["id"], p.get("text"), loc, p.get("hostedUrl"), desc, p.get("createdAt"), salary=salary,
                     apply_url=p.get("applyUrl"), raw={k: v for k, v in p.items() if k not in ("description", "descriptionPlain", "lists", "additional", "additionalPlain")}))
    return out


def ashby(slug, delay, known=()):
    d = http("GET", f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true", delay).json()
    out = []
    for p in d.get("jobs", []):
        if p.get("isListed") is False:
            continue
        locs = [p.get("location") or ""] + [a.get("location", "") for a in p.get("secondaryLocations") or []]
        comp = (p.get("compensation") or {}).get("compensationTierSummary") or ""
        out.append(J(p["id"], p.get("title"), "; ".join(filter(None, locs)), p.get("jobUrl"), p.get("descriptionPlain") or text(p.get("descriptionHtml")),
                     p.get("publishedAt"), salary=comp, apply_url=p.get("applyUrl"),
                     raw={k: v for k, v in p.items() if k not in ("descriptionHtml", "descriptionPlain")}))
    return out


def workable(slug, delay, known=()):
    out, token = [], None
    while True:
        body = {"query": "", "location": [], "department": [], "worktype": [], "remote": []}
        if token:
            body["token"] = token
        d = http("POST", f"https://apply.workable.com/api/v3/accounts/{slug}/jobs", delay, json=body).json()
        for p in d.get("results", []):
            loc = p.get("location") or {}
            where = ", ".join(filter(None, [loc.get("city"), loc.get("region"), loc.get("country")]))
            url = f"https://apply.workable.com/{slug}/j/{p['shortcode']}/"
            desc = ""
            if p["shortcode"] not in known:
                try:
                    det = http("GET", f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{p['shortcode']}", delay).json()
                    desc = "\n\n".join(filter(None, [text(det.get("description")), text(det.get("requirements")), text(det.get("benefits"))]))
                except (requests.RequestException, ValueError):
                    pass
            out.append(J(p["shortcode"], p.get("title"), where, url, desc, p.get("published"), raw=p))
        token = d.get("nextPage")
        if not token or not d.get("results"):
            break
    return out


def smartrecruiters(slug, delay, known=()):
    out, offset = [], 0
    while True:
        d = http("GET", f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset={offset}", delay).json()
        for p in d.get("content", []):
            loc = p.get("location") or {}
            where = loc.get("fullLocation") or ", ".join(filter(None, [loc.get("city"), loc.get("country", "").upper()]))
            desc = ""
            if str(p["id"]) not in known:
                try:
                    det = http("GET", f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{p['id']}", delay).json()
                    sec = (det.get("jobAd") or {}).get("sections") or {}
                    desc = "\n\n".join(text((sec.get(k) or {}).get("text")) for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
                except (requests.RequestException, ValueError):
                    pass
            out.append(J(p["id"], p.get("name"), where, f"https://jobs.smartrecruiters.com/{slug}/{p['id']}", desc.strip(), p.get("releasedDate"), raw=p))
        offset += 100
        if offset >= d.get("totalFound", 0) or not d.get("content"):
            break
    return out


def recruitee(slug, delay, known=()):
    d = http("GET", f"https://{slug}.recruitee.com/api/offers/", delay).json()
    out = []
    for p in d.get("offers", []):
        where = p.get("location") or ", ".join(filter(None, [p.get("city"), p.get("country")]))
        sal = p.get("salary") or {}
        salary = f"{sal.get('currency') or ''} {sal.get('min') or ''} - {sal.get('max') or ''} {sal.get('period') or ''}".strip(" -") if sal.get("min") or sal.get("max") else ""
        out.append(J(p["id"], p.get("title"), where, p.get("careers_url"), text((p.get("description") or "") + (p.get("requirements") or "")),
                     p.get("published_at") or p.get("created_at"), p.get("close_at"), salary, p.get("careers_apply_url"),
                     raw={k: v for k, v in p.items() if k not in ("description", "requirements", "open_questions", "translations")}))
    return out


def teamtailor(slug, delay, known=()):
    r = http("GET", f"https://{slug}.teamtailor.com/jobs.rss", delay)
    root = ET.fromstring(r.content)
    ns = {"tt": "https://teamtailor.com/locations"}
    out = []
    for it in root.iter("item"):
        g = lambda t: (it.findtext(t) or "").strip()
        link = g("link")
        jid = g("guid") or link.rstrip("/").rsplit("/", 1)[-1]
        locs = [", ".join(filter(None, [(l.findtext("tt:city", namespaces=ns) or ""), (l.findtext("tt:country", namespaces=ns) or "")]))
                for l in it.findall("tt:locations/tt:location", ns)]
        pub = g("pubDate")
        try:
            pub = datetime.strptime(pub[:25].strip(), "%a, %d %b %Y %H:%M:%S").date().isoformat()
        except ValueError:
            pass
        out.append(J(jid, g("title"), "; ".join(filter(None, locs)) or g("remoteStatus"), link, text(g("description")), pub,
                     raw={"title": g("title"), "link": link, "pubDate": g("pubDate"), "locations": locs}))
    return out


def personio(slug, delay, known=()):
    out = []
    for tld in ("de", "com"):
        try:
            r = http("GET", f"https://{slug}.jobs.personio.{tld}/xml?language=en", delay)
        except requests.HTTPError:
            continue
        root = ET.fromstring(r.content)
        for p in root.iter("position"):
            g = lambda t: (p.findtext(t) or "").strip()
            desc = "\n\n".join(f"{d.findtext('name') or ''}\n{text(d.findtext('value') or '')}" for d in p.iter("jobDescription"))
            jid = g("id")
            out.append(J(jid, g("name"), g("office"), f"https://{slug}.jobs.personio.{tld}/job/{jid}", desc.strip(), g("createdAt"),
                         raw={t: g(t) for t in ("id", "subcompany", "office", "department", "recruitingCategory", "name", "employmentType", "seniority", "schedule", "yearsOfExperience", "occupation", "occupationCategory", "createdAt")}))
        return out
    return out


def bamboohr(slug, delay, known=()):
    d = http("GET", f"https://{slug}.bamboohr.com/careers/list", delay).json()
    out = []
    for p in d.get("result", []):
        loc = p.get("location") or {}
        where = ", ".join(filter(None, [loc.get("city"), loc.get("state")])) or (p.get("atsLocation") or {}).get("country") or ""
        desc, posted = "", ""
        if str(p["id"]) not in known:
            try:
                det = http("GET", f"https://{slug}.bamboohr.com/careers/{p['id']}/detail", delay).json().get("result", {}).get("jobOpening", {})
                desc, posted = text(det.get("description")), det.get("datePosted")
            except (requests.RequestException, ValueError):
                pass
        out.append(J(p["id"], p.get("jobOpeningName"), where, f"https://{slug}.bamboohr.com/careers/{p['id']}", desc, posted, raw=p))
    return out


def pinpoint(slug, delay, known=()):
    host = slug if "." in slug else f"{slug}.pinpointhq.com"   # custom domains (jobs.clientearth.org) work the same
    d = http("GET", f"https://{host}/postings.json", delay).json()
    out = []
    for p in d.get("data", []):
        loc = p.get("location") or {}
        desc = "\n\n".join(text(p.get(k)) for k in ("description", "key_responsibilities", "skills_knowledge_expertise", "benefits") if p.get(k))
        sal = p.get("compensation") if p.get("compensation_visible", True) else ""
        out.append(J(p["id"], p.get("title"), loc.get("name") or ", ".join(filter(None, [loc.get("city"), loc.get("province")])), p.get("url"),
                     desc, "", p.get("deadline_at"), sal or "", raw={k: v for k, v in p.items() if k not in ("description", "key_responsibilities", "skills_knowledge_expertise", "benefits")}))
    return out


def workday(slug, delay, known=()):
    tenant, cluster, site = slug.split("/")
    host = f"https://{tenant}.{cluster}.myworkdayjobs.com"
    base = f"{host}/wday/cxs/{tenant}/{site}"
    out, offset, total = [], 0, None
    while total is None or offset < total:
        d = http("POST", base + "/jobs", delay, json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""}).json()
        if total is None:
            total = d.get("total", 0)
        posts = d.get("jobPostings") or []
        if not posts:
            break
        for p in posts:
            jid = p["externalPath"].rsplit("_", 1)[-1]
            url, loc, desc, posted, closing = f"{host}/{site}{p['externalPath']}", p.get("locationsText", ""), "", "", ""
            if jid not in known:
                try:
                    info = http("GET", base + p["externalPath"], delay).json().get("jobPostingInfo", {})
                    desc, posted, closing = text(info.get("jobDescription")), info.get("startDate", ""), info.get("endDate", "")
                    url = info.get("externalUrl") or url
                    extra = [x for x in (info.get("additionalLocations") or []) if isinstance(x, str)]
                    loc = "; ".join(filter(None, [info.get("location", "")] + extra)) or loc
                except (requests.RequestException, ValueError):
                    pass
            if not closing:
                m = re.search(r"last day to apply[^:]*:\s*(\d{2})/(\d{2})/(\d{4})", " ".join(p.get("bulletFields") or []), re.I)
                if m:   # Workday writes this one month-first (12/04/2026 = 4 Dec)
                    closing = f"{m.group(3)}-{m.group(1)}-{m.group(2)}"
            out.append(J(jid, p.get("title"), loc, url, desc, posted, closing, raw=p))
        offset += 20
    return out


def sfrmk(host, delay, known=()):
    """SAP SuccessFactors career site (jobs2web): 25 results per HTML page, then one page per new job for the text."""
    out, start, total = [], 0, None
    while total is None or start < total:
        h = http("GET", f"https://{host}/search/?q=&sortColumn=referencedate&sortDirection=desc&startrow={start}", delay).text
        if total is None:
            m = re.search(r"Results\s*<b>[^<]*</b>\s*of\s*<b>([\d,]+)</b>", h)
            total = int(m.group(1).replace(",", "")) if m else 0
        rows = re.findall(r'(?s)<tr class="data-row[^"]*">(.*?)</tr>', h)
        if not rows:
            break
        for row in rows:
            m = re.search(r'class="jobTitle-link" href="([^"]+)">([^<]+)', row)
            if not m:
                continue
            path, title = m.group(1), htmllib.unescape(m.group(2))
            jid = re.search(r"/(\d+)/?$", path).group(1) if re.search(r"/(\d+)/?$", path) else path
            loc = text(re.search(r'(?s)class="jobLocation[^"]*">(.*?)</span>', row).group(1)) if re.search(r'(?s)class="jobLocation[^"]*">(.*?)</span>', row) else ""
            dt = re.search(r'(?s)class="jobDate[^"]*">(.*?)</span>', row)
            url = urljoin(f"https://{host}", path)
            desc = closing = ""
            if jid not in known:
                try:
                    page = http("GET", url, delay).text
                    m2 = re.search(r'(?s)<span class="jobdescription">(.*?)</span>\s*</div>', page) or re.search(r'(?s)itemprop="description"[^>]*>(.*?)</(?:span|div)>\s*</div>', page)
                    desc = text(m2.group(1)) if m2 else ""
                    m3 = re.search(r"(?i)(?:closing date|deadline|apply by)[^0-9A-Za-z]{0,20}([0-9]{1,2}[ ./-][A-Za-z0-9]{2,9}[ ./-][0-9]{4})", text(page))
                    closing = m3.group(1) if m3 else ""
                except requests.RequestException:
                    pass
            out.append(J(jid, title, loc, url, desc, text(dt.group(1)) if dt else "", closing, raw={"path": path, "title": title, "location": loc}))
        start += 25
    return out


def icims(slug, delay, known=()):
    out, page = [], 0
    while True:
        h = http("GET", f"https://{slug}.icims.com/jobs/search?ss=1&in_iframe=1&pr={page}", delay).text
        rows = re.findall(r'(?s)<a [^>]*href="(https://[^"]+/jobs/(\d+)/[^"]+/job[^"]*)"[^>]*>\s*(?:<span[^>]*>[^<]*</span>)?\s*<h3[^>]*>\s*([^<]+)', h)
        if not rows:
            break
        for url, jid, title in rows:
            out.append(J(jid, htmllib.unescape(title), "", url.split("?")[0], raw={"url": url}))
        page += 1
        if f"pr={page}" not in h:
            break
    return out


# ----------------------------------------------------------------------------------------------- plain careers pages
JOBWORDS = re.compile(r"(?i)\b(vacanc|job|career|opportunit|role|position|post|recruit|intern|fellow|officer|manager|assistant|analyst|"
                      r"researcher|director|head of|coordinator|lead|associate|economist|advisor|adviser|trainee|traineeship|placement|"
                      r"apprentice|executive|specialist|editor|consultant|engineer|scientist|administrator)")
NAV = re.compile(r"(?i)^(apply( now)?|read more|more|find out more|learn more|view|view (job|role|vacancy|all)|details|more info(rmation)?|"
                 r"here|click here|download|see more|careers?|jobs?|vacancies|current vacancies|work (with|for) us|join us|"
                 r"opportunities|back|next|previous|home|contact( us)?|about( us)?|share|linkedin|twitter|facebook|email)$")
SKIP_PATH = re.compile(r"(?i)/(tag|tags|category|categories|author|page|feed|search|wp-json|wp-content/themes|events?|news|press|blog|"
                       r"publications?|research|people|team|our-people|staff|experts?|podcasts?|videos?|topics?|programmes?|projects?|"
                       r"donate|subscribe|newsletter|privacy|cookies?|login|account|cart)(/|$)")
ATS_JOB = re.compile(r"(?i)(apply\.workable\.com/[^/]+/j/|greenhouse\.io/[^/]+/jobs/\d|jobs\.(eu\.)?lever\.co/[^/]+/[0-9a-f\-]{20,}|"
                     r"jobs\.ashbyhq\.com/[^/]+/[0-9a-f\-]{20,}|\.teamtailor\.com/jobs/\d|\.recruitee\.com/o/|\.pinpointhq\.com/(en/)?postings/|"
                     r"\.bamboohr\.com/(careers|jobs)/\d|\.jobs\.personio\.(de|com)/job/\d|charityjob\.co\.uk/jobs/[^/]+/[^/]+/\d|"
                     r"w4mpjobs\.org/JobDetails|\.tal\.net/vx/.*/opp/\d|\.eploy\.net/vacancies/\d|myworkdayjobs\.com/.+/job/|"
                     r"heyplumm\.com/[^/]+/careers/[^/]+/[^/]+/\d|careers\.hibob\.com/jobs/|\.webitrecruit\.com/.*vacancy|\.networxrecruitment\.com/.*vacanc|"
                     r"\.applytojob\.com/apply/[A-Za-z0-9]+|\.breezy\.hr/p/|cvwarehouse\.com/.*jobId=)")


def _ld_jobposting(h):
    for m in re.finditer(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', h):
        try:
            d = json.loads(m.group(1).strip())
        except ValueError:
            continue
        stack = [d]
        while stack:
            x = stack.pop()
            if isinstance(x, list):
                stack.extend(x)
            elif isinstance(x, dict):
                t = x.get("@type")
                if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                    return x
                stack.extend(x.get("@graph", []) if isinstance(x.get("@graph"), list) else [])
    return None


def _main_text(h):
    m = re.search(r"(?is)<main[^>]*>(.*?)</main>", h) or re.search(r"(?is)<article[^>]*>(.*?)</article>", h)
    body = m.group(1) if m else (re.search(r"(?is)<body[^>]*>(.*)</body>", h) or re.match(r"(?s)(.*)", h)).group(1)
    body = re.sub(r"(?is)<(header|footer|nav|aside|form)[^>]*>.*?</\1>", " ", body)
    return text(body)


def _closing_from_text(t):
    m = re.search(r"(?i)(?:closing date|application deadline|deadline( for applications)?|applications close|apply by|closes)\s*(?:is|:|-|–|on)?\s*"
                  r"(?:[A-Za-z]+day,?\s*)?(?:\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)?\s*(?:on\s*)?)?(?:[A-Za-z]+day,?\s*)?"
                  r"(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9},?\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|\d{1,2}[/.]\d{1,2}[/.]\d{4})", t)
    return iso(m.group(2)) if m else ""


def page_links(url, h, opts):
    """Candidate vacancy links on a careers page -> [(absolute url, link text)]."""
    base = urlparse(url)
    root_path = base.path.rstrip("/")
    match = re.compile(opts["match"]) if opts.get("match") else None
    exclude = re.compile(opts["exclude"]) if opts.get("exclude") else None
    found, seen = [], set()
    for m in re.finditer(r'(?is)<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', h):
        href, inner = htmllib.unescape(m.group(1)).strip(), m.group(2)
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        u = urljoin(url, href).split("#")[0]
        p = urlparse(u)
        label = re.sub(r"\s+", " ", text(inner)).strip()
        if exclude and exclude.search(u):
            continue
        ok = False
        if match:
            ok = bool(match.search(u))
        elif ATS_JOB.search(u):
            ok = True
        elif p.netloc.replace("www.", "") == base.netloc.replace("www.", ""):
            path = p.path.rstrip("/")
            if path.lower().endswith(".pdf"):
                ok = bool(JOBWORDS.search(label + " " + path))
            elif root_path and path.startswith(root_path + "/") and path != root_path and not SKIP_PATH.search(path[len(root_path):]):
                ok = True   # a page under the careers page
            elif re.search(r"(?i)/(jobs?|vacanc(y|ies)|careers?|opportunit(y|ies)|work-(with|for)-us|join-us|recruitment)/[a-z0-9][a-z0-9\-]{8,}/?$", path) and not SKIP_PATH.search(path):
                ok = True
        if not ok or u.rstrip("/") == url.rstrip("/") or u in seen:
            continue
        if NAV.match(label) or len(label) < 4:
            label = ""   # keep the link, but the title comes from the job page
        seen.add(u)
        strong = bool(match or ATS_JOB.search(u) or u.lower().endswith(".pdf"))
        found.append((u, label, strong))
    return found


CUES = [r"closing date|deadline|apply by|applications close|closes on", r"salary|£\s?\d|€\s?\d|per annum|pro rata",
        r"job description|role description|person specification|recruitment pack|job pack|candidate pack",
        r"full[- ]time|part[- ]time|hours per week|fixed[- ]term|permanent|contract type|maternity cover|days per week",
        r"how to apply|to apply,|to apply for|submit (your|a) (cv|application)|application form",
        r"report(s|ing) to|line manager|responsibilities|you will|the role"]


def looks_like_vacancy(t):
    """A page under a careers page counts as a vacancy only if it reads like one (3 of the 6 cue groups)."""
    return sum(1 for c in CUES if re.search(c, t, re.I)) >= 3


def render_get(url, wait_ms=6000):
    """HTML of a page after its JavaScript has run (headless Chromium started and closed here)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)  # installed Chrome, no Playwright download
        try:
            pg = b.new_page(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36 PersonalJobFinder/1.0")
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(wait_ms)
            return pg.url, pg.content()
        finally:
            b.close()


def page(url, delay, known=(), opts=None):
    """A plain careers page: each vacancy link is opened once (when not stored yet) for its title, text and dates.
    opts: match (regex a vacancy link must match), exclude (regex), render (run the page's JavaScript first),
    location (default place), max (most links read, default 60)."""
    opts = opts or {}
    if opts.get("render"):
        pause(delay)
        url, h = render_get(url)
    else:
        h = http("GET", url, delay).text
    out = []
    for u, label, strong in page_links(url, h, opts)[: opts.get("max", 60)]:
        jid = re.sub(r"^https?://(www\.)?", "", u).rstrip("/")
        title, desc, closing, posted, loc, salary, raw = label, "", "", "", opts.get("location", ""), "", {"link_text": label, "from_page": url}
        if jid not in known and not u.lower().endswith(".pdf"):
            try:
                ph = http("GET", u, delay).text
                jp = _ld_jobposting(ph)
                if jp:
                    raw["job_posting"] = jp
                    title = jp.get("title") or title
                    desc = text(jp.get("description"))
                    posted, closing = jp.get("datePosted", ""), jp.get("validThrough", "")
                    jl = jp.get("jobLocation")
                    jl = jl[0] if isinstance(jl, list) and jl else jl
                    if isinstance(jl, dict):
                        a = jl.get("address") or {}
                        if isinstance(a, dict):
                            loc = ", ".join(filter(None, [a.get("addressLocality"), a.get("addressCountry") if isinstance(a.get("addressCountry"), str) else ""])) or loc
                if not title or not desc:
                    h1 = re.search(r"(?is)<h1[^>]*>(.*?)</h1>", ph)
                    og = re.search(r'(?i)<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', ph)
                    t = re.search(r"(?is)<title[^>]*>(.*?)</title>", ph)
                    title = title or (text(h1.group(1)) if h1 else "") or (htmllib.unescape(og.group(1)) if og else "") or (text(t.group(1)) if t else "")
                    desc = desc or _main_text(ph)[:20000]
                if not jp and not strong and not looks_like_vacancy(desc):
                    continue   # an information page under the careers page (benefits, FAQs, how we recruit)
                closing = closing or _closing_from_text(desc)
                m = re.search(r"(?i)salary[^0-9£€$]{0,30}([£€$][\d,.]+k?(?:\s*(?:-|–|to)\s*[£€$]?[\d,.]+k?)?(?:\s*(?:per annum|pa|p\.a\.|a year|per year|pro rata|FTE))?)", desc)
                salary = m.group(1) if m else ""
            except (requests.RequestException, Blocked) as e:
                raw["page_error"] = str(e)[:200]
                if not strong:
                    continue
        if not title:
            raw["_title_from_url"] = True   # the runner keeps a stored title over this guess
            title = label or urlparse(u).path.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").replace(".pdf", "").strip().capitalize()
        out.append(J(jid, re.sub(r"\s+", " ", title)[:300], loc, u, desc, posted, closing, salary, raw=raw))
    return out


READERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workable": workable, "smartrecruiters": smartrecruiters,
           "recruitee": recruitee, "teamtailor": teamtailor, "personio": personio, "bamboohr": bamboohr, "pinpoint": pinpoint,
           "workday": workday, "sfrmk": sfrmk, "icims": icims}


def read(platform, slug, delay, known=(), opts=None):
    if platform == "page":
        return page(slug, delay, known, opts)
    return READERS[platform](slug, delay, known)
