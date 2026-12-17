"""International and EU bodies: UN, World Bank, IMF, OECD, NATO, Council of Europe, OSCE, EBRD, EIB, ECB, EPSO, EU traineeships.

Collects EVERY vacancy each body lists, wherever it is (Brussels, Geneva, New York...): the location column says where.
One body per entry in BODIES below; each is read on its own, so one that fails is reported and the rest carry on.

How each is read:
  UN Careers           careers.un.org's own JSON search service (UN Secretariat, ~450 openings)
  UNDP                 Oracle Recruiting Cloud public job service (estm.fa.em2.oraclecloud.com, site CX_1)
  UNICEF               jobs.unicef.org result pages (HTML), one page per new job for the text
  World Bank Group     Cornerstone career site, read in a headless browser (the page's own search answers)
  IMF                  Workday feed (imf.wd5.myworkdayjobs.com/IMF)
  EBRD                 SuccessFactors career site (jobs.ebrd.com, HTML)
  Council of Europe, ECB   Avature career sites (HTML)
  OSCE                 vacancies.osce.org, read in a headless browser (the search page needs JavaScript)
  NATO                 Taleo career section, read in a headless browser
  EPSO (EU Careers)    the open-competition tables on selection.eu-careers.europa.eu + traineeship pages
  European Parliament  Schuman traineeships (ep-stages.gestmax.eu)
  EU Institute ...     (in policy_orgs: EUISS)
  OECD, EIB, Council of the EU   refuse plain requests: chrome_only (read with --chrome through your own Chrome, port 9235)

Run:   python intl_orgs.py              every body (except chrome_only), full run
       python intl_orgs.py --limit 5    test
       python intl_orgs.py --org IMF    one body
       python intl_orgs.py --chrome     also the chrome_only ones (open_chrome.command first)
Writes intl_orgs.sqlite (jobs + org_runs + job_order) and intl_orgs_jobs.csv. Exit 0 ok, 1 some failed, 2 all blocked.
"""
import html as htmllib
import json
import os
import re
import sys
from urllib.parse import urljoin

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "policy_orgs"))
import feeds   # noqa: E402
import runner  # noqa: E402
from feeds import J, http, text  # noqa: E402

SOURCE = "intl_orgs"
DB_FILE = os.path.join(HERE, "intl_orgs.sqlite")
CSV_FILE = os.path.join(HERE, "intl_orgs_jobs.csv")


# ------------------------------------------------------------------------------------------------ site readers
def un_careers(org, delay, known):
    out, page, total = [], 0, None
    while total is None or page * 100 < total:
        d = http("POST", "https://careers.un.org/api/public/opening/jo/list/filteredV2/en", delay,
                 json={"filterConfig": {"keyword": ""}, "pagination": {"page": page, "itemPerPage": 100, "sortBy": "startDate", "sortDirection": -1}}).json()["data"]
        total = d.get("count", 0)
        if not d.get("list"):
            break
        for p in d["list"]:
            ds = p.get("dutyStation") or []
            where = "; ".join(x.get("description", "").title() for x in ds if isinstance(x, dict)) if isinstance(ds, list) else str(ds)
            dept = (p.get("dept") or {}).get("name", "")
            level = (p.get("jl") or {}).get("name", "") or p.get("jobLevel", "")
            raw = {k: v for k, v in p.items() if k != "jobDescription"}
            j = J(p["jobId"], p.get("postingTitle") or p.get("jobTitle"), where, f"https://careers.un.org/jobSearchDescription/{p['jobId']}?language=en",
                  text(p.get("jobDescription")), p.get("startDate"), p.get("endDate"), raw=raw)
            j["company"] = f"United Nations - {dept}" if dept else "United Nations"
            j["title"] = j["title"] + (f" ({level})" if level and level not in j["title"] else "")
            out.append(j)
        page += 1
    return out


