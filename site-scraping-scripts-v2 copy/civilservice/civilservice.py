"""Civil Service Jobs connector.

Step 1 (listing): pages through every search-results page and saves each job.
Step 2 (details): opens each job's own page and saves the full description plus the side-panel
                  facts (grade, contract type, type of role, ...). Only jobs without a description
                  yet are fetched, so a weekly re-run reads just the new ones.

It opens a real, visible Chrome window with its own saved profile. If the site shows its
"Quick Check", the script waits for YOU to complete it in the window; it never tries to
complete it. Close other windows that use this folder's profile first.

Usage:  python civilservice.py                    listing, then details for everything missing
        python civilservice.py --no-details       listing only
        python civilservice.py --new-only         quick: only the newest pages, then details for new jobs
        python civilservice.py --details-only     details only (skip the listing)
        options: --pages N (listing pages, 0 = all)  --limit N (max job pages this run)  --delay S
"""
import argparse
import json
import math
import os
import re
import sys
import time
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import UNK, export_csv, init_db, is_known, save_job  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "civilservice"
DB_FILE = os.path.join(HERE, "civilservice.sqlite")
CSV_FILE = os.path.join(HERE, "civilservice_jobs.csv")
PROFILE = os.path.join(HERE, "chrome_profile")
START = "https://www.civilservicejobs.service.gov.uk/csr/index.cgi"
JOB_URL = "https://www.civilservicejobs.service.gov.uk/csr/jobs.cgi?jcode={}"
PER_PAGE = 25

LIST_JS = """els => els.map(li => {
  const t = s => { const e = li.querySelector(s); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : ''; };
  const a = li.querySelector('h3 a');
  const d = li.querySelector('[id^=dref-]');
  const strip = s => t(s).replace(/^(Department|Location|Salary|Closes|Reference)\\s*:?\\s*/i, '').trim();
  return {title: a ? a.textContent.trim() : '', dref: d ? d.id : '',
          company: strip('.search-results-job-box-department'), location: strip('.search-results-job-box-location'),
          salary: strip('.search-results-job-box-salary'), closes: strip('.search-results-job-box-closingdate'),
          ref: strip('.search-results-job-box-refcode')};
})"""

# One job page: side-panel fields (label -> value lines), the closing line, the main advert text.
DETAIL_JS = """() => {
  const fields = {};
  document.querySelectorAll('.vac_display_panel_side .vac_display_field').forEach(f => {
    const h = f.querySelector('h3');
    if (!h) return;
    const vals = [...f.querySelectorAll('.vac_display_field_value')].map(v => v.innerText.trim()).filter(Boolean);
    fields[h.textContent.trim()] = vals.join(' | ');
  });
  const main = document.querySelector('.vac_display_panel_main_inner');
  const toc = document.querySelector('ul.vac_advert_contents');
  const closing = document.querySelector('.vac_display_closing_date');
  return {fields, main: main ? main.innerText : '', toc: toc ? toc.innerText : '',
          closing: closing ? closing.innerText.trim() : '', h1: (document.querySelector('h1') || {}).innerText || ''};
}"""

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}


def iso_date(text):
    """'11:55 pm on Monday 2nd November 2026' -> '2026-11-02'; UNK if it cannot be read."""
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", text or "")
    if m and m.group(2).lower() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    return UNK


def wait_check(page):
    """Block while the Quick Check page is showing, telling the user to complete it."""
    waited = 0
    while "Quick Check" in page.title():
        if waited % 20 == 0:
            print("Quick Check is showing: please complete it in the Chrome window. Waiting...", flush=True)
        time.sleep(2)
        waited += 2
        if waited > 900:
            raise SystemExit("Gave up waiting for the Quick Check (15 minutes).")


