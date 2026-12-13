"""Find which Workable / SmartRecruiters employers have UK jobs.

One request per employer, asking the platform's own API for UK jobs only. Employers with at least one UK job
are written to <platform>/<platform>_employers.json, which workable.py / smartrecruiters.py read with
--companies-file (and the dashboard's employer box).

    python scan_employers.py workable                 # test every untested candidate
    python scan_employers.py smartrecruiters --limit 200
    python scan_employers.py workable --retry-errors  # re-test timeouts

Candidates come from <platform>/<platform>_candidates.json (a JSON list of employer ids). Outcomes are kept in
<platform>/employer_scan.sqlite, so a stopped scan resumes where it stopped. Honest User-Agent, a fixed delay
(never below 0.5 s), and a 403/429/503 stops the run (exit code 2) with no retry.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.request
from datetime import date
from urllib.error import HTTPError

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5


def probe_workable(slug):
    body = {"query": "", "location": [{"countryCode": "GB"}], "department": [], "worktype": [], "remote": []}
    req = urllib.request.Request(
        "https://apply.workable.com/api/v3/accounts/" + urllib.request.quote(slug, safe="") + "/jobs",
        data=json.dumps(body).encode(), headers={"User-Agent": UA, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return int(json.loads(r.read()).get("total") or 0)


def probe_smartrecruiters(company_id):
    req = urllib.request.Request(
        "https://api.smartrecruiters.com/v1/companies/" + urllib.request.quote(company_id, safe="") + "/postings?limit=1&country=gb",
        headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return int(json.loads(r.read()).get("totalFound") or 0)


PLATFORMS = {"workable": probe_workable, "smartrecruiters": probe_smartrecruiters}


def write_employers(platform, db, folder):
    rows = db.execute("SELECT slug, uk_total FROM scan WHERE status='uk' ORDER BY uk_total DESC, slug").fetchall()
    path = os.path.join(folder, f"{platform}_employers.json")
    data = {slug: slug for slug, _ in rows} if platform == "workable" else [slug for slug, _ in rows]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)
    return path, len(rows), sum(n for _, n in rows)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("platform", choices=sorted(PLATFORMS))
    p.add_argument("--candidates", help="JSON list of employer ids (default <platform>/<platform>_candidates.json)")
    p.add_argument("--limit", type=int, help="test at most this many untested candidates")
    p.add_argument("--delay", type=float, default=MIN_DELAY)
    p.add_argument("--retry-errors", action="store_true")
    args = p.parse_args(argv)
    if args.delay < MIN_DELAY:
        p.error("delay must be at least 0.5 seconds")
    folder = os.path.join(HERE, args.platform)
    cand_path = args.candidates or os.path.join(folder, f"{args.platform}_candidates.json")
    if not os.path.exists(cand_path):
        print(f"ERROR: candidate list not found: {cand_path}", flush=True)
        return 1
    candidates = json.load(open(cand_path, encoding="utf-8-sig"))
    db = sqlite3.connect(os.path.join(folder, "employer_scan.sqlite"))
    db.execute("CREATE TABLE IF NOT EXISTS scan (slug TEXT PRIMARY KEY, status TEXT, uk_total INTEGER, checked TEXT)")
    done = {s: st for s, st in db.execute("SELECT slug, status FROM scan")}
    seen_lower = {s.lower() for s in done}
    todo = []
    for slug in candidates:
        if slug in done and not (args.retry_errors and done[slug] == "error"):
            continue
        if slug not in done:
            if slug.lower() in seen_lower:  # SmartRecruiters ids differing only by case are the same employer
                continue
            seen_lower.add(slug.lower())
        todo.append(slug)
    if args.limit:
        todo = todo[:args.limit]
    probe = PLATFORMS[args.platform]
    print(f"{args.platform}: {len(candidates)} candidates, {len(done)} already tested, {len(todo)} to test", flush=True)
    code, last = 0, None
    try:
        for n, slug in enumerate(todo, 1):
            if last is not None and time.monotonic() - last < args.delay:
                time.sleep(args.delay - (time.monotonic() - last))
            last = time.monotonic()
            try:
                total = probe(slug)
                status = "uk" if total > 0 else "no_uk"
            except HTTPError as exc:
                if exc.code in (403, 429, 503):
                    print(f"BLOCKED: HTTP {exc.code}; stopping without retry", flush=True)
                    code = 2
                    break
                total, status = 0, "dead" if exc.code in (404, 410) else "error"
            except Exception:
                total, status = 0, "error"
            db.execute("INSERT OR REPLACE INTO scan VALUES (?,?,?,?)", (slug, status, total, date.today().isoformat()))
            if n % 25 == 0:
                db.commit()
                write_employers(args.platform, db, folder)
            if status == "uk":
                print(f"[{n}/{len(todo)}] {slug}: {total} UK jobs", flush=True)
            elif n % 25 == 0:
                print(f"[{n}/{len(todo)}] ... {slug}: {status}", flush=True)
    finally:
        db.commit()
        path, employers, jobs = write_employers(args.platform, db, folder)
        counts = dict(db.execute("SELECT status, COUNT(*) FROM scan GROUP BY status").fetchall())
        print(f"Summary: {employers} employers with UK jobs ({jobs} UK jobs in total); outcomes so far: {counts}", flush=True)
        print(f"Employer file: {path}", flush=True)
        db.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