def oracle_ce(org, delay, known):
    host, site = org["slug"].split("|")
    base = f"https://{host}/hcmRestApi/resources/latest"
    out, offset, total = [], 0, None
    while total is None or offset < total:
        u = (f"{base}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
             f"&finder=findReqs;siteNumber={site},limit=25,offset={offset},sortBy=POSTING_DATES_DESC")
        item = http("GET", u, delay).json()["items"][0]
        total = item.get("TotalJobsCount", 0)
        reqs = item.get("requisitionList") or []
        if not reqs:
            break
        for r in reqs:
            jid = str(r["Id"])
            locs = [r.get("PrimaryLocation") or ""] + [s.get("Name", "") for s in r.get("secondaryLocations") or []]
            desc, closing = "", r.get("PostingEndDate") or ""
            if jid not in known:
                try:
                    det = http("GET", f'{base}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id="{jid}",siteNumber={site}', delay).json()["items"][0]
                    desc = "\n\n".join(text(det.get(k)) for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr", "CorporateDescriptionStr") if det.get(k))
                    closing = closing or det.get("ExternalPostedEndDate") or ""
                except Exception:
                    pass
            out.append(J(jid, r.get("Title"), "; ".join(filter(None, locs)), f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{jid}",
                         desc, r.get("PostedDate"), closing, raw=r))
        offset += 25
    return out


def unicef(org, delay, known):
    out, seen, page = [], set(), 1
    while page <= 200:
        h = http("GET", f"https://jobs.unicef.org/jobs/search?page={page}", delay).text
        cards = re.findall(r'(?s)<article class="col-12 job-search-results-card-col".*?</article>', h)
        fresh = 0
        for c in cards:
            m = re.search(r'<h2 class="card-title[^"]*">\s*<a [^>]*href="([^"]+)">([^<]+)</a>', c)
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            fresh += 1
            url, title = m.group(1), htmllib.unescape(m.group(2)).strip()
            f = lambda cls: text((re.search(rf'(?s)class="job-component-icon-and-text job-component-{cls}">.*?<span[^>]*>(.*?)</span>', c) or [None, ""])[1])
            jid = url.rstrip("/").rsplit("/", 1)[-1]
            closing = f("closing-at").replace("Closing at:", "").strip()
            desc = ""
            if jid not in known:
                try:
                    ph = http("GET", url, delay).text
                    m2 = re.search(r'(?s)<div class="[^"]*job-description[^"]*"[^>]*>(.*?)</div>\s*</div>', ph)
                    desc = text(m2.group(1)) if m2 else feeds._main_text(ph)[:20000]
                except Exception:
                    pass
            out.append(J(jid, title, f("location"), url, desc, "", closing,
                         raw={"category": f("category"), "employment_type": f("employment-type"), "level": f("dropdown-field-1"), "closing_text": closing}))
        if not cards or not fresh:
            break
        page += 1
    return out


def world_bank(org, delay, known):
    """Cornerstone site: the page asks its own search service for 25 jobs at a time; we read those answers."""
    from playwright.sync_api import sync_playwright
    out, seen, total = [], set(), None
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            pg = b.new_page()
            got = []
            pg.on("response", lambda r: got.append(r) if "rec-job-search/external/jobs" in r.url else None)
            page = 1
            while total is None or len(seen) < total:
                got.clear()
                feeds.pause(delay)
                pg.goto(f"https://worldbankgroup.csod.com/ux/ats/careersite/1/home?c=worldbankgroup&pg={page}", wait_until="domcontentloaded", timeout=60000)
                for _ in range(20):
                    pg.wait_for_timeout(500)
                    if got:
                        break
                pg.wait_for_timeout(1000)
                data = None
                for r in got:
                    try:
                        data = r.json().get("data")
                        break
                    except Exception:
                        continue
                if not data:
                    break
                total = data.get("totalCount", 0)
                fresh = 0
                for q in data.get("requisitions") or []:
                    jid = str(q["requisitionId"])
                    if jid in seen:
                        continue
                    seen.add(jid)
                    fresh += 1
                    where = "; ".join(", ".join(filter(None, [l.get("city"), l.get("country")])) for l in q.get("locations") or [])
                    out.append(J(jid, q.get("displayJobTitle"), where, f"https://worldbankgroup.csod.com/ux/ats/careersite/1/home/requisition/{jid}?c=worldbankgroup",
                                 text(q.get("externalDescription")), q.get("postingEffectiveDate"), q.get("postingExpirationDate"),
                                 raw={k: v for k, v in q.items() if k != "externalDescription"}))
                if not fresh:
                    break
                page += 1
        finally:
            b.close()
    for j in out:   # Cornerstone writes dates month-first (11/24/2026)
        for k in ("posted", "closing"):
            m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(j["raw"].get("postingEffectiveDate" if k == "posted" else "postingExpirationDate") or ""))
            j[k] = f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else ""
    return out