def to_job(row, old_description=None):
    ref = row["ref"] or UNK
    jcode = (re.match(r"dref-\d+-(\d+)", row["dref"]) or [None, None])[1]
    url = JOB_URL.format(jcode) if jcode else UNK
    return {
        "job_id": ref, "source": SOURCE, "title": row["title"] or UNK, "company": row["company"] or UNK,
        "location": row["location"] or UNK, "salary": row["salary"] or UNK,
        "description": old_description or UNK,          # never wipe a description we already hold
        "posted_date": UNK, "closing_date": iso_date(row["closes"]),
        "job_url": url, "apply_url": url if old_description else UNK,
        "raw_record": json.dumps({**row, "jcode": jcode}, ensure_ascii=False),
    }


def init():
    conn = init_db(DB_FILE)
    conn.execute("CREATE TABLE IF NOT EXISTS runs (started TEXT, finished TEXT, pages INTEGER, total INTEGER, "
                 "stored INTEGER, new INTEGER, closed INTEGER, complete INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS job_details (job_id TEXT PRIMARY KEY, job_grade TEXT, contract_type TEXT, "
                 "type_of_role TEXT, business_area TEXT, working_pattern TEXT, length_of_employment TEXT, "
                 "vacancies TEXT, closing_time TEXT, fetched TEXT)")
    conn.commit()
    return conn


def scrape_listing(page, conn, args):
    """Read the results pages. Returns (seen_ids, new_count, pages_done, total)."""
    seen, new, pages_done = [], 0, 0
    page.goto(START)
    wait_check(page)
    essential = page.query_selector("[name=accept_essential_cookies_button]")
    if essential:   # most privacy-preserving choice: essential cookies only
        essential.click()
        page.wait_for_load_state()
    page.click("[name=search_button]")
    page.wait_for_load_state()
    wait_check(page)
    m = re.match(r"([\d,]+) Search results", page.title())
    total = int(m.group(1).replace(",", "")) if m else 0
    if args.new_only:   # newest first: new jobs are on the first pages, so stop at the first page with nothing new
        page.select_option("[name=sort]", "opening")
        page.click("#refresh-sort-results-button")
        page.wait_for_load_state()
        wait_check(page)
        page.wait_for_selector("li.search-results-job-box")
    n_pages = math.ceil(total / PER_PAGE) or 1
    if args.pages:
        n_pages = min(n_pages, args.pages)
    print(f"Site reports {total} jobs over {math.ceil(total / PER_PAGE)} pages; reading {n_pages}.", flush=True)
    for n in range(1, n_pages + 1):
        rows = page.eval_on_selector_all("li.search-results-job-box", LIST_JS)
        page_new = 0
        for row in rows:
            if not row["ref"]:
                continue
            old = conn.execute("SELECT description FROM jobs WHERE source = ? AND job_id = ?",
                               (SOURCE, row["ref"])).fetchone()
            if old is None:
                new += 1
                page_new += 1
            keep = old[0] if old and old[0] and old[0] != UNK else None
            save_job(conn, to_job(row, keep))
            seen.append(row["ref"])
        pages_done = n
        print(f"[{n}/{n_pages}] listing page {n}: {len(rows)} jobs, {page_new} new", flush=True)
        if n == n_pages or (args.new_only and page_new == 0):
            break
        nxt = page.query_selector("a:text-matches('^next', 'i')")
        if not nxt:
            print("No Next link: stopping.", flush=True)
            break
        nxt.click()
        page.wait_for_load_state()
        wait_check(page)
        page.wait_for_selector("li.search-results-job-box")
        time.sleep(args.delay)
    return seen, new, pages_done, total


