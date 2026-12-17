#!/usr/bin/env python3
"""public_extra.py - job scraper for five UK public employers.

Senedd, National Audit Office, Greater London Authority, Welsh Government,
Northern Ireland Civil Service.

Normal use (all saving / printing / command line is done by runner.py):
    python public_extra.py --list
    python public_extra.py --all
    python public_extra.py --org Senedd --limit 3

Check the parsers against the saved pages (no internet):
    python public_extra.py --selftest
"""
import datetime
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "policy_orgs"))
import runner, feeds  # noqa: E402  (existing helper modules, not rewritten)

SOURCE = "public_extra"
LABEL = "Public bodies (extra)"
DB_FILE = os.path.join(HERE, "public_extra.sqlite")
CSV_FILE = os.path.join(HERE, "public_extra_jobs.csv")

SENEDD_URL = "https://jobs.senedd.wales/"
NAO_URL = "https://www.nao.org.uk/about-us/jobs/current-vacancies/"
GLA_URL = "https://www.london.gov.uk/take-part/working-city-hall/current-vacancies"
WALES_URL = ("https://cais.tal.net/vx/lang-en-GB/mobile-0/appcentre-ext/brand-7/"
             "candidate/jobboard/vacancy/3/adv/")
NICS_URL = "https://irecruit-ext.hrconnect.nigov.net/jobs/vacancies.aspx"

ORGS = [
    {"name": "Senedd", "platform": "senedd", "slug": SENEDD_URL},
    {"name": "National Audit Office", "platform": "nao", "slug": NAO_URL},
    {"name": "Greater London Authority", "platform": "gla", "slug": GLA_URL},
    {"name": "Welsh Government", "platform": "wales", "slug": WALES_URL},
    {"name": "Northern Ireland Civil Service", "platform": "nics", "slug": NICS_URL},
]

WALES_MIN_DELAY = 10  # robots.txt of the Welsh Government job site asks for 10 s
GLA_MAX_PAGES = 50    # safety stop for the "?page=N" loop

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
GLA_TOTAL_RE = re.compile(r"Showing\s+\d+\s*-\s*\d+\s+of\s+(\d+)\s+results?", re.I)
WALES_TOTAL_RE = re.compile(r"(\d+)\s+results?\s+match", re.I)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def make_soup(html):
    return BeautifulSoup(html or "", "html.parser")


def clean(s):
    """Collapse all whitespace to single spaces."""
    return " ".join((s or "").split())


def redact(text):
    """Replace every email address with [email removed]."""
    return EMAIL_RE.sub("[email removed]", text or "")


def describe(node):
    """Readable text of a tag (or HTML string) with emails removed."""
    if isinstance(node, str):
        node = make_soup(node)
    for a in node.find_all("a", href=re.compile(r"^\s*mailto:", re.I)):
        a.replace_with("[email removed]")
    return redact(feeds.text(str(node))).strip()


def query_value(url, name):
    """Value of a query-string key (key name is not case sensitive)."""
    for key, values in parse_qs(urlparse(url).query).items():
        if key.lower() == name.lower() and values:
            return values[0].strip()
    return ""


def split_label(node, label_tag):
    """For '<strong>LABEL: </strong>value' return (lower-case label, value)."""
    lab = clean(label_tag.get_text(" "))
    full = clean(node.get_text(" "))
    value = full[len(lab):].strip() if full.startswith(lab) else full
    return lab.rstrip(":").strip().lower(), value


def dmy_to_iso(value):
    """'10/12/2026' (day/month/year) -> '2026-12-10', or ''."""
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", value or "")
    if not m:
        return ""
    day, month, year = (int(x) for x in m.groups())
    try:
        return datetime.date(year, month, day).isoformat()
    except ValueError:
        return ""


def dedupe(jobs):
    """Keep the first job for each id, in order."""
    seen, out = set(), []
    for j in jobs:
        if j["id"] not in seen:
            seen.add(j["id"])
            out.append(j)
    return out


