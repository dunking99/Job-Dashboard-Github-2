"""Milkround importer: reads results pages / job pages saved from your browser (Ctrl+S) into the jobs DB.

Why not fetch live: a plain request to milkround.com gets "403 Access Denied" (31 Oct 2026), and we do not
work around bot checks. So you save pages by hand and this reads them. Works for any search term.

Usage:  python milkround.py <saved.html> [<saved2.html> ...]
Results pages -> one row per job card (snippet only). Job pages -> full JSON-LD record (replaces the card row).
Milkround job ids are the same as Totaljobs ids (cards link to totaljobs.com/job/...-job<ID>); stored as
source 'milkround' with `totaljobs_id` in raw_record so the two can be deduped later.
"""
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

SOURCE = "milkround"


def job_id_from(url):
    m = re.search(r"job(\d{6,})", url or "")
    return m.group(1) if m else None


def txt(node):
    return common.clean(node.get_text(" ")) if node else ""


def parse_results(soup):
    jobs = []
    for a in soup.select('article[data-at="job-item"]'):
        link = a.select_one('[data-at="job-item-title"]')
        url = link.get("href", "") if link else ""
        jid = job_id_from(url) or (a.get("id") or "").replace("job-item-", "")
        if not jid:
            continue
        t = a.select_one("time")
        jobs.append({
            "job_id": jid, "source": SOURCE, "title": txt(link),
            "company": txt(a.select_one('[data-at="job-item-company-name"]')),
            "location": txt(a.select_one('[data-at="job-item-location"]')),
            "salary": txt(a.select_one('[data-at="job-item-salary-info"]')),
            "description": txt(a.select_one('[data-at="jobcard-content"]')),
            "posted_date": (t.get("datetime", "")[:10] if t else ""), "closing_date": "",
            "job_url": url, "apply_url": url,
            "raw_record": {"card": True, "label": txt(a.select_one('[data-at="job-item-top-label"]')),
                           "totaljobs_id": jid},
        })
    return jobs


def parse_job_page(soup):
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(s.string or "")
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("@type") == "JobPosting":
            break
    else:
        return []
    url = d.get("url", "")
    jid = job_id_from(url)
    if not jid:
        return []
    addr = (d.get("jobLocation") or {}).get("address") or {}
    sal = (d.get("baseSalary") or {}).get("value") or {}
    if isinstance(sal, dict) and sal.get("value") is not None:
        salary = f"£{sal['value']:,} per {str(sal.get('unitText', 'year')).lower()}"
    elif isinstance(sal, dict) and sal.get("minValue") is not None:
        salary = f"£{sal['minValue']:,} - £{sal.get('maxValue', sal['minValue']):,} per {str(sal.get('unitText', 'year')).lower()}"
    else:
        salary = ""
    return [{
        "job_id": jid, "source": SOURCE, "title": d.get("title", ""),
        "company": (d.get("hiringOrganization") or {}).get("name", ""),
        "location": ", ".join(x for x in (addr.get("addressLocality"), addr.get("addressRegion")) if x),
        "salary": salary, "description": common.clean(d.get("description", "")),
        "posted_date": (d.get("datePosted") or "")[:10], "closing_date": (d.get("validThrough") or "")[:10],
        "job_url": url, "apply_url": url,
        "raw_record": {"jsonld": d, "totaljobs_id": jid},
    }]


def main(files):
    conn = common.init_db()
    for f in files:
        soup = BeautifulSoup(Path(f).read_text(encoding="utf-8", errors="replace"), "html.parser")
        jobs = parse_job_page(soup) or parse_results(soup)  # job pages also list "similar jobs" cards
        new = 0
        for j in jobs:
            if j["raw_record"].get("card") and (common.conn_raw(conn, SOURCE, j["job_id"]) or "").find("jsonld") > 0:
                continue  # keep the full job-page record, don't downgrade it to a card snippet
            new += not common.is_known(conn, SOURCE, j["job_id"])
            j["raw_record"] = json.dumps(j["raw_record"])
            common.save_job(conn, j)
        print(f"{Path(f).name}: {len(jobs)} jobs ({new} new)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
