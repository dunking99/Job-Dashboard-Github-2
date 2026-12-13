"""Guess ATS slugs from company names and test which ones are real.

Reads company names (by job count, biggest first) from ../jobs_unique_sectors.csv, builds a few slug guesses per
company, and asks each ATS's public job feed whether that slug exists.  Nothing is stored except the test results
(`slug_guess.sqlite`, table `probes`).  A real feed = a hit; it still needs checking that the hit is the SAME
company (sample titles / locations / board name are stored for that).  Hits are not added to ats.py's list here.

Platforms: greenhouse, lever, ashby, workable, smartrecruiters (Workday needs tenant/wdN/site, can't be guessed).
Lever's EU host (api.eu.lever.co) is not tried.  One thread per platform, each with its own delay.
Resumable: slugs already tested are skipped.  Run from this folder with the venv python (needs only requests).

    python guess_slugs.py --top 20 --delay 0.5            # tiny test
    python guess_slugs.py --top 3381                      # top companies = ~75% of jobs
    python guess_slugs.py --top 3381 --skip-sectors Cleaning,"Food & Hospitality"
    python guess_slugs.py --report                        # summary of hits so far
Exit codes: 0 ok, 2 a platform was rate-limited (429) and stopped.
"""
import argparse
import csv
import os
import re
import sqlite3
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import date

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "jobs_unique_sectors.csv")
DB = os.path.join(HERE, "slug_guess.sqlite")
PLATFORMS = ["greenhouse", "lever", "ashby", "workable", "smartrecruiters"]
UA = "PersonalJobFinder/1.0 (slug check)"
MIN_DELAY = 0.3
PLATFORM_MIN = {"workable": 2.0}  # Workable returned 429 at 0.5 s in the 20-company test

LEGAL = {"ltd", "limited", "plc", "llp", "llc", "inc", "incorporated", "corp", "corporation", "co", "company", "lp",
         "gmbh", "ag", "sa", "bv", "nv", "pty", "holdings", "holding"}


def words(name):
    s = name.lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.split()


def slug_guesses(name, cap=4):
    w = words(name)
    while len(w) > 1 and w[-1] in LEGAL:
        w.pop()
    if w and w[0] == "the" and len(w) > 1:
        w = w[1:]
    if not w:
        return []
    uk = "uk" in w and len(w) > 1
    base = [x for x in w if x != "uk"] if uk else w
    out = ["".join(base)]
    if len(base) > 1:
        out.append("-".join(base))
    out.append("".join(base) + "uk")
    if len(base) > 1:
        out.append("-".join(base) + "-uk")
    if uk:  # name already had UK in it: put the UK-free form last
        pass
    full = "".join(words(name))
    if full not in out:
        out.append(full)
    seen, res = set(), []
    for s in out:
        if s and s not in seen and len(s) >= 3:
            seen.add(s)
            res.append(s)
    return res[:cap]


def load_companies(top, skip_sectors):
    cnt, names, sector = Counter(), defaultdict(Counter), {}
    with open(SRC, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            c = (r["company"] or "").strip()
            if not c or c == "_unknown_":
                continue
            k = c.lower()
            cnt[k] += 1
            names[k][c] += 1
            sector[k] = r["sector"]
    ranked = [k for k, _ in cnt.most_common(top)]
    skip = {s.strip() for s in skip_sectors.split(",") if s.strip()}
    return [(names[k].most_common(1)[0][0], cnt[k], sector[k]) for k in ranked if sector[k] not in skip]


# ---- one probe per platform: returns dict(status, jobs, uk, board, sample) or None for "no such slug" ----
UK_RE = re.compile(r"\b(uk|united kingdom|england|scotland|wales|northern ireland|gb|london|manchester|birmingham|"
                   r"leeds|bristol|edinburgh|glasgow|cambridge|oxford)\b", re.I)


def summ(titles_locs, board=""):
    sample = " | ".join(f"{t} [{l}]" for t, l in titles_locs[:3])
    uk = sum(1 for _, l in titles_locs if UK_RE.search(l or ""))
    return {"jobs": len(titles_locs), "uk": uk, "board": board, "sample": sample[:400]}


def p_greenhouse(s, slug):
    r = s.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    items = r.json().get("jobs", [])
    board = ""
    return summ([(i.get("title", ""), (i.get("location") or {}).get("name", "")) for i in items], board)


def p_lever(s, slug):
    r = s.get(f"https://api.lever.co/v0/postings/{slug}?mode=json", timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    items = r.json()
    if not isinstance(items, list):
        return None
    return summ([(i.get("text", ""), (i.get("categories") or {}).get("location", "")) for i in items])


def p_ashby(s, slug):
    r = s.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=30)
    if r.status_code in (404, 400):
        return None
    r.raise_for_status()
    items = r.json().get("jobs", [])
    return summ([(i.get("title", ""), i.get("location", "")) for i in items])


def p_workable(s, slug):
    r = s.get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}", timeout=30)
    if r.status_code in (404, 400):
        return None
    r.raise_for_status()
    d = r.json()
    items = d.get("jobs", [])
    return summ([(i.get("title", ""), ", ".join(x for x in (i.get("city"), i.get("country")) if x)) for i in items],
                d.get("name", ""))


