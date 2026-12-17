"""LinkedIn connector (logged-out guest feed, no login, no browser).

Stage 1: scrape ONE page (25 jobs) of a search.   python linkedin.py --keywords graduate
         More pages:                               python linkedin.py --keywords graduate --pages 3
Exit codes: 0 ok / 1 error / 2 blocked (HTTP 429/999/403, login wall) - the run stops, no retry.
"""
import sys, os, re, json, time, argparse, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common
import requests
from bs4 import BeautifulSoup

SOURCE = "linkedin"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "linkedin.sqlite")
CSV_FILE = os.path.join(HERE, "linkedin_jobs.csv")
API = "https://www.linkedin.com/jobs-guest/jobs/api/"
UA = "PersonalJobFinder/1.0"
PAGE = 25          # one website page = 25 jobs
STEP = 10          # the guest feed returns 10 cards per request
MIN_DELAY = 1.5    # --delay can only raise it


class Blocked(Exception):
    pass


def get(s, url, **params):
    r = s.get(url, params=params, headers={"User-Agent": UA}, timeout=30, allow_redirects=False)
    if r.status_code in (403, 429, 999) or 300 <= r.status_code < 400:
        raise Blocked(f"HTTP {r.status_code}")
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    if "authwall" in r.text[:3000] or "Sign in" in r.text[:500] and "base-search-card" not in r.text:
        raise Blocked("login wall")
    return r.text


def txt(node):
    return common.clean(node.get_text(" ", strip=True)) if node else common.UNK


def parse_list(html):
    out = []
    for c in BeautifulSoup(html, "html.parser").select("div.base-search-card"):
        m = re.search(r"jobPosting:(\d+)", c.get("data-entity-urn", ""))
        if not m:
            continue
        a = c.select_one("a.base-card__full-link")
        t = c.select_one("time")
        out.append({
            "job_id": m.group(1),
            "title": txt(c.select_one(".base-search-card__title")),
            "company": txt(c.select_one(".base-search-card__subtitle")),
            "location": txt(c.select_one(".job-search-card__location")),
            "posted_date": (t.get("datetime") or common.UNK) if t else common.UNK,
            "job_url": f"https://www.linkedin.com/jobs/view/{m.group(1)}",
            "salary": txt(c.select_one(".job-search-card__salary-info")),
        })
    return out


def parse_detail(html):
    d = BeautifulSoup(html, "html.parser")
    desc = d.select_one(".show-more-less-html__markup")
    crit = {}
    for li in d.select("li.description__job-criteria-item"):
        crit[txt(li.select_one("h3"))] = txt(li.select_one("span"))
    sal = d.select_one(".compensation__salary")
    apply = d.select_one("code#applyUrl")  # employer link when LinkedIn gives one
    return {
        "description": desc.get_text("\n", strip=True) if desc else common.UNK,
        "criteria": crit,
        "salary": txt(sal) if sal else None,
        "apply_url": re.sub(r"^<!--|-->$", "", apply.get_text().strip()).strip('"') if apply else common.UNK,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keywords", default="graduate")
    ap.add_argument("--location", default="United Kingdom")
    ap.add_argument("--pages", type=int, default=1, help="pages of 25 jobs (default 1)")
    ap.add_argument("--no-details", action="store_true", help="list only, skip description requests")
    ap.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between detail requests (min 1.5)")
    ap.add_argument("--list-delay", type=float, default=0, help="seconds between list requests (default 0)")
    a = ap.parse_args()
    delay = max(a.delay, MIN_DELAY)
    want = a.pages * PAGE

    conn = common.init_db(DB_FILE)
    s = requests.Session()
    s.trust_env = False
    seen, rows, new_ids, errors = set(), [], set(), 0
    try:
        start = 0
        while len(rows) < want:
            time.sleep(a.list_delay)
            cards = parse_list(get(s, API + "seeMoreJobPostings/search", keywords=a.keywords,
                                   location=a.location, start=start))
            fresh = [c for c in cards if c["job_id"] not in seen]
            print(f"list start={start}: {len(cards)} cards, {len(fresh)} new to this run, {len(seen) + len(fresh)} distinct so far", flush=True)
            if not fresh:
                break
            for c in fresh:
                seen.add(c["job_id"])
                rows.append(c)
                if not common.is_known(conn, SOURCE, c["job_id"]):  # keep list data even if a later request is blocked
                    new_ids.add(c["job_id"])
                    common.save_job(conn, {**c, "source": SOURCE, "description": common.UNK, "closing_date": common.UNK,
                                           "apply_url": c["job_url"], "raw_record": json.dumps({**c, "keywords": a.keywords})})
            start += STEP
        rows = rows[:want]

        for i, c in enumerate(rows, 1):
            existed = c["job_id"] not in new_ids
            det = {"description": common.UNK, "criteria": {}, "salary": None, "apply_url": common.UNK}
            if not a.no_details:
                time.sleep(delay)
                try:
                    det = parse_detail(get(s, API + "jobPosting/" + c["job_id"]))
                except Blocked:
                    raise
                except Exception as e:
                    errors += 1
                    print(f"  detail failed for {c['job_id']}: {e}", flush=True)
            if det["salary"]:
                c["salary"] = det["salary"]
            job = {**c, "source": SOURCE, "description": det["description"], "closing_date": common.UNK,
                   "apply_url": det["apply_url"] if det["apply_url"] != common.UNK else c["job_url"],
                   "raw_record": json.dumps({**c, "criteria": det["criteria"], "keywords": a.keywords,
                                             "fetched": dt.datetime.now().isoformat(timespec="seconds")})}
            common.save_job(conn, job)
            print(f"[{i}/{len(rows)}] {'refreshed' if existed else 'NEW'} | {c['title']} | {c['company']} | {c['location']}",
                  flush=True)
        code = 1 if errors else 0
    except Blocked as e:
        print(f"BLOCKED: {e}. Stopping; stored jobs are kept.", flush=True)
        code = 2
    except Exception as e:
        print(f"ERROR: {e}", flush=True)
        code = 1
    common.export_csv(conn, SOURCE, CSV_FILE)
    print(f"Summary: {len(rows)} jobs listed, {len(new_ids)} new, {errors} detail errors, "
          f"{conn.execute('select count(*) from jobs').fetchone()[0]} stored.", flush=True)
    sys.exit(code)


if __name__ == "__main__":
    main()