def avature(org, delay, known):
    base = org["slug"].rstrip("/")
    out, seen, offset = [], set(), 0
    while offset < 2000:
        h = http("GET", f"{base}/SearchJobs?jobRecordsPerPage=50&jobOffset={offset}", delay).text
        fresh = 0
        for m in re.finditer(r'href="(https?://[^"]+/JobDetail/([^/"?]+)/(\d+))[^"]*"[^>]*>([^<]*)', h):
            url, slug, jid, label = m.group(1), m.group(2), m.group(3), text(m.group(4))
            if jid in seen:
                continue
            seen.add(jid)
            fresh += 1
            title, desc, closing, loc = label or slug.replace("-", " "), "", "", org.get("location", "")
            if jid not in known:
                try:
                    ph = http("GET", url, delay).text
                    h1 = re.search(r"(?is)<h2[^>]*class=\"[^\"]*banner__text__title[^\"]*\"[^>]*>(.*?)</h2>|<h1[^>]*>(.*?)</h1>", ph)
                    if h1:
                        title = text(h1.group(1) or h1.group(2)) or title
                    desc = feeds._main_text(ph)[:30000]
                    closing = feeds._closing_from_text(desc)
                except Exception:
                    pass
            out.append(J(jid, title, loc, url, desc, "", closing, raw={"url": url, "link_text": label}))
        if not fresh:
            break
        offset += 50
    return out