def p_smartrecruiters(s, slug):
    r = s.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100", timeout=30)
    if r.status_code in (404, 400):
        return None
    r.raise_for_status()
    d = r.json()
    items = d.get("content", [])
    if not items:  # SmartRecruiters answers 200 with nothing for any slug
        return None
    board = (items[0].get("company") or {}).get("name", "")
    res = summ([(i.get("name", ""), (i.get("location") or {}).get("country", "")) for i in items], board)
    res["jobs"] = d.get("totalFound", len(items))
    return res


PROBES = {"greenhouse": p_greenhouse, "lever": p_lever, "ashby": p_ashby, "workable": p_workable,
          "smartrecruiters": p_smartrecruiters}

lock = threading.Lock()
stop_flags = {}
counts = defaultdict(Counter)


def worker(platform, todo, conn, delay, total):
    s = requests.Session()
    s.headers["User-Agent"] = UA
    fn = PROBES[platform]
    for n, (slug, company) in enumerate(todo, 1):
        if stop_flags.get("all"):
            return
        res, tries = "error", 0
        while True:
            try:
                res = fn(s, slug)
                break
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 429:
                    tries += 1
                    if tries > 3:
                        print(f"[{platform}] HTTP 429 three times: stopping this platform", flush=True)
                        stop_flags[platform] = True
                        return
                    print(f"[{platform}] 429, waiting {60 * tries}s", flush=True)
                    time.sleep(60 * tries)
                    continue
                res = "error"
                break
            except (requests.RequestException, ValueError):
                tries += 1
                if tries > 2:
                    res = "error"
                    break
                time.sleep(5)
        with lock:
            if res == "error":
                counts[platform]["error"] += 1  # not stored: will be retried next run
            else:
                if res is None:
                    conn.execute("INSERT OR REPLACE INTO probes VALUES(?,?,?,?,?,?,?,?,?)",
                                 (platform, slug, company, "none", 0, 0, "", "", str(date.today())))
                    counts[platform]["none"] += 1
                else:
                    status = "hit" if res["jobs"] > 0 else "empty"  # a feed with 0 jobs is useless (Workable says it for any slug)
                    conn.execute("INSERT OR REPLACE INTO probes VALUES(?,?,?,?,?,?,?,?,?)",
                                 (platform, slug, company, status, res["jobs"], res["uk"], res["board"], res["sample"],
                                  str(date.today())))
                    counts[platform][status] += 1
                    if status == "hit":
                        print(f"[{platform}] HIT {slug} ({company}): {res['jobs']} jobs, {res['uk']} UK-looking", flush=True)
                if n % 50 == 0:
                    conn.commit()
            if n % 200 == 0:
                print(f"[{platform}] {n}/{total}  {dict(counts[platform])}", flush=True)
        time.sleep(delay)
    with lock:
        conn.commit()


def report(conn):
    rows = conn.execute("SELECT platform, status, COUNT(*) FROM probes GROUP BY 1,2").fetchall()
    for r in rows:
        print(r)
    print("\nHits (most jobs first):")
    for r in conn.execute("SELECT company, platform, slug, jobs, uk_jobs, board, sample FROM probes "
                          "WHERE status='hit' ORDER BY jobs DESC LIMIT 60"):
        print(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=3381, help="biggest N companies by job count")
    ap.add_argument("--delay", type=float, default=0.5, help="seconds between requests per platform (min 0.3)")
    ap.add_argument("--skip-sectors", default="", help="comma list of sectors to skip")
    ap.add_argument("--platforms", default=",".join(PLATFORMS))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS probes(platform TEXT, slug TEXT, company TEXT, status TEXT, jobs INT,
                    uk_jobs INT, board TEXT, sample TEXT, tested_on TEXT, PRIMARY KEY(platform, slug))""")
    if a.report:
        report(conn)
        return 0
    delay = max(a.delay, MIN_DELAY)
    companies = load_companies(a.top, a.skip_sectors)
    print(f"{len(companies)} companies selected", flush=True)
    done = {(p, s) for p, s in conn.execute("SELECT platform, slug FROM probes")}
    threads = []
    for p in a.platforms.split(","):
        seen, todo = set(), []
        for name, _, _ in companies:  # biggest first
            for slug in slug_guesses(name):
                if slug not in seen and (p, slug) not in done:
                    seen.add(slug)
                    todo.append((slug, name))
        print(f"[{p}] {len(todo)} slugs to test (~{len(todo) * max(delay, PLATFORM_MIN.get(p, 0)) / 3600:.1f} h)", flush=True)
        t = threading.Thread(target=worker, args=(p, todo, conn, max(delay, PLATFORM_MIN.get(p, 0)), len(todo)), daemon=True)
        t.start()
        threads.append(t)
    try:
        for t in threads:
            t.join()
    except KeyboardInterrupt:
        stop_flags["all"] = True
        print("Stopping...", flush=True)
        for t in threads:
            t.join()
    conn.commit()
    print("Summary:", {p: dict(c) for p, c in counts.items()}, flush=True)
    return 2 if any(k != "all" and v for k, v in stop_flags.items()) else 0


if __name__ == "__main__":
    sys.exit(main())
