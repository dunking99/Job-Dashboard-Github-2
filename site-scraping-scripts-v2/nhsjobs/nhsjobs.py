"""NHS Jobs (jobs.nhs.uk: NHS England and NHS Wales employers) connector. Built 25 Nov 2026.

Bulk route (found 25 Nov 2026, no login):  GET https://www.jobs.nhs.uk/api/v1/search_xml?limit=100&page=N
  -> XML <nhsJobs> with <totalResults>, <totalPages> and up to 100 <vacancyDetails> per page
     (id, reference, title, 150-character description teaser, employer, type, salary, closeDate, postDate, url, locations).
  limit above 100 is capped at 100. The whole list (~12,000 jobs) is ~120 requests: about 2-3 minutes.

Full descriptions (optional, --details): each advert page https://www.jobs.nhs.uk/candidate/jobadvert/<reference>
  is read for the text from "Job summary" to the employer contact block (contact names / emails are NOT stored), and
  the Apply button's link (NHS Jobs' own form, or the employer's own site / Trac). ~1 request per job, resumable:
  only jobs without a full description are opened.

Usage:
  python nhsjobs.py                  # whole list: new jobs saved, stored jobs get their closing date/salary updated
  python nhsjobs.py --limit 5        # test
  python nhsjobs.py --details        # list, then open advert pages still missing a full description
  python nhsjobs.py --details-only --limit 200
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "nhsjobs", "NHS Jobs"
HERE = Path(__file__).resolve().parent
API = "https://www.jobs.nhs.uk/api/v1/search_xml"
ADVERT = "https://www.jobs.nhs.uk/candidate/jobadvert/{}"
MIN_DELAY = 0.5
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def parse_page(xml_text):
    root = ET.fromstring(xml_text)
    total = int(root.findtext("totalResults") or 0)
    pages = int(root.findtext("totalPages") or 0)
    items = []
    for v in root.findall("vacancyDetails"):
        d = {c.tag: (c.text or "").strip() for c in v if c.tag != "locations"}
        d["locations"] = [(x.text or "").strip() for x in v.findall("locations/location") if (x.text or "").strip()]
        items.append(d)
    return total, pages, items


def to_job(d):
    ref = d.get("reference") or d.get("id")
    salary = d.get("salary") or ""
    if d.get("type"):
        pass
    return {
        "job_id": ref, "title": g.txt(d.get("title")), "company": g.txt(d.get("employer")),
        "location": "; ".join(d["locations"]) or g.UNK, "salary": g.txt(salary),
        "description": g.txt(d.get("description")), "posted_date": g.iso(d.get("postDate")),
        "closing_date": g.iso(d.get("closeDate")),
        "job_url": ADVERT.format(ref), "apply_url": g.UNK,
        "raw_record": {"api": d, "details": False},
    }


def advert_details(http, ref):
    """Advert page -> (description, apply_url, apply_kind). Contact names/emails are cut off."""
    r = http.get(ADVERT.format(ref))
    h = r.text
    if "no longer active" in h or "This job is now closed" in h or "advert has closed" in h.lower():
        return None, None, "closed"
    m = re.search(r'id="apply[-a-z]*"[^>]*href="([^"]+)"', h) or re.search(r'href="([^"]+)"[^>]*id="apply[-a-z]*"', h)
    href = m.group(1).replace("&amp;", "&") if m else ""
    if href.startswith("/"):
        href = "https://www.jobs.nhs.uk" + href
    kind = ("NHS Jobs form" if "/candidate/application/" in href else
            "employer's own system (ats-direct-apply)" if "ats-direct-apply" in href else
            "external" if href else "none found")
    main = h[h.find('id="maincontent"'):]
    start = main.find("Job summary")
    main = main[start:] if start >= 0 else main
    for stop in ("Employer contact details", "Employer details", 'id="date_posted_heading"'):
        k = main.find(stop)
        if k > 0:
            main = main[:k]
            break
    text = g.html_to_text(main, limit=20000)
    text = EMAIL_RE.sub("[email removed]", text) if text != g.UNK else text
    return text, href or g.UNK, kind


def main():
    p = g.base_args("NHS Jobs connector (jobs.nhs.uk)", MIN_DELAY)
    p.add_argument("--details", action="store_true", help="after the list, open advert pages missing a full description")
    p.add_argument("--details-only", action="store_true", help="only open advert pages (no list download)")
    p.add_argument("--pages", type=int, default=0, help="read only this many list pages (100 jobs each)")
    p.add_argument("--sort", default="publicationDateDesc", help="list order (the default order is not stable between pages)")
    a = p.parse_args()
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "nhsjobs.sqlite", "nhsjobs_jobs.csv", a)
    blocked, complete = False, False
    try:
        if not a.details_only:
            page, pages = 1, None
            while pages is None or page <= pages:
                r = http.get(API, params={"limit": 100, "page": page, "sort": a.sort})
                total, pages, items = parse_page(r.text)
                if page == 1:
                    run.total(total)
                for d in items:
                    job = to_job(d)
                    run.listed(job["job_id"])
                    if run.known(job["job_id"]) and not a.force:
                        run.conn.execute("UPDATE jobs SET closing_date=?, salary=? WHERE source=? AND job_id=?",
                                         (job["closing_date"], job["salary"], SOURCE, job["job_id"]))
                        run.skip(job["title"], job["company"])
                    else:
                        if run.known(job["job_id"]):   # --force: keep a full description read earlier
                            old = run.conn.execute("SELECT description, apply_url, raw_record FROM jobs WHERE source=? AND job_id=?",
                                                   (SOURCE, job["job_id"])).fetchone()
                            if old and '"details": true' in (old[2] or ""):
                                job["description"], job["apply_url"] = old[0], old[1]
                                job["raw_record"]["details"] = True
                        run.save(job)
                    if a.limit and run.n >= a.limit:
                        break
                run.conn.commit()
                if a.limit and run.n >= a.limit:
                    break
                if a.pages and page >= a.pages:
                    break
                page += 1
            else:
                complete = True
            if pages is not None and page > pages:
                complete = True
        if a.details or a.details_only:
            todo = [r[0] for r in run.conn.execute(
                "SELECT job_id FROM jobs WHERE source=? AND raw_record NOT LIKE '%\"details\": true%' ORDER BY rowid DESC", (SOURCE,))]
            live = set(run.order) or {r[0] for r in run.conn.execute("SELECT job_id FROM job_order")}
            if live:
                todo = [j for j in todo if j in live]
            if a.limit and a.details_only:
                todo = todo[:a.limit]
            print(f"Advert pages to read: {len(todo)}", flush=True)
            for i, ref in enumerate(todo, 1):
                try:
                    desc, apply_url, kind = advert_details(http, ref)
                except g.Blocked:
                    raise
                except Exception as e:  # one bad page never stops the run
                    run.fail(ref, e)
                    continue
                row = run.conn.execute("SELECT title, company, raw_record FROM jobs WHERE source=? AND job_id=?", (SOURCE, ref)).fetchone()
                import json
                raw = json.loads(row[2] or "{}")
                raw["details"] = True
                raw["apply_kind"] = kind
                if desc:
                    run.conn.execute("UPDATE jobs SET description=?, apply_url=?, raw_record=? WHERE source=? AND job_id=?",
                                     (desc, apply_url, json.dumps(raw, ensure_ascii=False), SOURCE, ref))
                else:
                    run.conn.execute("UPDATE jobs SET raw_record=? WHERE source=? AND job_id=?",
                                     (json.dumps(raw, ensure_ascii=False), SOURCE, ref))
                run.conn.commit()
                print(f"[{i}/{len(todo)}] details {row[0]} | {row[1]} ({kind})", flush=True)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    if a.limit or a.pages or not run.site_total or len(set(run.order)) < 0.95 * run.site_total:
        complete = False   # a run that saw under 95% of the site's count never changes the live list
    sys.exit(run.finish(complete and not blocked, blocked))


if __name__ == "__main__":
    main()
