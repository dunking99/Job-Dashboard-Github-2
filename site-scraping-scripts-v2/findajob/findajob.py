"""DWP Find a Job -> now "Work Hub" (www.jobs.service.gov.uk). Built 25 Nov 2026.

findajob.dwp.gov.uk now redirects to https://www.jobs.service.gov.uk/ (DWP's new "Work Hub"). Plain requests get
HTTP 403 (its firewall checks the browser), so this connector works inside a real Chrome:
  1. double-click open_chrome.command (Mac) / open_chrome.bat (Windows) in this folder: an ordinary Chrome with its own
     profile (chrome_profile_cdp) and --remote-debugging-port=9230;
  2. the script attaches with Playwright connect_over_cdp, opens its own tab on the site and asks that tab to fetch the
     search pages (fetch() inside the page, so the browser's own cookies and fingerprint are used). No login.

List route (found 25 Nov 2026):  /jobs/search?keywords=&sortOption=DATE&resultsPerPage=50&pageNumber=N
  50 jobs per page is the most the site serves (resultsPerPage=100 returns 50 cards but skips 100: never use it).
  The page says "Showing results a to b of TOTAL" (102,958 on 25 Nov 2026 = ~2,060 pages). No page limit was found
  (page 2,060 answered). Each card has: id, title, employer, place, salary, tags (on-site/hybrid/remote, contract,
  hours), the advert text and "Added on <date>". Measured: about 0.5 s per page + the delay.
  Descriptions are trimmed to --desc-chars (default 4000) to keep the database small (~300 MB for 100,000 jobs).

Usage:
  python findajob.py --limit 5
  python findajob.py --pages 100                    # a capped part (5,000 jobs)
  python findajob.py --start-page 101               # carry on (resumable: stored jobs are skipped)
  python findajob.py                                # everything (~2,060 pages, about 50 minutes at --delay 1)
"""
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "findajob", "Find a Job (Work Hub)"
HERE = Path(__file__).resolve().parent
BASE = "https://www.jobs.service.gov.uk"
SEARCH = "/jobs/search?keywords=&sortOption=DATE&resultsPerPage=50&pageNumber={}"
PER_PAGE = 50
MIN_DELAY = 0.5
CARD_SPLIT = 'data-testid="searchResultCard-'


def parse(h, desc_chars):
    flat = re.sub(r"<[^>]+>", "", h)
    m = re.search(r"Showing results ([\d,]+) to ([\d,]+) of ([\d,]+)", flat)
    total = int(m.group(3).replace(",", "")) if m else None
    jobs = []
    for chunk in h.split(CARD_SPLIT)[1:]:
        jid = re.match(r"([0-9a-f]+)", chunk)
        if not jid:
            continue
        jid = jid.group(1)
        title = re.search(r'data-testid="jobTitle-[0-9a-f]+"[^>]*>(.*?)</a>', chunk, re.S)
        emp = re.search(r'data-testid="searchResultCardEmployer">(.*?)</p>', chunk, re.S)
        company = place = ""
        if emp:
            spans = re.findall(r"<span[^>]*>(.*?)</span>", emp.group(1), re.S)
            company = spans[0] if spans else emp.group(1)
            place = spans[1].lstrip(" -") if len(spans) > 1 else ""
        sal = re.search(r'</p><p class="govuk-body govuk-!-font-weight-bold[^"]*">(.*?)</p>', chunk, re.S)
        tagblk = re.search(r'data-testid="searchResultsCardTags">(.*?)</p>', chunk, re.S)
        tags = [g.txt(t) for t in re.findall(r'<span class="govuk-tag[^"]*">(.*?)</span>', tagblk.group(1))] if tagblk else []
        desc = re.search(r'data-testid="searchResultCardJobDescription">(.*?)</p>', chunk, re.S)
        added = re.search(r"Added on ([0-9]{1,2} [A-Za-z]{3,9} [0-9]{4})", chunk)
        jobs.append({
            "job_id": jid, "title": g.txt(title.group(1) if title else None), "company": g.txt(company),
            "location": g.txt(place), "salary": g.txt(sal.group(1) if sal else None),
            "description": g.html_to_text(desc.group(1), desc_chars) if desc else g.UNK,
            "posted_date": g.iso(added.group(1)) if added else g.UNK, "closing_date": g.UNK,
            "job_url": f"{BASE}/jobs/{jid}", "apply_url": g.UNK,
            "raw_record": {"tags": tags, "added": added.group(1) if added else None},
        })
    return total, jobs