# --------------------------------------------------------------------------
# Senedd  (one request, no job pages)
# --------------------------------------------------------------------------
def parse_senedd(html, list_url=SENEDD_URL):
    soup = make_soup(html)
    box = soup.select_one("div.vacancy-list")
    if box is None:
        raise RuntimeError("Senedd: div.vacancy-list not found (page changed?)")
    base = list_url.split("#")[0]
    jobs = []
    for panel in box.select("div.panel.panel-default"):
        title_el = panel.select_one("h3.vacancy-job-title")
        id_el = panel.select_one('div[id^="v-"]')
        if title_el is None or id_el is None:
            raise RuntimeError("Senedd: a vacancy panel has no title or id (page changed?)")
        m = re.search(r"\d+", id_el.get("id", ""))
        if not m:
            raise RuntimeError("Senedd: vacancy id has no number (page changed?)")
        jid = m.group(0)
        loc_el = panel.select_one("h3.vacancy-list-header-location")
        location = clean(loc_el.get_text(" ")) if loc_el else ""

        details = {}
        for row in panel.select("div.vacancy-details-headers"):
            lab = row.select_one(".vacancy-header-text")
            val = row.select_one(".vacancy-body-text")
            if lab is not None and val is not None:
                details[clean(lab.get_text(" ")).lower()] = clean(val.get_text(" "))
        if not location:
            location = details.get("location", "")

        description = ""
        left = panel.select_one("div.vacancy-details-left")
        if left is not None:
            hr = left.find("hr")
            if hr is not None:
                fragment = "".join(str(x) for x in hr.next_siblings)
                description = describe(fragment)

        apply_link = panel.select_one('a[href*="/ApplyNow/"]')
        url = base + "#v-" + jid
        apply_url = urljoin(base, apply_link["href"]) if apply_link else url

        jobs.append(feeds.J(
            jid, clean(title_el.get_text(" ")),
            location=location, url=url, description=description,
            closing=details.get("closing date", ""),
            salary=details.get("salary", ""),
            apply_url=apply_url,
            raw={"job_ref": details.get("job ref", "")},
        ))
    return dedupe(jobs)


def read_senedd(org, delay, known):
    url = org["slug"]
    jobs = parse_senedd(feeds.http("GET", url, delay).text, url)
    for job in jobs:
        if job["id"] in known:          # exactly one test per job
            job["description"] = ""
    return jobs


# --------------------------------------------------------------------------
# National Audit Office
# --------------------------------------------------------------------------
def parse_nao_list(html, list_url=NAO_URL):
    soup = make_soup(html)
    box = soup.select_one("div.entry")
    if box is None:
        raise RuntimeError("NAO: div.entry not found (page changed?)")
    jobs = []
    for a in box.select('a[href*="xcdrecruit__Site_ExternalPositionDetails"]'):
        href = a.get("href", "")
        jid = query_value(href, "id")
        if not jid:
            continue
        url = urljoin(list_url, href)
        jobs.append(feeds.J(jid, clean(a.get_text(" ")), url=url, apply_url=url))
    return dedupe(jobs)


def parse_nao_job(html):
    soup = make_soup(html)
    rows = {}
    for tr in soup.select("div.pbBody table.detailList tr"):
        th, td = tr.find("th"), tr.find("td")
        if th is None or td is None:
            continue
        rows[clean(th.get_text(" ")).lower()] = td
    if not rows:
        raise RuntimeError("NAO job page: table.detailList not found (page changed?)")

    def short(label):
        td = rows.get(label)
        return clean(td.get_text(" ")) if td is not None else ""

    low, high = short("minimum salary"), short("maximum salary")
    if low and high:
        salary = low + " - " + high
    else:
        salary = low or high

    parts = []
    for label in ("Job description", "Responsibilities", "Skills required",
                  "Educational requirements"):
        td = rows.get(label.lower())
        if td is None:
            continue
        text = describe(td)
        if text:
            parts.append(label + "\n" + text)

    return {
        "closing": dmy_to_iso(short("close date")),
        "salary": salary,
        "location": short("location"),
        "description": "\n\n".join(parts),
    }


def read_nao(org, delay, known):
    jobs = parse_nao_list(feeds.http("GET", org["slug"], delay).text, org["slug"])
    for job in jobs:
        if job["id"] in known:
            job["description"] = ""
            continue
        d = parse_nao_job(feeds.http("GET", job["url"], delay).text)
        job["closing"] = d["closing"]
        job["salary"] = d["salary"]
        job["location"] = d["location"]
        job["description"] = d["description"]
    return jobs