def scrape_details(page, conn, args):
    """Open each job page that has no description yet and save the advert text and side-panel facts."""
    todo = conn.execute("SELECT job_id, title, job_url FROM jobs WHERE source = ? AND (description IS NULL OR "
                        "description = ?) AND job_url LIKE 'http%' ORDER BY rowid", (SOURCE, UNK)).fetchall()
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} job pages to read.", flush=True)
    failed = 0
    for n, (ref, title, url) in enumerate(todo, 1):
        try:
            page.goto(url)
            wait_check(page)
            d = page.evaluate(DETAIL_JS)
            main = d["main"]
            if d["toc"]:
                main = main.replace(d["toc"], "", 1)
            main = re.sub(r"^\s*Contents\s*", "", main).strip()
            # the page must be this job: right reference in the side panel, and some advert text
            if d["fields"].get("Reference number", "").strip() != ref or len(main) < 50:
                raise ValueError("page does not look like this job (expired or changed?)")
            f = d["fields"]
            conn.execute("UPDATE jobs SET description = ?, apply_url = ?, closing_date = CASE WHEN ? != ? THEN ? "
                         "ELSE closing_date END WHERE source = ? AND job_id = ?",
                         (main, url, iso_date(d["closing"]), UNK, iso_date(d["closing"]), SOURCE, ref))
            conn.execute("INSERT OR REPLACE INTO job_details VALUES (?,?,?,?,?,?,?,?,?,?)", (
                ref, f.get("Job grade", UNK), f.get("Contract type", UNK), f.get("Type of role", UNK),
                f.get("Business area", UNK), f.get("Working pattern", UNK), f.get("Length of employment", UNK),
                f.get("Number of jobs available", UNK),
                d["closing"] or UNK, datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            print(f"[{n}/{len(todo)}] {ref} {title[:50]}", flush=True)
        except Exception as e:   # leave the job without a description; the next run tries it again
            failed += 1
            print(f"[{n}/{len(todo)}] {ref} FAILED: {e}", flush=True)
        time.sleep(args.delay)
    return len(todo) - failed, failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=0, help="listing pages to read, 0 = all")
    ap.add_argument("--limit", type=int, default=0, help="max job pages to read this run, 0 = all missing")
    ap.add_argument("--delay", type=float, default=1.5)
    ap.add_argument("--new-only", action="store_true",
                    help="quick check: sort by Most recent, read pages until one has nothing new, never remove jobs")
    ap.add_argument("--no-details", action="store_true", help="listing only")
    ap.add_argument("--details-only", action="store_true", help="skip the listing")
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright

    conn = init()
    started = datetime.now().isoformat(timespec="seconds")
    seen, new, pages_done, total, closed, complete = [], 0, 0, 0, 0, 0
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not args.details_only:
            seen, new, pages_done, total = scrape_listing(page, conn, args)
            complete = int(not args.pages and not args.new_only and total > 0 and len(set(seen)) >= total * 0.98)
            if complete:   # whole listing read: anything we hold that is no longer listed has closed
                keep = set(seen)
                gone = [r[0] for r in conn.execute("SELECT job_id FROM jobs WHERE source = ?", (SOURCE,))
                        if r[0] not in keep]
                conn.executemany("DELETE FROM jobs WHERE source = ? AND job_id = ?", [(SOURCE, j) for j in gone])
                conn.executemany("DELETE FROM job_details WHERE job_id = ?", [(j,) for j in gone])
                closed = len(gone)
            else:
                print("Partial listing run: closed jobs are not removed.", flush=True)
            if complete:   # site order for the dashboard; only a full read gives a trustworthy order
                conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
                conn.execute("DELETE FROM job_order")
                conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?, ?)", [(j, n) for n, j in enumerate(seen)])
            stored = conn.execute("SELECT COUNT(*) FROM jobs WHERE source = ?", (SOURCE,)).fetchone()[0]
            conn.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)", (started, datetime.now().isoformat(timespec="seconds"),
                                                                      pages_done, total, stored, new, closed, complete))
            conn.commit()
            export_csv(conn, SOURCE, CSV_FILE)
            print(f"Listing done: {len(set(seen))} jobs read, {new} new, {closed} closed, {stored} stored.", flush=True)
        if not args.no_details:
            ok, failed = scrape_details(page, conn, args)
            export_csv(conn, SOURCE, CSV_FILE)
            print(f"Details done: {ok} read, {failed} failed (they are retried next run). CSV written.", flush=True)
        ctx.close()


if __name__ == "__main__":
    main()
