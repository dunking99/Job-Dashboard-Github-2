"""Download the company logos for every employer in brightnetwork.sqlite.

How it works (same Chrome set-up as brightnetwork.py):
  1. Double-click open_chrome.bat in this folder first and leave that Chrome window open.
  2. Run:   python brightnetwork_logos.py            (all companies)
            python brightnetwork_logos.py --limit 10 (test on 10 first)
  The script opens one tab in that Chrome, visits each company page
  (/graduate-employer-company/<name>/), reads the logo image link off the page,
  and saves the image. The link can't be guessed (file names and folders vary),
  so the page is read every time.

Output (so the Job Finder page can use it straight away):
  ../finders/bright/static/logos/<company-slug>.<png|jpg|webp|...>
  ../finders/bright/static/logos/index.json   company slug -> file, original link, company name

Safe to stop and re-run: companies already done are skipped. Companies whose page
had no logo are remembered too (use --retry-none to look again).
Exit codes: 0 ok, 1 some failed (re-run to retry them), 2 Chrome not found / blocked.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from brightnetwork import CDP_URL, DB_FILE, SITE, wait_check  # noqa: E402  (same Chrome logic as the job scraper)

OUT_DIR = os.path.normpath(os.path.join(HERE, "..", "finders", "bright", "static", "logos"))
INDEX = os.path.join(OUT_DIR, "index.json")
IMG_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/svg+xml": ".svg",
             "image/gif": ".gif"}

# Runs inside the Chrome tab: fetches the company page's HTML (no rendering, so it's quick) and reads the logo link.
# The company's own logo is the first image with /logos/ in its link whose alt text is not "<name> thumbnail"
# (those are the "related employers" boxes further down the page).
FETCH_LOGO_JS = """async (path) => {
  const r = await fetch(path, {credentials: 'include'});
  if (!r.ok) return {status: r.status, src: null};
  const d = new DOMParser().parseFromString(await r.text(), 'text/html');
  const imgs = [...d.querySelectorAll('img')].filter(i => /\\/logos\\//.test(i.getAttribute('src') || ''));
  const own = imgs.find(i => !/thumbnail/i.test(i.getAttribute('alt') || ''));
  return {status: r.status, src: own ? new URL(own.getAttribute('src'), location.href).href : null};
}"""


def company_list():
    """[(slug, company name)] from the job database, biggest employers first."""
    con = sqlite3.connect(f"file:{DB_FILE}?mode=ro", uri=True)
    slugs, names = Counter(), {}
    for raw, company in con.execute("select raw_record, company from jobs"):
        try:
            slug = json.loads(raw).get("employer_slug") or ""
        except ValueError:
            continue
        if not slug:
            continue
        slugs[slug] += 1
        if company and company != "_unknown_":
            names.setdefault(slug, company)
    con.close()
    return [(s, names.get(s, s.strip("/").split("/")[-1])) for s, _ in slugs.most_common()]


def load_index():
    if os.path.exists(INDEX):
        with open(INDEX, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_index(idx):
    tmp = INDEX + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(idx, f, indent=1, ensure_ascii=False)
    os.replace(tmp, INDEX)


def file_slug(employer_slug):
    return re.sub(r"[^a-z0-9._-]+", "-", employer_slug.strip("/").split("/")[-1].lower()) or "company"


def main():
    ap = argparse.ArgumentParser(description="Download Bright Network company logos.")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many companies, 0 = all")
    ap.add_argument("--delay", type=float, default=0.3, help="seconds between company pages (minimum 0.2)")
    ap.add_argument("--retry-none", action="store_true", help="look again at companies whose page had no logo")
    ap.add_argument("--auto-click", action="store_true", help="try clicking the browser-check box before waiting for you")
    args = ap.parse_args()
    args.delay = max(args.delay, 0.2)

    from playwright.sync_api import sync_playwright

    os.makedirs(OUT_DIR, exist_ok=True)
    idx = load_index()
    todo = []
    for slug, name in company_list():
        done = idx.get(slug)
        if done and (done.get("file") and os.path.exists(os.path.join(OUT_DIR, done["file"]))):
            continue
        if done and done.get("none") and not args.retry_none:
            continue
        todo.append((slug, name))
    total_all = len(company_list())
    if args.limit:
        todo = todo[: args.limit]
    print(f"{total_all} companies in the job list; {len(todo)} to do this run "
          f"({total_all - len(todo) if not args.limit else 'rest'} already done or skipped).", flush=True)
    if not todo:
        print("Summary: nothing to do.")
        return 0

    ok = none = failed = 0
    code = 0
    with sync_playwright() as p:
        try:
            ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
        except Exception:
            print("Could not find the Chrome window. Double-click open_chrome.bat in this folder first, "
                  "leave that window open, then run this again.", file=sys.stderr)
            return 2
        page = ctx.new_page()   # a new tab in your Chrome; closed at the end
        blocked = 0
        try:
            page.goto(SITE, wait_until="domcontentloaded", timeout=45000)   # one real page load; every company page is then fetched from it
            wait_check(page, auto_click=args.auto_click)
            for n, (slug, name) in enumerate(todo, 1):
                label = f"[{n}/{len(todo)}] {name}"
                try:
                    res = page.evaluate(FETCH_LOGO_JS, slug)
                    if res["status"] in (403, 429, 503):   # browser check or rate limit: show the page, let it clear, retry once
                        page.goto(SITE + slug, wait_until="domcontentloaded", timeout=45000)
                        wait_check(page, auto_click=args.auto_click)
                        page.goto(SITE, wait_until="domcontentloaded", timeout=45000)
                        res = page.evaluate(FETCH_LOGO_JS, slug)
                    if res["status"] != 200:
                        raise RuntimeError(f"company page gave HTTP {res['status']}")
                    blocked = 0
                    src = res["src"]
                    if not src:
                        idx[slug] = {"company": name, "none": True}
                        none += 1
                        print(f"{label}: no logo on the page", flush=True)
                    else:
                        r = ctx.request.get(src, timeout=30000)
                        ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
                        if not r.ok or ctype not in IMG_TYPES:
                            raise RuntimeError(f"download gave HTTP {r.status} {ctype or 'no type'}")
                        ext = IMG_TYPES[ctype]
                        fname = file_slug(slug) + ext
                        with open(os.path.join(OUT_DIR, fname), "wb") as f:
                            f.write(r.body())
                        idx[slug] = {"company": name, "file": fname, "src": src}
                        ok += 1
                        print(f"{label}: saved {fname} ({urlparse(src).path.split('/')[-1]})", flush=True)
                    save_index(idx)
                except SystemExit:
                    raise
                except Exception as e:
                    failed += 1
                    blocked += 1
                    print(f"{label}: FAILED ({type(e).__name__}: {str(e)[:120]}) - will retry next run", flush=True)
                    if blocked >= 5:
                        print("5 failures in a row: the site is probably limiting us. Stopping; run again in a few minutes.",
                              file=sys.stderr)
                        code = 2
                        break
                time.sleep(args.delay)
        except KeyboardInterrupt:
            print("\nCancelled. Progress is saved; run again to continue.")
            code = 1
        except SystemExit as e:
            code = e.code or 1
        finally:
            save_index(idx)
            page.close()   # close only our tab; your Chrome stays open
    print(f"Summary: {ok} logos saved, {none} companies with no logo, {failed} failed.", flush=True)
    return code or (1 if failed else 0)


if __name__ == "__main__":
    sys.exit(main())