# --------------------------------------------------------------------------
# Greater London Authority
# --------------------------------------------------------------------------
def parse_gla_list(html, list_url=GLA_URL):
    """Return (total, jobs)."""
    soup = make_soup(html)
    m = GLA_TOTAL_RE.search(clean(soup.get_text(" ")))
    if not m:
        raise RuntimeError("GLA: 'Showing x-y of N results' not found (page changed?)")
    total = int(m.group(1))
    jobs = []
    for card in soup.select("div.card"):
        time_el = card.find("time")
        link = card.select_one("h2 a")
        if time_el is None or link is None or not link.get("href"):
            continue
        href = link["href"]
        url = urljoin(list_url, href)
        path = urlparse(url).path
        jid = path[1:] if path.startswith("/") else path

        salary, reference = "", ""
        for li in card.select("li"):
            strong = li.find("strong")
            if strong is None:
                continue
            lab, value = split_label(li, strong)
            if lab == "salary":
                salary = value
            elif lab == "reference number":
                reference = value

        stamp = time_el.get("datetime", "") or ""
        closing = stamp[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", stamp) else clean(time_el.get_text(" "))

        jobs.append(feeds.J(
            jid, clean(link.get_text(" ")), url=url, closing=closing,
            salary=salary, apply_url=url, raw={"reference_number": reference},
        ))
    return total, dedupe(jobs)


def parse_gla_job(html):
    soup = make_soup(html)
    box = soup.select_one(".field--name-field-c-j-page-components")
    if box is None:
        raise RuntimeError("GLA job page: page components not found (page changed?)")
    link = soup.select_one(".field--name-field-c-j-job-link a[href]")
    apply_url = urljoin(GLA_URL, link["href"]) if link else ""
    for el in box.select("#block-gla-disability-confident-block, .field--name-field-c-j-job-link"):
        el.decompose()
    return {"description": describe(box), "apply_url": apply_url}


def read_gla(org, delay, known):
    base = org["slug"]
    total, first = parse_gla_list(feeds.http("GET", base, delay).text, base)
    jobs = list(first)
    page = 1
    while len(jobs) < total and page <= GLA_MAX_PAGES:
        url = base + "?page=%d" % page
        _, more = parse_gla_list(feeds.http("GET", url, delay).text, base)
        have = {j["id"] for j in jobs}
        new = [j for j in more if j["id"] not in have]
        if not new:
            break
        jobs.extend(new)
        page += 1
    if len(jobs) < total:
        raise RuntimeError("read %d of %d" % (len(jobs), total))
    for job in jobs:
        if job["id"] in known:
            job["description"] = ""
            continue
        d = parse_gla_job(feeds.http("GET", job["url"], delay).text)
        job["description"] = d["description"]
        if d["apply_url"]:
            job["apply_url"] = d["apply_url"]
    return jobs


# --------------------------------------------------------------------------
# Welsh Government
# --------------------------------------------------------------------------
def parse_wales_list(html, list_url=WALES_URL):
    """Return (total, jobs)."""
    soup = make_soup(html)
    m = WALES_TOTAL_RE.search(clean(soup.get_text(" ")))
    if not m:
        raise RuntimeError("Wales: 'N results match' not found (page changed?)")
    total = int(m.group(1))
    if soup.select_one("table.solr_search_list") is None:
        raise RuntimeError("Wales: table.solr_search_list not found (page changed?)")
    jobs = []
    for tr in soup.select("table.solr_search_list tr.search_res"):
        a = tr.select_one("a.subject")
        cells = tr.find_all("td")
        if a is None or not a.get("href") or len(cells) < 3:
            continue
        jid = clean(cells[2].get_text(" "))
        if not jid:
            continue
        url = urljoin(list_url, a["href"])
        jobs.append(feeds.J(
            jid, clean(a.get_text(" ")), url=url,
            closing=clean(cells[1].get_text(" ")), apply_url=url,
        ))
    return total, dedupe(jobs)


def parse_wales_job(html):
    soup = make_soup(html)
    fields = soup.select("div.hform_field_label_pos_left")
    if not fields:
        raise RuntimeError("Wales job page: no label/value fields found (page changed?)")
    salary, location, parts = "", "", []
    for div in fields:
        lab_el = div.select_one(".hform_lbl_text")
        val_el = div.select_one(".form_value")
        if lab_el is None or val_el is None:
            continue
        label = clean(lab_el.get_text(" ")).rstrip(":").strip()
        norm = re.sub(r"\s+", "", label.lower())
        short = clean(val_el.get_text(" "))
        if norm == "salaryrangeorpayband":
            salary = short
        elif norm == "location(s)":
            location = short
        if norm in ("vacancytitle", "closingdate") or norm.startswith("contactpoint"):
            continue
        text = describe(val_el)
        if not text:
            continue
        parts.append(label + (":\n" if "\n" in text else ": ") + text)
    return {"salary": salary, "location": location, "description": "\n\n".join(parts)}


def read_wales(org, delay, known):
    d = max(delay, WALES_MIN_DELAY)
    total, jobs = parse_wales_list(feeds.http("GET", org["slug"], d).text, org["slug"])
    if len(jobs) < total:
        raise RuntimeError("read %d of %d" % (len(jobs), total))
    for job in jobs:
        if job["id"] in known:
            job["description"] = ""
            continue
        info = parse_wales_job(feeds.http("GET", job["url"], d).text)
        job["salary"] = info["salary"]
        job["location"] = info["location"]
        job["description"] = info["description"]
    return jobs


# --------------------------------------------------------------------------
# Northern Ireland Civil Service
# --------------------------------------------------------------------------
def parse_nics_list(html, list_url=NICS_URL):
    soup = make_soup(html)
    stories = soup.select("div.jobs-story")
    if not stories:
        raise RuntimeError("NICS: no div.jobs-story found (page changed?)")
    jobs = []
    for story in stories:
        a = story.select_one("h2 a")
        if a is None or not a.get("href"):
            raise RuntimeError("NICS: a job block has no title link (page changed?)")
        href = a["href"]
        jid = query_value(href, "ID")
        if not jid:
            raise RuntimeError("NICS: a job link has no ID (page changed?)")
        title = clean(a.get_text(" "))
        ref = ""
        m = re.match(r"^(IRC\d+)\s*[-\u2013]\s*(.*)$", title)
        if m:
            ref, title = m.group(1), m.group(2).strip()

        fields = {}
        for p in story.find_all("p"):
            strong = p.find("strong")
            if strong is None:
                continue
            lab, value = split_label(p, strong)
            fields[lab] = value
        if not ref:
            ref = fields.get("ref", "")

        date_el = story.select_one("span.jobs-date")
        closing = ""
        if date_el is not None:
            closing = re.sub(r"^\s*closing\s*date\s*:?\s*", "", clean(date_el.get_text(" ")), flags=re.I)

        url = urljoin(list_url, href)
        job = feeds.J(
            jid, title, location=fields.get("location", ""), url=url,
            closing=closing, salary=fields.get("salary", ""),
            apply_url=url, raw={"reference": ref},
        )
        job["company"] = fields.get("department", "")
        jobs.append(job)
    return dedupe(jobs)


def parse_nics_job(html):
    soup = make_soup(html)
    blurb = soup.select_one("div.jobs-blurb")
    if blurb is None:
        raise RuntimeError("NICS job page: div.jobs-blurb not found (page changed?)")
    return {"description": describe(blurb)}


def read_nics(org, delay, known):
    jobs = parse_nics_list(feeds.http("GET", org["slug"], delay).text, org["slug"])
    for job in jobs:
        if job["id"] in known:
            job["description"] = ""
            continue
        d = parse_nics_job(feeds.http("GET", job["url"], delay).text)
        job["description"] = d["description"]
    return jobs


READERS = {
    "senedd": read_senedd,
    "nao": read_nao,
    "gla": read_gla,
    "wales": read_wales,
    "nics": read_nics,
}


# --------------------------------------------------------------------------
# Self-test (fixtures only, fake http, temporary database, no internet)
# --------------------------------------------------------------------------
FIXTURE_FILES = {
    "senedd_list": "senedd_list.html",
    "nao_list": "nao_list.html",
    "nao_job": "nao_job.html",
    "gla_list": "gla_list.html",
    "gla_job": "gla_job.html",
    "wales_list": "wales_list.html",
    "wales_job": "wales_job.html",
    "ni_list": "ni_list.html",
    "ni_job": "ni_job.html",
}

# Expected values, typed by hand: (id, title, location, salary, closing)
EXPECT_SENEDD = [
    ("150056", "Brand and Design Officer", "Cardiff Bay",
     "£32,028 - £37,076 (Management Band 3 – EO)", "2026-12-09"),
    ("149842", "ICT Network Engineer", "Cardiff Bay",
     "£38,930 - £46,445 (Management Band 2 – HEO)", "2026-12-02"),
]
EXPECT_NAO = [
    ("aJmQ40000000Ax3KAE", "Graduate Audit Associate (ACA Training Scheme)", "", "", ""),
]
EXPECT_GLA = [
    ("take-part/working-city-hall/current-vacancies/senior-campaign-lead-1",
     "Senior Campaign Lead", "", "£54,524 per annum", "2026-12-08"),
    ("audit-manager", "Audit Manager", "", "£71,025.00 ~ £79,723.00", "2026-11-29"),
]
EXPECT_WALES = [
    ("4338", "Student Planner", "", "", "2026-11-30"),
    ("4365", "Cadw Custodian – Kidwelly Castle (Part time)", "", "", "2026-12-01"),
]
EXPECT_NICS = [
    ("89bac69d-d537-48bd-b6e2-d7379ff65989",
     "Higher Professional Technical Officer (HPTO) Deputy Conservation Manager",
     "7A Station Road, Moira", "£37,694 - £38,990 (under review)", "2026-12-18"),
    ("02d59dc4-c1d7-48a0-96c2-abd0272ebeea",
     "Higher Scientific Officer – Research Scientist",
     "AFBI Crossnacreevy", "£37,694 - £38,990 (under review)", "2026-12-04"),
]
LOCATION_STARTS_WITH = {"02d59dc4-c1d7-48a0-96c2-abd0272ebeea"}
EXPECT_NICS_COMPANY = {
    "89bac69d-d537-48bd-b6e2-d7379ff65989": "Department for Communities",
    "02d59dc4-c1d7-48a0-96c2-abd0272ebeea":
        "Agri-Food and Biosciences Institute Northern Ireland (AFBI)",
}


class Known(set):
    """A set that counts how many times each id was tested with `in`."""

    def __init__(self, *args):
        super().__init__(*args)
        self.tests = {}

    def __contains__(self, item):
        self.tests[item] = self.tests.get(item, 0) + 1
        return set.__contains__(self, item)


def read_db_rows(path):
    """Return [(id, description), ...] from the table that has both columns, or None."""
    if not os.path.exists(path):
        return None
    con = sqlite3.connect(path)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for name in tables:
            cols = [r[1] for r in con.execute('PRAGMA table_info("%s")' % name)]
            if "id" in cols and "description" in cols:
                return con.execute('SELECT id, description FROM "%s"' % name).fetchall()
        return None
    finally:
        con.close()


def selftest():
    state = {"n": 0}

    def check(name, cond, detail=""):
        if cond:
            state["n"] += 1
            print("ok    " + name)
        else:
            print("FAIL  " + name + ((" -- " + str(detail)) if detail else ""))
            raise SystemExit(1)

    def raises(fn, text=""):
        try:
            fn()
        except RuntimeError as e:
            return text in str(e)
        except Exception:
            return False
        return False

    # ---- load fixtures
    fixdir = os.path.join(HERE, "fixtures")
    FIX = {}
    for key, fname in FIXTURE_FILES.items():
        path = os.path.join(fixdir, fname)
        check("fixture present: " + fname, os.path.exists(path), path)
        with open(path, encoding="utf-8") as fh:
            FIX[key] = fh.read()

    # ---- fake network
    calls = []

    def route(url):
        base = url.split("?")[0]
        if base == SENEDD_URL:
            return "senedd_list"
        if base == NAO_URL:
            return "nao_list"
        if "xcdrecruit__Site_ExternalPositionDetails" in url:
            return "nao_job"
        if base == GLA_URL:
            return "gla_list"
        if base.startswith("https://www.london.gov.uk/"):
            return "gla_job"
        if url == WALES_URL:
            return "wales_list"
        if "/opp/" in url:
            return "wales_job"
        if "vacancies-details.aspx" in url:
            return "ni_job"
        if base == NICS_URL:
            return "ni_list"
        raise AssertionError("selftest: unexpected URL " + url)

    def fake_http(method, url, delay=0, *args, **kwargs):
        calls.append((url, delay))
        return SimpleNamespace(text=FIX[route(url)])

    real_http = feeds.http
    real_argv = sys.argv
    tmpdir = tempfile.mkdtemp(prefix="public_extra_test_")
    feeds.http = fake_http
    try:
        # ---- parsers
        def check_jobs(prefix, jobs, expected):
            check(prefix + ": %d job(s)" % len(expected), len(jobs) == len(expected), len(jobs))
            by_id = {j["id"]: j for j in jobs}
            for jid, title, loc, salary, closing in expected:
                j = by_id.get(jid)
                check(prefix + ": id " + jid, j is not None, sorted(by_id))
                check(prefix + ": title " + jid, j["title"] == title, j["title"])
                if jid in LOCATION_STARTS_WITH:
                    check(prefix + ": location starts " + loc, j["location"].startswith(loc), j["location"])
                else:
                    check(prefix + ": location " + jid, j["location"] == loc, j["location"])
                check(prefix + ": salary " + jid, j["salary"] == salary, j["salary"])
                check(prefix + ": closing " + jid, j["closing"] == closing, j["closing"])
                check(prefix + ": posted empty " + jid, j["posted"] == "", j["posted"])
            return by_id

        sen = check_jobs("senedd", parse_senedd(FIX["senedd_list"]), EXPECT_SENEDD)
        s1 = sen["150056"]
        check("senedd: apply_url", s1["apply_url"] == "https://jobs.senedd.wales/ApplyNow/u9dEP7qyiWo", s1["apply_url"])
        check("senedd: url", s1["url"] == "https://jobs.senedd.wales/#v-150056", s1["url"])
        check("senedd: job ref in raw", s1["raw"].get("job_ref") == "SC-045-26", s1["raw"])
        check("senedd: description text", "subject to security vetting" in s1["description"])
        check("senedd: description starts after the line", not s1["description"].startswith("Job Ref"))

        nao = check_jobs("nao list", parse_nao_list(FIX["nao_list"]), EXPECT_NAO)
        check("nao list: url",
              nao["aJmQ40000000Ax3KAE"]["url"] ==
              "https://nao.my.site.com/xcdrecruit__Site_ExternalPositionDetails?id=aJmQ40000000Ax3KAE")
        check("nao list: empty container gives no jobs", parse_nao_list('<div class="entry"><p>None</p></div>') == [])

        total, gl = parse_gla_list(FIX["gla_list"])
        check("gla list: total 9", total == 9, total)
        gla = check_jobs("gla list", gl, EXPECT_GLA)
        check("gla list: reference in raw",
              gla["audit-manager"]["raw"].get("reference_number") == "MOPAC- DARA", gla["audit-manager"]["raw"])
        check("gla list: absolute url",
              gla["audit-manager"]["url"] == "https://www.london.gov.uk/audit-manager",
              gla["audit-manager"]["url"])

        total, wl = parse_wales_list(FIX["wales_list"])
        check("wales list: total 12", total == 12, total)
        check_jobs("wales list", wl, EXPECT_WALES)

        ni = check_jobs("nics list", parse_nics_list(FIX["ni_list"]), EXPECT_NICS)
        for jid, company in EXPECT_NICS_COMPANY.items():
            check("nics list: company " + jid[:8], ni[jid].get("company") == company, ni[jid].get("company"))
            check("nics list: apply_url is job url " + jid[:8], ni[jid]["apply_url"] == ni[jid]["url"])
            check("nics list: title has no IRC prefix " + jid[:8], not ni[jid]["title"].startswith("IRC"))
        check("nics list: reference in raw", ni[EXPECT_NICS[0][0]]["raw"].get("reference") == "IRC330592",
              ni[EXPECT_NICS[0][0]]["raw"])

        # ---- missing container must raise
        check("senedd: missing container raises", raises(lambda: parse_senedd("<p>x</p>"), "vacancy-list"))
        check("nao list: missing container raises", raises(lambda: parse_nao_list("<p>x</p>"), "div.entry"))
        check("gla list: missing total raises", raises(lambda: parse_gla_list("<p>x</p>"), "Showing"))
        check("wales list: missing total raises", raises(lambda: parse_wales_list("<p>x</p>"), "results match"))
        check("nics list: missing blocks raises", raises(lambda: parse_nics_list("<p>x</p>"), "jobs-story"))

        # ---- job pages
        nj = parse_nao_job(FIX["nao_job"])
        check("nao job: closing", nj["closing"] == "2026-12-10", nj["closing"])
        check("nao job: salary empty", nj["salary"] == "", nj["salary"])
        check("nao job: location empty", nj["location"] == "", nj["location"])
        check("nao job: 'Build a career with purpose'", "Build a career with purpose" in nj["description"])
        check("nao job: 'Who Can Apply?'", "Who Can Apply?" in nj["description"])
        check("nao job: headings present", "Responsibilities" in nj["description"] and "Skills required" in nj["description"])

        gj = parse_gla_job(FIX["gla_job"])
        check("gla job: 'About the team'", "About the team" in gj["description"])
        check("gla job: no Disability Confident", "Disability Confident" not in gj["description"])
        check("gla job: apply_url",
              gj["apply_url"].startswith("https://london-gov.jobs2web.com/glaopdc/job/"), gj["apply_url"])

        wj = parse_wales_job(FIX["wales_job"])
        check("wales job: salary", wj["salary"] == "SEO £47,675 to £56,445", wj["salary"])
        check("wales job: location", wj["location"] == "Pan Wales", wj["location"])
        check("wales job: description text", "annual plan of audit engagements" in wj["description"])
        check("wales job: no contact point", "Contact point" not in wj["description"])
        check("wales job: no @", "@" not in wj["description"])
        check("wales job: no vacancy title / closing date",
              "Vacancy title" not in wj["description"] and "Closing date" not in wj["description"])

        nj2 = parse_nics_job(FIX["ni_job"])
        check("nics job: description text", "Further appointments may be made" in nj2["description"])
        check("nics job: no @", "@" not in nj2["description"])
        check("nics job: email replaced", "[email removed]" in nj2["description"], nj2["description"])

        # ---- readers
        ORG = {o["platform"]: o for o in ORGS}

        # Senedd
        del calls[:]
        k = Known()
        jobs = read_senedd(ORG["senedd"], 1, k)
        check("senedd reader: 2 jobs, 1 request", len(jobs) == 2 and len(calls) == 1, (len(jobs), len(calls)))
        check("senedd reader: each id tested once", k.tests == {"150056": 1, "149842": 1}, k.tests)
        check("senedd reader: new jobs keep description", all(j["description"] for j in jobs))
        k = Known({"150056"})
        jobs = {j["id"]: j for j in read_senedd(ORG["senedd"], 1, k)}
        check("senedd reader: known job has empty description",
              jobs["150056"]["description"] == "" and jobs["149842"]["description"] != "")
        check("senedd reader: known job still has list fields",
              jobs["150056"]["title"] == "Brand and Design Officer" and jobs["150056"]["closing"] == "2026-12-09")

        # NAO
        del calls[:]
        k = Known()
        jobs = read_nao(ORG["nao"], 1, k)
        check("nao reader: list + job page requested", len(calls) == 2, calls)
        check("nao reader: closing from job page", jobs[0]["closing"] == "2026-12-10", jobs[0]["closing"])
        check("nao reader: description filled", "Build a career with purpose" in jobs[0]["description"])
        check("nao reader: id tested once", k.tests == {"aJmQ40000000Ax3KAE": 1}, k.tests)
        del calls[:]
        jobs = read_nao(ORG["nao"], 1, Known({"aJmQ40000000Ax3KAE"}))
        check("nao reader: known job opens no page", len(calls) == 1 and jobs[0]["description"] == "", calls)

        # GLA and Wales: unchanged fixtures must raise
        del calls[:]
        check("gla reader: raises 'read 2 of 9' when total is larger",
              raises(lambda: read_gla(ORG["gla"], 1, Known()), "read 2 of 9"))
        check("gla reader: tried ?page=1 before giving up",
              any(u.endswith("?page=1") for u, _ in calls), calls)
        check("wales reader: raises 'read 2 of 12' when total is larger",
              raises(lambda: read_wales(ORG["wales"], 1, Known()), "read 2 of 12"))

        # change the totals in memory so they pass
        new_gla, n_sub = re.subn(r"(of\s*<strong>)9(</strong>)", r"\g<1>2\g<2>", FIX["gla_list"])
        check("selftest: GLA total changed in memory", n_sub == 1, n_sub)
        FIX["gla_list"] = new_gla
        new_wales = FIX["wales_list"].replace("12 results match", "2 results match")
        check("selftest: Wales total changed in memory", new_wales != FIX["wales_list"])
        FIX["wales_list"] = new_wales

        del calls[:]
        k = Known()
        jobs = read_gla(ORG["gla"], 1, k)
        check("gla reader: 2 jobs", len(jobs) == 2, len(jobs))
        check("gla reader: 1 list + 2 job pages", len(calls) == 3, calls)
        check("gla reader: ids tested once", sorted(k.tests.values()) == [1, 1], k.tests)
        check("gla reader: description filled", all("About the team" in j["description"] for j in jobs))
        check("gla reader: apply_url from job page",
              all(j["apply_url"].startswith("https://london-gov.jobs2web.com/glaopdc/job/") for j in jobs))
        del calls[:]
        jobs = read_gla(ORG["gla"], 1, Known({j["id"] for j in jobs}))
        check("gla reader: known jobs open no page", len(calls) == 1 and all(j["description"] == "" for j in jobs), calls)

        del calls[:]
        k = Known()
        jobs = read_wales(ORG["wales"], 1, k)
        check("wales reader: 2 jobs", len(jobs) == 2, len(jobs))
        check("wales reader: 1 list + 2 job pages", len(calls) == 3, calls)
        check("wales reader: waits at least 10 s when delay is 1", min(d for _, d in calls) >= 10, calls)
        check("wales reader: ids tested once", sorted(k.tests.values()) == [1, 1], k.tests)
        check("wales reader: salary and location from job page",
              all(j["salary"] == "SEO £47,675 to £56,445" and j["location"] == "Pan Wales" for j in jobs))
        check("wales reader: closing from list", {j["closing"] for j in jobs} == {"2026-11-30", "2026-12-01"})
        del calls[:]
        read_wales(ORG["wales"], 30, Known({"4338", "4365"}))
        check("wales reader: larger delay is kept", len(calls) == 1 and calls[0][1] == 30, calls)

        # NICS
        del calls[:]
        k = Known()
        jobs = read_nics(ORG["nics"], 1, k)
        check("nics reader: 1 list + 2 job pages", len(jobs) == 2 and len(calls) == 3, calls)
        check("nics reader: ids tested once", sorted(k.tests.values()) == [1, 1], k.tests)
        check("nics reader: description filled", all("Further appointments may be made" in j["description"] for j in jobs))
        del calls[:]
        jobs = read_nics(ORG["nics"], 1, Known({j["id"] for j in jobs}))
        check("nics reader: known jobs open no page", len(calls) == 1 and all(j["description"] == "" for j in jobs), calls)

        # ---- full runs through runner.run with a temporary database
        db1 = os.path.join(tmpdir, "one.sqlite")
        csv1 = os.path.join(tmpdir, "one.csv")
        sys.argv = ["public_extra.py", "--all", "--delay", "1"]
        code = runner.run(SOURCE, LABEL, ORGS, db1, csv1, custom=READERS)
        check("runner run 1: exit code 0", code == 0, code)
        rows = read_db_rows(db1)
        check("runner run 1: database has a table with id and description", rows is not None)
        check("runner run 1: 9 rows saved", len(rows) == 9, len(rows))
        before = dict(rows)
        check("runner run 1: every row has a description", all(before.values()))

        code = runner.run(SOURCE, LABEL, ORGS, db1, csv1, custom=READERS)
        check("runner run 2: exit code 0", code == 0, code)
        rows2 = read_db_rows(db1)
        check("runner run 2: no rows added", len(rows2) == 9, len(rows2))
        check("runner run 2: descriptions kept", dict(rows2) == before)

        db2 = os.path.join(tmpdir, "two.sqlite")
        csv2 = os.path.join(tmpdir, "two.csv")
        sys.argv = ["public_extra.py", "--all", "--delay", "1", "--limit", "1"]
        code = runner.run(SOURCE, LABEL, ORGS, db2, csv2, custom=READERS)
        check("runner --limit 1: exit code 0", code == 0, code)
        rows3 = read_db_rows(db2)
        check("runner --limit 1: one job saved", rows3 is not None and len(rows3) == 1,
              None if rows3 is None else len(rows3))
    except SystemExit:
        raise
    except Exception as exc:  # unexpected crash is also a failure
        print("FAIL  unexpected error: %s: %s" % (type(exc).__name__, exc))
        return 1
    finally:
        feeds.http = real_http
        sys.argv = real_argv
        shutil.rmtree(tmpdir, ignore_errors=True)

    print("SELFTEST PASSED (%d checks)" % state["n"])
    return 0


# --------------------------------------------------------------------------
def main():
    if "--selftest" in sys.argv[1:]:   # must come before runner.run
        return selftest()
    return runner.run(SOURCE, LABEL, ORGS, DB_FILE, CSV_FILE, custom=READERS)


if __name__ == "__main__":
    sys.exit(main())
