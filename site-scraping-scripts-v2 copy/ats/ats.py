"""Employer ATS connector: reads public job feeds straight from employers' applicant-tracking systems.

Platforms: greenhouse, lever, ashby, workable, smartrecruiters, workday.  Employers are listed in
companies.csv (company,platform,slug,notes).  A Workday slug is  tenant/wdN/site.
Keeps every UK job; graduate narrowing is done in the dashboard.

    python ats.py --check                       # totals only, writes nothing
    python ats.py                               # all employers
    python ats.py --company "FTI Consulting"    # one employer
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

SOURCE = "ats"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "ats.sqlite")
CSV_FILE = os.path.join(HERE, "ats_jobs.csv")
COMPANIES = os.path.join(HERE, "companies.csv")
CSV_COLUMNS = ["Job ID", "Company", "Title", "Location", "Salary", "Posted", "Closing", "Link"]
UNK = "_unknown_"

UK_WORDS = re.compile(
    r"\b(uk|u\.k\.|united kingdom|great britain|britain|england|scotland|wales|northern ireland|london|"
    r"manchester|birmingham|leeds|glasgow|edinburgh|bristol|liverpool|sheffield|newcastle|nottingham|"
    r"cardiff|belfast|cambridge|oxford|reading|leicester|aberdeen|southampton|milton keynes|slough|"
    r"canary wharf|city of london|gb|gbr)\b", re.I)

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0 job-finder (personal use)"


UK_EXPLICIT = re.compile(r"\b(uk|u\.k\.|united kingdom|great britain|england|scotland|(?<!south )wales|northern ireland|gb|gbr)\b", re.I)
NOT_UK_WORDS = re.compile(
    r"united states|\bUSA\b|\bU\.S\.|massachusetts|alabama|pennsylvania|maryland|virginia|ohio|texas|florida|"
    r"california|canada|ontario|australia|new south wales|new zealand|\bindia\b|\bireland\b", re.I)
US_STATE = re.compile(  # case-sensitive on purpose: ", MA" is a state, ", Manchester" is not
    r",\s*(AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|NC|ND|NE|NH|NJ|NM|NV|NY|"
    r"OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VA|VT|WA|WI|WV|WY)\b")


def is_uk(text):
    """True if any ';'/'|'-separated part of the location is in the UK (a US town named Cambridge is not)."""
    for part in re.split(r"[;|]", text or ""):
        if UK_EXPLICIT.search(part) or (UK_WORDS.search(part) and not NOT_UK_WORDS.search(part)
                                        and not US_STATE.search(part)):
            return True
    return False


def get(url, **kw):
    r = SESSION.get(url, timeout=30, **kw)
    r.raise_for_status()
    return r.json()


def job(id_, title, location, url, desc="", posted="", closing="", salary="", raw=None):
    return {"id": str(id_), "title": title or UNK, "location": location or UNK, "url": url or "",
            "description": common.clean(desc) or UNK, "posted": (posted or "")[:10], "closing": (closing or "")[:10],
            "salary": salary or UNK, "raw": raw or {}}


# ---- fetchers: each returns (uk_jobs, feed_total).  `known` = ids already stored (skip detail calls) ----
def greenhouse(slug, known, delay):
    items = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")["jobs"]
    out = [job(i["id"], i["title"], i["location"]["name"], i["absolute_url"], i.get("content", ""),
               i.get("first_published") or i.get("updated_at"), i.get("application_deadline"), raw=i)
           for i in items if is_uk(i["location"]["name"])]
    return out, len(items)


def lever(slug, known, delay):
    try:
        items = get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    except requests.HTTPError:
        items = get(f"https://api.eu.lever.co/v0/postings/{slug}?mode=json")
    out = []
    for i in items:
        c = i.get("categories", {})
        loc = "; ".join(c.get("allLocations") or [c.get("location", "")])
        if is_uk(loc) or i.get("country") == "GB":
            posted = time.strftime("%Y-%m-%d", time.gmtime(i["createdAt"] / 1000)) if i.get("createdAt") else ""
            out.append(job(i["id"], i["text"], loc, i["hostedUrl"], i.get("descriptionPlain", ""), posted, raw=i))
    return out, len(items)


def ashby(slug, known, delay):
    items = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")["jobs"]
    out = []
    for i in items:
        loc = "; ".join([i.get("location") or ""] + [s.get("location", "") for s in i.get("secondaryLocations", [])])
        if is_uk(loc):
            comp = (i.get("compensation") or {}).get("compensationTierSummary", "")
            out.append(job(i["id"], i["title"], loc, i["jobUrl"], i.get("descriptionPlain", ""),
                           i.get("publishedAt"), salary=comp, raw=i))
    return out, len(items)


def workable(slug, known, delay):  # shape from the public widget docs; confirm on a real slug
    items = get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")["jobs"]
    out = []
    for i in items:
        loc = ", ".join(x for x in (i.get("city"), i.get("state"), i.get("country")) if x)
        if is_uk(loc):
            out.append(job(i.get("shortcode"), i["title"], loc, i.get("url"), i.get("description", ""),
                           i.get("published_on"), raw=i))
    return out, len(items)


def smartrecruiters(slug, known, delay):
    out, offset, total = [], 0, 0
    while True:
        d = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?country=gb&limit=100&offset={offset}")
        total = d.get("totalFound", 0)
        for i in d["content"]:
            loc = i.get("location", {})
            loc_s = ", ".join(x for x in (loc.get("city"), loc.get("country", "").upper()) if x)
            desc, apply_url = "", i.get("ref", "")
            if i["id"] not in known:
                time.sleep(delay)
                det = get(i["ref"])
                sections = (det.get("jobAd") or {}).get("sections", {})
                desc = " ".join(s.get("text", "") for s in sections.values())
                apply_url = det.get("applyUrl") or det.get("postingUrl") or apply_url
            out.append(job(i["id"], i["name"], loc_s, apply_url, desc, i.get("releasedDate"), raw=i))
        offset += 100
        if offset >= total or not d["content"]:
            return out, total


def workday_uk_facets(facets):
    """Workday sites filter location in different ways. Return candidate filters, best first, each a
    {facet parameter: [ids of UK values]}. A country value ("United Kingdom") comes first, then every
    location/site value whose name reads as UK. The caller keeps the first that returns jobs."""
    groups = {}  # parameter -> list of (id, descriptor)
    for f in facets:
        if f["facetParameter"] == "locationMainGroup":
            for grp in f["values"]:
                groups.setdefault(grp.get("facetParameter"), []).extend((v.get("id"), v.get("descriptor", "")) for v in grp.get("values", []))
        elif f["facetParameter"] in ("Location_Country", "locationCountry"):
            groups.setdefault(f["facetParameter"], []).extend((v.get("id"), v.get("descriptor", "")) for v in f["values"])
    out = []
    for param in ("locationCountry", "Location_Country"):
        ids = [i for i, d in groups.get(param, []) if d in ("United Kingdom", "UK", "Great Britain")]
        if ids:
            out.append({param: ids})
    for param, vals in groups.items():
        if param in ("isRemote", "locationCountry", "Location_Country"):
            continue
        ids = [i for i, d in vals if i and is_uk(d)]
        if ids:
            out.append({param: ids})
    return out


def workday(slug, known, delay):
    tenant, cluster, site = slug.split("/")
    host = f"https://{tenant}.{cluster}.myworkdayjobs.com"
    base = f"{host}/wday/cxs/{tenant}/{site}"

    def post(body):
        r = SESSION.post(base + "/jobs", json=body, timeout=30)
        r.raise_for_status()
        return r.json()

    first = post({"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""})
    feed_total = first.get("total", 0)
    uk_facet = None
    for cand in workday_uk_facets(first.get("facets", [])):
        if post({"appliedFacets": cand, "limit": 1, "offset": 0, "searchText": ""}).get("total", 0):
            uk_facet = cand  # a facet can be listed yet match nothing (MBDA-UK), so test it
            break
    if not uk_facet:
        return [], feed_total  # no UK location at this employer
    out, offset, uk_total = [], 0, None
    while uk_total is None or offset < uk_total:
        d = post({"appliedFacets": uk_facet, "limit": 20, "offset": offset, "searchText": ""})
        uk_total = d.get("total", 0) if offset == 0 else uk_total
        if not d["jobPostings"]:
            break
        for p in d["jobPostings"]:
            jid = (p.get("bulletFields") or [p["externalPath"].rsplit("_", 1)[-1]])[0]
            desc = posted = ""
            url = f"{host}/{site}{p['externalPath']}"
            loc = p.get("locationsText", "")
            if f"workday:{slug}:{jid}" not in known:
                time.sleep(delay)
                info = SESSION.get(base + p["externalPath"], timeout=30).json().get("jobPostingInfo", {})
                desc, posted = info.get("jobDescription", ""), info.get("startDate", "")
                url = info.get("externalUrl") or url
                loc = ", ".join([info.get("location", "")] + eval_list(info.get("additionalLocations"))) or loc
            out.append(job(jid, p["title"], loc, url, desc, posted, raw=p))
        offset += 20
        time.sleep(delay)
    return out, feed_total


def eval_list(v):
    return [x for x in (v if isinstance(v, list) else []) if isinstance(x, str)]


FETCHERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workable": workable,
            "smartrecruiters": smartrecruiters, "workday": workday}


def init():
    conn = common.init_db(DB_FILE)
    conn.execute("CREATE TABLE IF NOT EXISTS employer_runs (company TEXT, platform TEXT, slug TEXT, last_run TEXT, "
                 "feed_total INTEGER, uk_total INTEGER, stored INTEGER, status TEXT, PRIMARY KEY (company, platform, slug))")
    return conn


def load_companies():
    with open(COMPANIES, newline="", encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r.get("company") and r.get("slug")]


def export_csv(conn):
    rows = conn.execute("SELECT job_id, company, title, location, salary, posted_date, closing_date, job_url "
                        "FROM jobs WHERE source = ? ORDER BY rowid ASC", (SOURCE,)).fetchall()
    tmp = CSV_FILE + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLUMNS)
        w.writerows([[("" if v is None else v) for v in r] for r in rows])
    os.replace(tmp, CSV_FILE)
    return len(rows)


def store_jobs(conn, name, plat, slug, jobs, feed_total, known_ids):
    """Save one employer's UK jobs, delete ones that left the feed, record the run. Returns (new, closed)."""
    key = f"{plat}:{slug}:"
    ids = set()
    for j in jobs:
        jid = f"{plat}:{slug}:{j['id']}"
        ids.add(jid)
        old = conn.execute("SELECT description, posted_date, location FROM jobs WHERE source=? AND job_id=?",
                           (SOURCE, jid)).fetchone()
        if old and j["description"] == UNK and old[0] and old[0] != UNK:
            # detail was skipped (already saved): keep the stored detail fields
            j["description"], j["location"] = old[0], old[2] or j["location"]
            j["posted"] = j["posted"] or (old[1] if old[1] != UNK else "")
        common.save_job(conn, {
            "job_id": jid, "source": SOURCE, "title": j["title"], "company": name, "location": j["location"],
            "salary": j["salary"], "description": j["description"], "posted_date": j["posted"] or UNK,
            "closing_date": j["closing"] or UNK, "job_url": j["url"], "apply_url": j["url"],
            "raw_record": json.dumps({"platform": plat, "slug": slug, "job": j["raw"]}, ensure_ascii=False)})
    stored_ids = {x[0] for x in conn.execute(
        "SELECT job_id FROM jobs WHERE source=? AND job_id LIKE ?", (SOURCE, key + "%"))}
    closed = stored_ids - ids
    for jid in closed:  # no longer in the employer's feed = closed
        conn.execute("DELETE FROM jobs WHERE source=? AND job_id=?", (SOURCE, jid))
    new = len(ids - {k for k in known_ids})
    conn.execute("INSERT OR REPLACE INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                 (name, plat, slug, date.today().isoformat(), feed_total, len(jobs), len(ids), "ok"))
    conn.commit()
    return new, len(closed)


def main():
    ap = argparse.ArgumentParser(description="Fetch UK jobs from employer ATS feeds.")
    ap.add_argument("--company", action="append", help="employer name from companies.csv (repeatable)")
    ap.add_argument("--platform", help="only this platform")
    ap.add_argument("--check", action="store_true", help="print totals only; write nothing")
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument("--force", action="store_true", help="refetch details of jobs already stored")
    args = ap.parse_args()

    rows = [r for r in load_companies()
            if (not args.company or r["company"].lower() in [c.lower() for c in args.company])
            and (not args.platform or r["platform"].lower() == args.platform.lower())]
    if not rows:
        sys.exit("No matching employers in companies.csv.")
    conn = None if args.check else init()
    for n, r in enumerate(rows, 1):
        name, plat, slug = r["company"], r["platform"].lower(), r["slug"]
        key = f"{plat}:{slug}:"
        known = set() if (conn is None or args.force) else {
            row[0].removeprefix(key) for row in conn.execute(
                "SELECT job_id FROM jobs WHERE source=? AND job_id LIKE ?", (SOURCE, key + "%"))}
        known_ids = {k for k in known} | {f"{plat}:{slug}:{k}" for k in known}
        try:
            jobs, feed_total = FETCHERS[plat](slug, known_ids, args.delay)
        except Exception as e:  # one broken employer must not stop the rest
            print(f"[{n}/{len(rows)}] {name} ({plat}): FAILED {type(e).__name__}: {e}", flush=True)
            if conn:
                conn.execute("INSERT OR REPLACE INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                             (name, plat, slug, date.today().isoformat(), None, None, None, f"failed: {e}"[:200]))
                conn.commit()
            continue
        if conn is None:
            print(f"[{n}/{len(rows)}] {name} ({plat}): feed {feed_total}, UK {len(jobs)} (check only)", flush=True)
            continue
        new, closed = store_jobs(conn, name, plat, slug, jobs, feed_total, known_ids)
        print(f"[{n}/{len(rows)}] {name} ({plat}): feed {feed_total}, UK {len(jobs)}, new {new}, closed {closed}",
              flush=True)
    if conn:
        print(f"\nRows in {os.path.basename(DB_FILE)}: {export_csv(conn)} (CSV rewritten)")
        conn.close()


def _selfcheck():
    assert is_uk("London, Paris") and is_uk("Remote - UK") and is_uk("Edinburgh, Scotland")
    assert not is_uk("New York, NY") and not is_uk("Singapore, Singapore")
    assert not is_uk("Cambridge, MA USA") and not is_uk("Reading, PA") and not is_uk("Sydney, New South Wales, Australia")
    assert is_uk("Cambridge, MA USA; London") and is_uk("Cambridge, UK") and is_uk("London, GB")


if __name__ == "__main__":
    _selfcheck()
    main()
