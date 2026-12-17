"""Milkround connector: reads the site's results pages from the data embedded in each page (fetched from inside one Chrome tab).

  python milkround.py                      all permanent jobs (about 231 pages)
  python milkround.py --limit 50           first 50 jobs
  python milkround.py --pages 3            first 3 pages
  python milkround.py --from-page 10 --to-page 20
  python milkround.py --term graduate      any other search term (site URL /jobs/<term>)

First double-click open_chrome.bat (an ordinary Chrome; leave it open). The script works in its own tab there.
If the site shows a check, clear it by hand in that Chrome; the script waits.
Cards only: title, company, location, salary, dates, short snippet. Full descriptions live on totaljobs.com
(same job id), so dedupe/enrich against the Totaljobs connector later.
Exit codes: 0 ok, 1 error, 2 blocked.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

SOURCE = "milkround"
HERE = Path(__file__).parent
DB_FILE = str(HERE / "milkround.sqlite")
CSV_FILE = str(HERE / "milkround_jobs.csv")
CDP_URL = "http://127.0.0.1:9223"  # the Chrome opened by open_chrome.bat
STATE_JS = "window.__PRELOADED_STATE__ && window.__PRELOADED_STATE__['app-unifiedResultlist'] && window.__PRELOADED_STATE__['app-unifiedResultlist'].searchResults"


class Blocked(Exception):
    pass


def s(v):
    v = common.clean(str(v)) if v not in (None, "") else ""
    return v or common.UNK


def to_job(it):
    url = (it.get("url") or "").split("?")[0]
    sal = it.get("salary")
    if isinstance(sal, dict):
        sal = sal.get("text") or sal.get("label") or json.dumps(sal)
    return {
        "job_id": str(it["id"]), "source": SOURCE, "title": s(it.get("title")),
        "company": s(it.get("companyName")), "location": s(it.get("location")), "salary": s(sal),
        "description": s(it.get("textSnippet")),
        "posted_date": (str(it.get("datePosted") or "")[:10] or common.UNK),
        "closing_date": (str(it.get("publishToDate") or "")[:10] or common.UNK),
        "job_url": url or common.UNK, "apply_url": url or common.UNK,
        "raw_record": json.dumps(it, default=str),
    }


def open_base(page, base):
    """Load the first results page once (a human may need to clear a check). The other pages are fetched from it."""
    page.goto(base, wait_until="domcontentloaded", timeout=90000)
    waited = 0
    while True:
        try:
            page.wait_for_function(f"!!({STATE_JS})", timeout=15000)
            break
        except Exception:
            if waited >= 600:
                raise Blocked(f"no results on the first page (title: {page.title()!r})")
            if waited == 0:
                print("  Waiting for you to clear any check in the Chrome window (up to 10 min)...", flush=True)
            waited += 15
    try:  # privacy-friendly choice on the cookie footer
        page.locator("#GDPRConsentManagerContainer button", has_text="Just Necessary").first.click(timeout=3000)
    except Exception:
        pass


FETCH_JS = """async (u) => {
  try {
    const r = await fetch(u, {credentials: 'same-origin'});
    const h = await r.text();
    const m = '__PRELOADED_STATE__["app-unifiedResultlist"] = ';
    const i = h.indexOf(m);
    if (i < 0) return {status: r.status, err: 'no job data in the page (' + h.length + ' bytes)'};
    const j = h.indexOf('</script>', i);
    const sr = JSON.parse(h.slice(i + m.length, j).trim().replace(/;$/, '')).searchResults;
    return {status: r.status, items: sr.items || [], pagination: sr.pagination || {}};
  } catch (e) { return {err: String(e)}; }
}"""


def get_page(page, base, n):
    """Fetch results page n from inside the loaded Milkround tab (same cookies/referer as a real click).
    The site sometimes stalls or drops a request for ~30 s: slow is not blocked, so wait and retry (30+60+120 s)."""
    url = base if n == 1 else f"{base}?page={n}"
    for slow in range(4):
        r = page.evaluate(FETCH_JS, url)
        if r.get("items") is not None and "err" not in r:
            return r["items"], json.dumps(r["pagination"])
        if slow == 3:
            raise Blocked(f"page {n} failed 4 times (last: {r.get('err') or r.get('status')})")
        pause = 30 * 2 ** slow
        print(f"  page {n} failed ({r.get('err') or 'HTTP ' + str(r.get('status'))}); waiting {pause}s then retrying ({slow + 1}/3)", flush=True)
        time.sleep(pause)


def main():
    ap = argparse.ArgumentParser(description="Milkround results pages -> own sqlite + CSV")
    ap.add_argument("--term", default="permanent", help="search term / URL slug (default: permanent)")
    ap.add_argument("--pages", type=int, default=0, help="first N pages (0 = all)")
    ap.add_argument("--from-page", type=int, default=1)
    ap.add_argument("--to-page", type=int, default=0, help="last page (0 = until results run out)")
    ap.add_argument("--limit", type=int, default=0, help="stop after N jobs (0 = no limit)")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between pages (can only be lowered to 1)")
    ap.add_argument("--preview", action="store_true", help="show only; do not write to the database")
    a = ap.parse_args()
    if min(a.pages, a.from_page - 1, a.to_page, a.limit) < 0:
        ap.error("numbers cannot be negative; pages start at 1")
    a.delay = max(a.delay, 1.0)  # floor 1 s; default 2 s
    last = a.to_page or (a.from_page + a.pages - 1 if a.pages else 0)
    base = f"https://www.milkround.com/jobs/{quote(a.term.strip().lower().replace(' ', '-'))}"

    from playwright.sync_api import sync_playwright
    conn = common.init_db(DB_FILE)
    seen, new, refreshed, code, total_txt = set(), 0, 0, 0, "?"
    print(f"Milkround - {a.term!r}, pages {a.from_page}-{last or 'end'}" + (f", limit {a.limit}" if a.limit else ""), flush=True)
    try:
        with sync_playwright() as p:
            try:
                ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
            except Exception:
                raise RuntimeError("Cannot reach Chrome. Double-click open_chrome.bat first, leave that window open, then run this again.")
            page = ctx.new_page()  # our own tab in that Chrome
            open_base(page, base)
            n = a.from_page
            while True:
                items, pag = get_page(page, base, n)
                if n == a.from_page:
                    m = re.search(r'"(?:totalResults|totalCount|total|resultsCount)"\s*:\s*(\d+)', pag)
                    total_txt = m.group(1) if m else "?"
                got = 0
                for it in items:
                    if not it.get("id") or str(it["id"]) in seen:
                        continue
                    job = to_job(it)
                    seen.add(job["job_id"])
                    got += 1
                    tag = "REFRESHED" if common.is_known(conn, SOURCE, job["job_id"]) else "NEW"
                    refreshed += tag == "REFRESHED"
                    new += tag == "NEW"
                    print(f"[{len(seen):>5}/{total_txt}] {tag:<9} {job['title']} | {job['company']} | {job['location']} | {job['salary']} | {job['job_id']}", flush=True)
                    if not a.preview:
                        common.save_job(conn, job)
                    if a.limit and len(seen) >= a.limit:
                        break
                print(f"Page {n}: {len(items)} cards, {got} new to this run", flush=True)
                if not got or (a.limit and len(seen) >= a.limit) or (last and n >= last):
                    break
                n += 1
                time.sleep(a.delay)
            page.close()  # close our tab only; leave your Chrome open
    except KeyboardInterrupt:
        print("\nInterrupted.")
        code = 1
    except Blocked as e:
        print(f"\nBLOCKED: {e}. Stopping without retry.", file=sys.stderr)
        code = 2
    except Exception as e:
        print(f"\nFATAL: {type(e).__name__}: {e}", file=sys.stderr)
        code = 1
    if not a.preview:
        try:
            common.export_csv(conn, SOURCE, CSV_FILE)
        except PermissionError:
            print("WARNING: could not update the CSV (open in Excel?). Close it and run again.", file=sys.stderr)
    conn.close()
    print(f"Summary: {new} new, {refreshed} refreshed, {len(seen)} jobs read (site reports {total_txt})." + (" Preview only; nothing written." if a.preview else ""))
    sys.exit(code)


if __name__ == "__main__":
    main()
