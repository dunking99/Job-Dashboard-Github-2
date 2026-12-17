"""Fill missing job descriptions by fetching each job page once and parsing it with parse_job_page.

Reads jobs_all.sqlite (read-only) + jobs_dedup.sqlite (only jobs that are kept), writes ONLY descriptions_filled.sqlite.
Resumable: jobs already in descriptions_filled.sqlite are skipped. A site that returns a block (403/429/503 or a
verification page) is STOPPED and recorded as 'blocked': no retry, no workaround. A person decides.
Run:  python fill_descriptions.py --sites Reed "W4MP" --limit 3 [--delay 2]
"""
import argparse, os, sqlite3, sys, time
import requests
from parse_job_page import parse_job_page

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "descriptions_filled.sqlite")
UA = {"User-Agent": "PersonalJobFinder/1.0 (personal use)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sites", nargs="+", required=True)
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--delay", type=float, default=2.0)
    a = ap.parse_args()
    out = sqlite3.connect(OUT)
    out.execute("""CREATE TABLE IF NOT EXISTS filled (source TEXT, job_id TEXT, site TEXT, url TEXT, status TEXT,
                   method TEXT, description TEXT, note TEXT, fetched TEXT, PRIMARY KEY (source, job_id))""")
    jobs = sqlite3.connect("file:" + os.path.join(HERE, "jobs_all.sqlite").replace("\\", "/") + "?mode=ro", uri=True)
    keep = {(s, j) for s, j in sqlite3.connect(os.path.join(HERE, "jobs_dedup.sqlite")).execute(
        "SELECT source, job_id FROM job_groups WHERE keep=1")}
    done = {(s, j) for s, j in out.execute("SELECT source, job_id FROM filled")}
    for site in a.sites:
        todo = [(src, jid, url) for src, jid, desc, url in jobs.execute(
            "SELECT source, job_id, description, job_url FROM jobs_all WHERE site=?", (site,))
            if (src, jid) in keep and (src, jid) not in done and url and url.startswith("http")
            and (not desc or desc == "_unknown_" or len(desc) < 600)][:a.limit]
        ok = fail = 0
        print(f"\n== {site}: trying {len(todo)}")
        for n, (src, jid, url) in enumerate(todo, 1):
            try:
                resp = requests.get(url, headers=UA, timeout=20)
                status, html = resp.status_code, resp.text
            except Exception as e:
                status, html = 0, ""
                note = f"{type(e).__name__}"
            r = parse_job_page(html, url) if html else {"method": "none", "description": "", "notes": [note]}
            blocked = status in (403, 429, 503) or r["method"] == "blocked"
            st = "blocked" if blocked else ("ok" if r["method"] in ("json-ld", "visible-text") else "failed")
            print(f"[{n}/{len(todo)}] {st:7} HTTP {status} {r['method']:12} {len(r['description'] or '')} chars  {url[:70]}")
            out.execute("INSERT OR REPLACE INTO filled VALUES (?,?,?,?,?,?,?,?,?)",
                        (src, jid, site, url, st, r["method"], r["description"] if st == "ok" else "", "; ".join(r["notes"]) + f" HTTP {status}", time.strftime("%Y-%m-%d %H:%M")))
            out.commit()
            ok += st == "ok"; fail += st != "ok"
            if blocked:
                print(f"   STOPPED {site}: blocked (HTTP {status}); not retrying")
                break
            time.sleep(a.delay)
        print(f"   {site}: {ok} filled, {fail} not")


if __name__ == "__main__":
    main()
