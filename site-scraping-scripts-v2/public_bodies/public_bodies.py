"""Public bodies, regulators and devolved/parliamentary employers NOT on Civil Service Jobs - one connector, many
employers. Built 25 Nov 2026.

Each employer is one line in employers.json: name, platform and the platform's settings. Every employer is read on
its own: one failing (blocked, layout changed) is reported and the rest carry on.

Platforms (each uses the platform's own public job list, no login):
  workday      POST https://<tenant>.<wd>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs  (20 per call) and, for new
               jobs only, GET .../<externalPath> for the description, posted date and locations.
  eightfold    GET https://<host>/api/pcsx/search?domain=<domain>&start=N  (10 per call), and
               /api/pcsx/position_details?position_id=<id>&domain=<domain> for new jobs.
  sf_sitemap   SAP SuccessFactors career site: GET https://<host>/sitemap.xml lists every job page; new job pages are
               read for title, requisition id, closing date, location and description.
  tribepad     GET https://<host>/jobs/vacancies?page=N (cards), job page for new jobs.
  webitrent    MHR iTrent e-recruitment: the "all vacancies" page (one page), job page for new jobs.

job_id = "<employer key>:<the platform's id>", company = the employer's name from employers.json.
The live list (job_order) holds the jobs seen in this run for every employer that was read without errors, plus the
previous live jobs of employers that failed this time (so one failure never hides an employer's jobs).

Usage:
  python public_bodies.py                     # every employer in employers.json
  python public_bodies.py --only fca,ofcom    # some employers
  python public_bodies.py --limit 5           # test: 5 jobs in total
  python public_bodies.py --list              # show the employers and platforms
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "public_bodies", "Public bodies"
HERE = Path(__file__).resolve().parent
CONFIG = HERE / "employers.json"
MIN_DELAY = 1.0
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def scrub(text):
    return EMAIL_RE.sub("[email removed]", text) if text and text != g.UNK else text


class Stop(Exception):
    pass


# ----------------------------------------------------------------------------------------------- platforms
def workday(http, emp, run, want):
    t, wd, site = emp["tenant"], emp["wd"], emp["site"]
    host = f"https://{t}.{wd}.myworkdayjobs.com"
    base = f"{host}/wday/cxs/{t}/{site}"
    offset, total, out = 0, None, []
    while total is None or offset < total:
        d = http.get(base + "/jobs", method="POST", json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""},
                     headers={"Content-Type": "application/json", "Accept": "application/json"}).json()
        if total is None:
            total = d.get("total") or 0
        posts = d.get("jobPostings") or []
        if not posts:
            break
        for p in posts:
            jid = (p.get("bulletFields") or [p["externalPath"].rsplit("_", 1)[-1]])[-1]
            url = f"{host}/en-GB/{site}{p['externalPath']}"
            job = {"job_id": jid, "title": p.get("title"), "location": p.get("locationsText"), "job_url": url,
                   "apply_url": url, "raw_record": {"list": p}}
            if want(jid):
                info = http.get(base + p["externalPath"], headers={"Accept": "application/json"}).json().get("jobPostingInfo") or {}
                locs = [info.get("location")] + [x for x in (info.get("additionalLocations") or []) if isinstance(x, str)]
                job.update(description=g.html_to_text(info.get("jobDescription"), 20000),
                           posted_date=g.iso(info.get("startDate")), closing_date=g.iso(info.get("endDate")),
                           location="; ".join(x for x in locs if x) or p.get("locationsText"),
                           job_url=info.get("externalUrl") or url, apply_url=info.get("externalUrl") or url)
                job["raw_record"]["detail"] = {k: info.get(k) for k in ("timeType", "jobReqId", "startDate", "endDate",
                                                                         "country", "remoteType")}
            out.append(job)
        offset += 20
    return total, out


def eightfold(http, emp, run, want):
    host, dom = emp["host"], emp["domain"]
    start, total, out = 0, None, []
    while total is None or start < total:
        d = http.get(f"https://{host}/api/pcsx/search", params={"domain": dom, "start": start, "sort_by": "timestamp"}).json()["data"]
        if total is None:
            total = d.get("count") or 0
        pos = d.get("positions") or []
        if not pos:
            break
        for p in pos:
            jid = str(p.get("displayJobId") or p["id"])
            url = f"https://{host}{p.get('positionUrl') or ''}"
            posted = datetime.fromtimestamp(p["postedTs"], timezone.utc).date().isoformat() if p.get("postedTs") else g.UNK
            job = {"job_id": jid, "title": p.get("name"), "location": "; ".join(p.get("locations") or []),
                   "posted_date": posted, "job_url": url, "apply_url": url, "raw_record": {"list": p}}
            if want(jid):
                det = http.get(f"https://{host}/api/pcsx/position_details",
                               params={"position_id": p["id"], "domain": dom, "hl": "en"}).json().get("data") or {}
                job["description"] = g.html_to_text(det.get("jobDescription"), 20000)
                if det.get("publicUrl"):
                    job["job_url"] = det["publicUrl"]
            out.append(job)
        start += len(pos)
    return total, out


def sf_sitemap(http, emp, run, want):
    host = emp["host"]
    xml = http.get(f"https://{host}/sitemap.xml").text
    locs = re.findall(r"<loc>([^<]+)</loc>", xml)
    out = []
    for loc in locs:
        m = re.search(r"/(\d+)/?$", loc)
        if not m:
            continue
        jid = m.group(1)
        url = f"https://{host}/job/x/{jid}/"          # the site redirects an id-only path to the job page
        slug = loc.replace("&amp;", "&").rstrip("/").split("/")[-2]
        job = {"job_id": jid, "title": slug.replace("-", " "), "job_url": url, "apply_url": url, "raw_record": {"sitemap": loc}}
        if want(jid):
            r = http.get(url)
            h = r.text
            job["job_url"] = job["apply_url"] = r.url
            t = re.search(r'itemprop="title"[^>]*>(.*?)</', h, re.S)
            if t:
                job["title"] = g.txt(t.group(1))
            k = h.find('itemprop="description"')
            if k >= 0:
                seg = h[h.find(">", k) + 1:]
                e = seg.find('</span>')      # the description is one <span itemprop="description"> block
                job["description"] = scrub(g.html_to_text(seg[:e if e > 0 else 30000], 20000))
            flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", h))
            c = re.search(r"Closing Date: \|[ |]*([^|]+)", flat)
            if c:
                job["closing_date"] = g.iso(c.group(1).strip())
                job["raw_record"]["closing_text"] = c.group(1).strip()
            lo = re.search(r"Job Closing Date: \|[ |]*[^|]+\|[ |]*([^|]+)", flat)
            if lo:
                job["location"] = lo.group(1).strip()
        out.append(job)
    return len(out), out


def tribepad(http, emp, run, want):
    host = emp["host"]
    out, page, seen = [], 1, set()
    while page < 50:
        h = http.get(f"https://{host}/jobs/vacancies", params={"page": page}).text
        ids = [m for m in re.findall(r'href="[^"]*/jobs/vacancy/[^"]*?(\d+)/description/?"', h) if m not in seen]
        if not ids:
            break
        for jid in dict.fromkeys(ids):
            seen.add(jid)
            m = re.search(r'href="([^"]*/jobs/vacancy/[^"]*?' + jid + r'/description/?)"[^>]*>(.*?)</a>', h, re.S)
            url = urljoin(f"https://{host}/", m.group(1)) if m else f"https://{host}/jobs/vacancy/{jid}/description/"
            job = {"job_id": jid, "title": g.txt(m.group(2)) if m else g.UNK, "job_url": url, "apply_url": url,
                   "raw_record": {}}
            if want(jid):
                d = http.get(url).text
                t = re.search(r"<h1[^>]*>(.*?)</h1>", d, re.S)
                if t and g.txt(t.group(1)) != g.UNK:
                    job["title"] = g.txt(t.group(1))
                flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", d))
                for key, field in (("Location", "location"), ("Salary", "salary"), ("Closing date", "closing_date"),
                                   ("Closing Date", "closing_date")):
                    v = re.search(key + r":? \|[ |]*([^|]{1,120})", flat)
                    if v and not job.get(field):
                        job[field] = g.iso(v.group(1)) if field == "closing_date" else v.group(1).strip()
                body = re.search(r'(?is)<div[^>]+class="[^"]*(?:description|vacancy-content|job-description)[^"]*"[^>]*>(.*)', d)
                if body:
                    job["description"] = scrub(g.html_to_text(re.sub(r"(?is)<script.*?</script>|<footer.*", "", body.group(1)), 20000))
            out.append(job)
        page += 1
    return len(out), out


def webitrent(http, emp, run, want):
    """MHR iTrent: every vacancy is on the one 'search all' page, with its advert text, so no job pages are opened."""
    url = emp["list_url"]
    h = http.get(url).text
    base = url.split("/wrd/run/")[0] + "/wrd/run/"
    wvid = re.search(r"WVID=([0-9A-Za-z]+)", url)
    blocks = re.split(r'<td role="listitem"', h)[1:]
    out = []
    for blk in blocks:
        m = re.search(r'class="job-result-title"[^>]*href="[^"]*VACANCY_ID%3d([0-9A-Za-z]+)[^"]*"[^>]*>(.*?)</a>', blk, re.S)
        if not m or any(j["job_id"] == m.group(1) for j in out):
            continue
        jid = m.group(1)
        job_url = f"{base}ETREC179GF.open?VACANCY_ID={jid}&WVID={wvid.group(1) if wvid else ''}&LANG=USA"
        flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", blk))
        job = {"job_id": jid, "title": g.txt(m.group(2)), "job_url": job_url, "apply_url": job_url, "raw_record": {}}
        for key, field in (("Location", "location"), ("Salary", "salary"), ("Closing Date", "closing_date"),
                           ("Closing date", "closing_date")):
            v = re.search(key + r"\s*:?\s*\|[ |:]*([^|:][^|]{0,119})", flat)
            if v and not job.get(field):
                job[field] = g.iso(v.group(1)) if field == "closing_date" else v.group(1).strip()
        job["description"] = scrub(g.html_to_text(blk[m.end():], 20000))
        out.append(job)
    return len(out), out


def oracle(http, emp, run, want):
    """Oracle Recruiting Cloud (Candidate Experience): public REST list, 25 per call; details for new jobs."""
    host, site = emp["host"], emp["site"]
    api = f"https://{host}/hcmRestApi/resources/latest"
    offset, total, out = 0, None, []
    while total is None or offset < total:
        q = (f"{api}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
             f"&finder=findReqs;siteNumber={site},limit=25,offset={offset},sortBy=POSTING_DATES_DESC")
        item = (http.get(q, headers={"Accept": "application/json"}).json().get("items") or [{}])[0]
        if total is None:
            total = item.get("TotalJobsCount") or 0
        reqs = item.get("requisitionList") or []
        if not reqs:
            break
        for r in reqs:
            jid = str(r["Id"])
            url = f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{jid}"
            locs = [r.get("PrimaryLocation")] + [x.get("Name") for x in (r.get("secondaryLocations") or []) if isinstance(x, dict)]
            job = {"job_id": jid, "title": r.get("Title"), "location": "; ".join(x for x in locs if x),
                   "posted_date": g.iso(r.get("PostedDate")), "closing_date": g.iso(r.get("PostingEndDate")),
                   "description": g.html_to_text(r.get("ShortDescriptionStr"), 20000), "job_url": url, "apply_url": url,
                   "raw_record": {"list": {k: r.get(k) for k in ("Id", "Title", "PostedDate", "PostingEndDate",
                                                                 "PrimaryLocation", "PrimaryLocationCountry", "JobFamily",
                                                                 "ContractType", "WorkplaceType")}}}
            if want(jid):
                dq = (f"{api}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                      f'&finder=ById;Id="{jid}",siteNumber={site}')
                d = (http.get(dq, headers={"Accept": "application/json"}).json().get("items") or [{}])[0]
                parts = [d.get(k) for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr",
                                            "ExternalQualificationsStr", "CorporateDescriptionStr")]
                text = g.html_to_text("<p>".join(x for x in parts if x), 20000)
                if text != g.UNK:
                    job["description"] = scrub(text)
            out.append(job)
        offset += 25
    return total, out


PLATFORMS = {"workday": workday, "eightfold": eightfold, "sf_sitemap": sf_sitemap, "tribepad": tribepad,
             "webitrent": webitrent, "oracle": oracle}


def main():
    p = g.base_args("Public bodies connector (one script, many employers)", MIN_DELAY)
    p.add_argument("--only", default="", help="comma-separated employer keys from employers.json")
    p.add_argument("--list", action="store_true", help="show the employers and stop")
    a = p.parse_args()
    emps = [e for e in json.loads(CONFIG.read_text(encoding="utf-8"))["employers"] if e.get("enabled", True)]
    if a.list:
        for e in emps:
            print(f"{e['key']:<22} {e['platform']:<11} {e['name']}")
        return
    if a.only:
        keys = {k.strip() for k in a.only.split(",")}
        emps = [e for e in emps if e["key"] in keys]
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "public_bodies.sqlite", "public_bodies_jobs.csv", a)
    run.conn.execute("CREATE TABLE IF NOT EXISTS employer_runs (key TEXT, name TEXT, platform TEXT, day TEXT, "
                     "site_total INTEGER, listed INTEGER, new INTEGER, status TEXT)")
    blocked_any, failed_emps, grand = False, [], 0
    for e in emps:
        if a.limit and run.n >= a.limit:
            break
        key, name = e["key"], e["name"]
        new_before = run.new

        budget = {"left": (a.limit - run.n) if a.limit else None}

        def want(pid, key=key, budget=budget):
            """True = open this job's detail page (new job, or --force). A --limit test opens no more than the limit."""
            jid = f"{key}:{pid}"
            if not (a.force or not run.known(jid)):
                return False
            if budget["left"] is not None:
                if budget["left"] <= 0:
                    return False
                budget["left"] -= 1
            return True

        print(f"--- {name} ({e['platform']})", flush=True)
        try:
            total, jobs = PLATFORMS[e["platform"]](http, e, run, want)
        except g.Blocked as ex:
            print(f"  BLOCKED: {ex}", flush=True)
            blocked_any = True
            failed_emps.append(key)
            run.conn.execute("INSERT INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                             (key, name, e["platform"], datetime.now().date().isoformat(), None, 0, 0, f"blocked: {ex}"))
            continue
        except Exception as ex:  # one employer never stops the others
            run.fail(name, f"{type(ex).__name__}: {ex}")
            failed_emps.append(key)
            run.conn.execute("INSERT INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                             (key, name, e["platform"], datetime.now().date().isoformat(), None, 0, 0, f"error: {ex}"))
            continue
        grand += total or 0
        print(f"  {name}: {total} jobs listed by the site", flush=True)
        for j in jobs:
            jid = f"{key}:{j['job_id']}"
            run.listed(jid)
            if run.known(jid) and not a.force:
                run.skip(g.txt(j.get("title")), name, of=total)
                continue
            j = dict(j, job_id=jid, company=name, title=g.txt(j.get("title")), location=g.txt(j.get("location")),
                     salary=g.txt(j.get("salary")))
            j["raw_record"] = dict(j.get("raw_record") or {}, employer=key, platform=e["platform"])
            run.save(j, of=total)
            if a.limit and run.n >= a.limit:
                break
        run.conn.execute("INSERT INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                         (key, name, e["platform"], datetime.now().date().isoformat(), total, len(jobs),
                          run.new - new_before, "ok"))
        run.conn.commit()
    run.total(grand)
    complete = not a.limit and not a.only
    if complete and failed_emps:
        # keep the previous live jobs of the employers that failed this time
        for (jid,) in run.conn.execute("SELECT job_id FROM job_order").fetchall():
            if jid.split(":", 1)[0] in failed_emps:
                run.listed(jid)
    note = f"Employers that failed this run: {', '.join(failed_emps)}" if failed_emps else ""
    code = run.finish(complete, blocked=False, note=note)
    sys.exit(code if not (blocked_any and code == 0) else 1)


if __name__ == "__main__":
    main()