def _render_pages(start_url, next_selector, link_re, delay, max_pages=40):
    """Open start_url headless, collect links matching link_re on each page, click next_selector until it is gone."""
    from playwright.sync_api import sync_playwright
    links = {}
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            pg = b.new_page(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36 PersonalJobFinder/1.0")
            pg.goto(start_url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(5000)
            for _ in range(max_pages):
                before = len(links)
                for m in re.finditer(link_re, pg.content()):
                    links.setdefault(htmllib.unescape(m.group(1)), text(m.group(2)) if m.lastindex and m.lastindex >= 2 else "")
                nxt = pg.locator(next_selector)
                if not nxt.count() or len(links) == before:
                    break
                try:
                    feeds.pause(delay)
                    nxt.first.click(timeout=5000)
                    pg.wait_for_timeout(3000)
                except Exception:
                    break
        finally:
            b.close()
    return links


def osce(org, delay, known):
    links = _render_pages("https://vacancies.osce.org/jobs/search/", "a[rel=next], li.next a, a.next",
                          r'href="(https://vacancies\.osce\.org/jobs/[a-z0-9\-]+-\d+)"[^>]*>\s*([^<]{3,200})<', delay)
    out = []
    for url, label in links.items():
        jid = url.rsplit("-", 1)[-1]
        title, desc, closing, loc, raw = label, "", "", "", {"url": url}
        if jid not in known:
            try:
                ph = http("GET", url, delay).text
                jp = feeds._ld_jobposting(ph)
                if jp:
                    raw["job_posting"] = jp
                    title, desc = jp.get("title") or title, text(jp.get("description"))
                    closing = jp.get("validThrough", "")
                    a = ((jp.get("jobLocation") or {}) if isinstance(jp.get("jobLocation"), dict) else {}).get("address") or {}
                    loc = ", ".join(filter(None, [a.get("addressLocality"), a.get("addressCountry") if isinstance(a.get("addressCountry"), str) else ""])) if isinstance(a, dict) else ""
                else:
                    desc = feeds._main_text(ph)[:30000]
                    closing = feeds._closing_from_text(desc)
            except Exception:
                pass
        out.append(J(jid, title, loc, url, desc, raw.get("job_posting", {}).get("datePosted", ""), closing, raw=raw))
    return out


def nato(org, delay, known):
    links = _render_pages("https://nato.taleo.net/careersection/2/jobsearch.ftl?lang=en", "a#next, a[title='Go to the next page']",
                          r'href="([^"]*jobdetail\.ftl\?job=[A-Za-z0-9\-_]+[^"]*)"[^>]*>([^<]{3,200})<', delay)
    out = []
    for url, label in links.items():
        url = urljoin("https://nato.taleo.net/careersection/2/", url)
        jid = re.search(r"job=([A-Za-z0-9\-_]+)", url).group(1)
        out.append(J(jid, label, "", url, raw={"url": url}))
    return out


def epso(org, delay, known):
    out = []
    for path in ("/en/open-competition-permanent-staff", "/en/contract-staff-selection-procedures-always-open-registration"):
        h = http("GET", "https://selection.eu-careers.europa.eu" + path, delay).text
        for row in re.findall(r'(?s)<tr class="job-row">(.*?)</tr>', h):
            m = re.search(r'<a href="([^"]+)">([^<]+)</a>', row)
            if not m:
                continue
            cell = lambda name: text((re.search(rf'(?s)views-field-field-epso-{name}"[^>]*>(.*?)</td>', row) or [None, ""])[1])
            dl = re.search(r'datetime="([^"]+)"', row)
            title = htmllib.unescape(m.group(2)).strip()
            grade = cell("grade")
            url = urljoin("https://selection.eu-careers.europa.eu", m.group(1))
            jid = re.sub(r"[^a-z0-9]+", "-", (title + " " + grade).lower()).strip("-")
            out.append(J(jid, f"{title} ({grade})" if grade else title, cell("location"), url, "", "", dl.group(1) if dl else "",
                         raw={"page": path, "grade": grade, "deadline_text": cell("deadline")}))
    for path, title in (("/en/blue-book-traineeships", "Blue Book traineeship (European Commission and other EU bodies)"),
                        ("/en/traineeships-general-secretariat-council", "Traineeship at the General Secretariat of the Council of the EU"),
                        ("/en/traineeships-members-european-parliament-meps", "Traineeship with a Member of the European Parliament")):
        try:
            h = http("GET", "https://selection.eu-careers.europa.eu" + path, delay).text
        except Exception:
            continue
        t = feeds._main_text(h)
        out.append(J("programme-" + path.strip("/").split("/")[-1], title, "Brussels / Luxembourg / EU", "https://selection.eu-careers.europa.eu" + path,
                     t[:20000], "", feeds._closing_from_text(t), raw={"page": path, "kind": "traineeship programme page"}))
    return out


def gestmax(org, delay, known):
    base = org["slug"].rstrip("/")
    h = http("GET", base + "/search", delay).text
    out = []
    for m in re.finditer(r'href="((?:https?://[^"]+)?/\d+/\d+/[^"]+)"[^>]*>\s*([^<]{3,200})<', h):
        url = urljoin(base, m.group(1))
        jid = re.search(r"/(\d+)/\d+/", url).group(1)
        out.append(J(jid, text(m.group(2)), org.get("location", ""), url, raw={"url": url}))
    return out


CUSTOM = {"un_careers": un_careers, "oracle_ce": oracle_ce, "unicef": unicef, "world_bank": world_bank, "avature": avature,
          "osce": osce, "nato": nato, "epso": epso, "gestmax": gestmax}


def O(name, platform, slug, **kw):
    return {"name": name, "platform": platform, "slug": slug, **kw}


BODIES = [
    O("United Nations (UN Careers)", "un_careers", "careers.un.org"),
    O("UNDP", "oracle_ce", "estm.fa.em2.oraclecloud.com|CX_1"),
    O("UNICEF", "unicef", "jobs.unicef.org"),
    O("World Bank Group", "world_bank", "worldbankgroup.csod.com"),
    O("IMF", "workday", "imf/wd5/IMF"),
    O("EBRD", "sfrmk", "jobs.ebrd.com"),
    O("Council of Europe", "avature", "https://talents.coe.int/en_GB/careersmarketplace", location="Strasbourg"),
    O("European Central Bank", "avature", "https://talent.ecb.europa.eu/careers", location="Frankfurt am Main"),
    O("OSCE", "osce", "vacancies.osce.org"),
    O("NATO", "nato", "nato.taleo.net"),
    O("EPSO (EU Careers)", "epso", "selection.eu-careers.europa.eu"),
    O("European Parliament (Schuman traineeships)", "gestmax", "https://ep-stages.gestmax.eu", location="Brussels / Luxembourg / Strasbourg"),
    O("European Parliament (temporary and contract staff)", "gestmax", "https://apply4ep.gestmax.eu", location="Brussels / Luxembourg / Strasbourg"),
    O("OECD", "page", "https://www.oecd.org/en/careers.html", chrome_only=True, location="Paris"),
    O("European Investment Bank", "page", "https://www.eib.org/en/about/careers/index.htm", chrome_only=True, location="Luxembourg"),
    O("Council of the EU (General Secretariat)", "page", "https://www.consilium.europa.eu/en/general-secretariat/jobs/", chrome_only=True, location="Brussels"),
]

if __name__ == "__main__":
    sys.exit(runner.run(SOURCE, "International bodies", BODIES, DB_FILE, CSV_FILE, custom=CUSTOM))