class Browser:
    def __init__(self, port):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        try:
            self.b = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=15000)
        except Exception:
            self.pw.stop()
            raise SystemExit(f"No Chrome on port {port}. Double-click open_chrome.command (Mac) / open_chrome.bat "
                             f"(Windows) in the findajob folder first, then run this again.")
        ctx = self.b.contexts[0] if self.b.contexts else self.b.new_context()
        self.page = ctx.new_page()
        self.page.goto(BASE + "/jobs", wait_until="domcontentloaded", timeout=60000)
        for _ in range(40):          # let any browser check finish
            if "jobs" in (self.page.title() or "").lower() or "work hub" in (self.page.title() or "").lower():
                break
            time.sleep(1.5)

    def get(self, path):
        st, h = self.page.evaluate(
            "async (u) => { const r = await fetch(u, {credentials: 'include'}); return [r.status, await r.text()]; }", path)
        if st in (401, 403, 429):
            raise g.Blocked(f"HTTP {st} for {path}")
        if st >= 400:
            raise RuntimeError(f"HTTP {st}")
        return h

    def close(self):
        try:
            self.page.close()      # only our own tab; the Chrome window stays open
        finally:
            self.pw.stop()


def main():
    p = g.base_args("Find a Job / Work Hub connector (needs open_chrome first)", MIN_DELAY, default_delay=1.0)
    p.add_argument("--pages", type=int, default=0)
    p.add_argument("--start-page", type=int, default=1)
    p.add_argument("--desc-chars", type=int, default=4000)
    p.add_argument("--cdp-port", type=int, default=9230)
    a = p.parse_args()
    delay = max(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "findajob.sqlite", "findajob_jobs.csv", a)
    br = Browser(a.cdp_port)
    blocked = False
    page, read, last = a.start_page, 0, None
    total_pages = None
    try:
        while total_pages is None or page <= total_pages:
            t0 = time.time()
            try:
                h = br.get(SEARCH.format(page))
            except g.Blocked:
                raise
            except Exception as e:
                run.fail(f"page {page}", e)
                if run.failed >= 10:
                    break
                time.sleep(10)
                page += 1
                continue
            total, jobs = parse(h, a.desc_chars)
            read += 1
            if run.site_total is None and total:
                run.total(total)
                total_pages = -(-total // PER_PAGE)
            if not jobs:
                break
            for j in jobs:
                if j["job_id"] in run.order:
                    continue
                run.listed(j["job_id"])
                if run.known(j["job_id"]) and not a.force:
                    run.skip(j["title"], j["company"])
                else:
                    run.save(j)
                if a.limit and run.n >= a.limit:
                    break
            run.conn.commit()
            if a.limit and run.n >= a.limit:
                break
            if a.pages and read >= a.pages:
                break
            print(f"  page {page}/{total_pages} read in {time.time() - t0:.1f}s", flush=True)
            page += 1
            time.sleep(delay)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    finally:
        br.close()
    complete = (a.start_page == 1 and not a.limit and not a.pages and run.site_total
                and len(set(run.order)) >= 0.95 * run.site_total)
    print(f"Pages read: {read} (last page {page}); next start page for a resumed run: {page + 1}", flush=True)
    sys.exit(run.finish(bool(complete) and not blocked, blocked))


if __name__ == "__main__":
    main()
