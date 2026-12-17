"""Jobs Go Public (jobsgopublic.com; councils, housing, charities, schools, NHS) - bulk list connector. Built 25 Nov 2026.

A new copy next to the Arena script jobsgopublic.py (left unchanged). Same database (jobsgopublic.sqlite, source
'jobsgopublic', job_id = the number at the end of the job URL), so jobs stored by either script are shared.

Why a copy: jobsgopublic.py parses the HTML cards with a 2 s minimum delay and its list mode was never run in full.
This one reads the page's embedded Next.js data (__NEXT_DATA__ -> props.pageProps.data.jobs): the site's own count
(result_count), and 10 jobs per page with organisation, location, salary range, published and expiry dates, field,
remote option and whether you apply on the site or externally (applicationWorkflow).
Pages: https://www.jobsgopublic.com/jobs?page=N (N = 1, 2, ...; page size is fixed at 10 by the site).
~10,400 jobs = ~1,045 requests at ~1.8 s each + delay: about 45-50 minutes for the whole list.

Descriptions (optional, --details): the job page's JobPosting JSON-LD, 1 request per job (10,000+ jobs = ~6 hours).

Usage:  python jobsgopublic_full.py [--limit 5] [--pages 3] [--start-page 1] [--details] [--details-only] [--delay 1]
Resumable: --start-page N continues a list run (the live list is only saved by a run that read every page).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "jobsgopublic", "Jobs Go Public"
HERE = Path(__file__).resolve().parent
BASE = "https://www.jobsgopublic.com"
MIN_DELAY = 1.0
ND_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
LD_RE = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)


def page_jobs(html):
    m = ND_RE.search(html)
    if not m:
        raise ValueError("no __NEXT_DATA__ on the page (layout changed or blocked)")
    d = json.loads(m.group(1))["props"]["pageProps"]["data"]["jobs"]
    return d.get("result_count"), d.get("pages") or []


def salary(j):
    s = j.get("salaryRangeFree") or {}
    lo, hi = s.get("minSalary"), s.get("maxSalary")
    try:
        lo, hi = float(lo or 0), float(hi or 0)
    except ValueError:
        lo = hi = 0
    text = g.common.money(lo, hi)
    if text and s.get("salaryUnit") and s["salaryUnit"] != "YEAR":
        text += f" per {s['salaryUnit'].lower()}"
    if not text and j.get("salaryRange"):
        text = ", ".join(str(x.get("label", x)) if isinstance(x, dict) else str(x) for x in j["salaryRange"])
    return text or g.UNK


def to_job(j):
    path = (j.get("url") or {}).get("path") or j.get("urlNoPrefix") or ""
    org = j.get("organization") or (j.get("organizationProfile") or {}).get("name")
    return {
        "job_id": str(j["id"]), "title": g.txt(j.get("title")), "company": g.txt(org),
        "location": g.txt(j.get("location_full") or ", ".join(j.get("address") or [])),
        "salary": salary(j), "description": g.UNK,
        "posted_date": g.iso(j.get("published")), "closing_date": g.iso(j.get("expiration")),
        "job_url": BASE + path if path else g.UNK,
        "apply_url": j.get("linkUrl") or g.UNK,
        "raw_record": {"list": {k: j.get(k) for k in ("id", "occupationalField", "remoteOptions", "applicationWorkflow",
                                                       "address", "location_full", "salaryRangeFree", "linkUrl",
                                                       "published", "expiration", "isFeatured", "isTopJob")},
                       "details": False},
    }


def details(http, url):
    h = http.get(url).text
    for block in LD_RE.findall(h):
        try:
            d = json.loads(block)
        except ValueError:
            continue
        for item in (d if isinstance(d, list) else d.get("@graph", [d])):
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return g.html_to_text(g.common.html.unescape(item.get("description") or ""), limit=20000)
    return g.UNK


def main():
    p = g.base_args("Jobs Go Public bulk connector", MIN_DELAY)
    p.add_argument("--pages", type=int, default=0)
    p.add_argument("--start-page", type=int, default=1)
    p.add_argument("--details", action="store_true")
    p.add_argument("--details-only", action="store_true")
    a = p.parse_args()
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "jobsgopublic.sqlite", "jobsgopublic_jobs.csv", a)
    blocked = complete = False
    try:
        if not a.details_only:
            page, empty, read = a.start_page, 0, 0
            while True:
                url = BASE + "/jobs" + ("" if page == 1 else f"?page={page}")
                try:
                    total, items = page_jobs(http.get(url).text)
                except g.Blocked:
                    raise
                except Exception as e:
                    run.fail(f"page {page}", e)
                    if run.failed > 10:
                        break
                    page += 1
                    continue
                read += 1
                if run.site_total is None and total:
                    run.total(total)
                fresh = [j for j in items if str(j["id"]) not in run.order]
                if not items:
                    empty += 1
                    if empty >= 2:
                        break
                for j in fresh:
                    job = to_job(j)
                    run.listed(job["job_id"])
                    if run.known(job["job_id"]) and not a.force:
                        run.conn.execute("UPDATE jobs SET closing_date=? WHERE source=? AND job_id=?",
                                         (job["closing_date"], SOURCE, job["job_id"]))
                        run.skip(job["title"], job["company"])
                    else:
                        run.save(job)
                    if a.limit and run.n >= a.limit:
                        break
                run.conn.commit()
                if a.limit and run.n >= a.limit:
                    break
                if a.pages and read >= a.pages:
                    break
                if run.site_total and page * 10 >= run.site_total + 20:
                    break
                page += 1
            complete = (a.start_page == 1 and not a.limit and not a.pages and run.site_total
                        and len(set(run.order)) >= 0.95 * run.site_total)
        if a.details or a.details_only:
            todo = run.conn.execute("SELECT job_id, job_url, title, company, raw_record FROM jobs WHERE source=? "
                                    "AND (description IS NULL OR description='_unknown_') ORDER BY rowid DESC", (SOURCE,)).fetchall()
            if a.limit and a.details_only:
                todo = todo[:a.limit]
            print(f"Job pages to read: {len(todo)}", flush=True)
            for i, (jid, url, title, company, raw) in enumerate(todo, 1):
                if not url or url == g.UNK:
                    continue
                try:
                    desc = details(http, url)
                except g.Blocked:
                    raise
                except Exception as e:
                    run.fail(jid, e)
                    continue
                run.conn.execute("UPDATE jobs SET description=? WHERE source=? AND job_id=?", (desc, SOURCE, jid))
                run.conn.commit()
                print(f"[{i}/{len(todo)}] details {title} | {company}", flush=True)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    sys.exit(run.finish(bool(complete) and not blocked, blocked))


if __name__ == "__main__":
    main()
