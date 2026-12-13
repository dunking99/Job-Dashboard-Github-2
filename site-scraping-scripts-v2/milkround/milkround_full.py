"""Milkround connector WITH full descriptions. A copy of milkround.py (which is left as it was) plus a job-page step.

  python milkround_full.py                      list (all permanent jobs, ~231 pages), then job pages for anything new
  python milkround_full.py --details-only       only the job pages: every open job still missing its full description
  python milkround_full.py --no-details         only the list (cards: title, company, place, salary, dates, 300-char snippet)
  python milkround_full.py --pages 3            first 3 list pages
  python milkround_full.py --limit 50           stop after 50 jobs (list) / 50 job pages (details)

First open the Milkround Chrome (open_chrome.command on a Mac, open_chrome.bat on Windows; port 9223). The script works in
its own tab there. The site runs a short automatic check ("Challenge Validation"); if it ever needs a human, do it in
that window and the script waits.

Why a job-page step (found 23 Nov 2026): the results list only carries a 300-character snippet. Each job's own page
(https://www.milkround.com/job/<slug>-job<ID>) carries the whole advert as schema.org JobPosting data: full description,
exact posted and closing dates, contract type and industry. Pages are fetched from inside the Milkround tab (same
cookies as a real visit). A job that has been taken down answers 410 Gone: it is marked gone and never asked for again.
Apply: Milkround jobs are applied for on Milkround itself ("Easy apply" / "I'm interested"); there is no employer link
in the page, so the apply link is the job page. The whole-UK VPN matters: from a US address the site answered
"Access Denied" (23 Nov).
Exit codes: 0 ok, 1 error or some pages failed, 2 blocked.
"""
import argparse
import html as htmllib
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlsplit

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

SOURCE = "milkround"
HERE = Path(__file__).parent
DB_FILE = os.environ.get("MILKROUND_DB") or str(HERE / "milkround.sqlite")   # MILKROUND_DB: a test copy
CSV_FILE = str(Path(DB_FILE).with_name("milkround_jobs.csv"))
CDP_URL = "http://127.0.0.1:9223"  # the Chrome opened by open_chrome.bat / open_chrome.command
STATE_JS = "window.__PRELOADED_STATE__ && window.__PRELOADED_STATE__['app-unifiedResultlist'] && window.__PRELOADED_STATE__['app-unifiedResultlist'].searchResults"
SITE = "https://www.milkround.com"


class Blocked(Exception):
    pass


class ListBlocked(Blocked):
    """The results pages are refused. The job pages usually still work, so the run carries on with them."""


def s(v):
    v = common.clean(str(v)) if v not in (None, "") else ""
    return v or common.UNK


def milkround_url(url):
    """The cards link to totaljobs.com (the jobs are shared with Totaljobs). The same path on milkround.com is the
    Milkround page of the same job, which is where a Milkround user applies."""
    if not url:
        return ""
    p = urlsplit(url.split("?")[0])
    return SITE + p.path if p.path.startswith("/job/") else url.split("?")[0]


def to_job(it):
    url = milkround_url(it.get("url") or "")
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


def keep_detail(conn, job):
    """A list refresh must not overwrite what a job page gave us (full description, exact dates) with the card's snippet."""
    row = conn.execute("SELECT raw_record, description, posted_date, closing_date FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, job["job_id"])).fetchone()
    if not row:
        return job
    try:
        old = json.loads(row[0] or "{}")
    except ValueError:
        return job
    det = old.get("detail")
    if not det or det.get("gone"):   # never read, or it was gone and is back in the list: read it again later
        return job
    raw = json.loads(job["raw_record"])
    raw["detail"] = det
    return dict(job, description=row[1], posted_date=row[2] or job["posted_date"], closing_date=row[3] or job["closing_date"],
                raw_record=json.dumps(raw, default=str))


def open_base(page, base):
    """Load the first results page once (a human may need to clear a check). The other pages are fetched from it."""
    page.goto(base, wait_until="domcontentloaded", timeout=90000)
    waited = 0
    while True:
        try:
            page.wait_for_function(f"!!({STATE_JS})", timeout=15000)
            break
        except Exception:
            title = ""
            try:
                title = page.title()
            except Exception:
                pass
            if "access denied" in title.lower():
                raise Blocked("the site answered 'Access Denied'. Is a VPN set to another country? Milkround needs a UK address")
            if waited >= 600:
                raise Blocked(f"no results on the first page (title: {title!r})")
            if waited == 0:
                print("  Waiting for the site's check to clear in the Chrome window (up to 10 min)...", flush=True)
            waited += 15
    try:  # privacy-friendly choice on the cookie footer
        page.locator("#GDPRConsentManagerContainer button", has_text="Just Necessary").first.click(timeout=3000)
    except Exception:
        pass


def open_home(page):
    """The homepage: the start point for reading job pages. Unlike the results pages it is not behind the site's check
    (23 Nov: after ~100 results pages every results/employer page answered with a check this browser failed, while the
    homepage and job pages kept working)."""
    page.goto(SITE + "/", wait_until="domcontentloaded", timeout=90000)
    for _ in range(40):
        title = ""
        try:
            title = page.title().lower()
        except Exception:
            pass
        if "access denied" in title:
            raise Blocked("the site answered 'Access Denied'. Is a VPN set to another country? Milkround needs a UK address")
        if title and "challenge" not in title:
            return
        time.sleep(3)
    raise Blocked("the homepage stayed on the site's check for 2 minutes")


FETCH_JS = """async (u) => {
  try {
    const r = await fetch(u, {credentials: 'same-origin'});
    const h = await r.text();
    if (h.includes('<title>Challenge Validation</title>')) return {status: r.status, challenge: true};
    const m = '__PRELOADED_STATE__["app-unifiedResultlist"] = ';
    const i = h.indexOf(m);
    if (i < 0) return {status: r.status, err: 'no job data in the page (' + h.length + ' bytes)'};
    const j = h.indexOf('</script>', i);
    const sr = JSON.parse(h.slice(i + m.length, j).trim().replace(/;$/, '')).searchResults;
    return {status: r.status, items: sr.items || [], pagination: sr.pagination || {}};
  } catch (e) { return {err: String(e)}; }
}"""

# one job page -> only the parts we keep (the page is ~480 KB; only a few KB come back to Python)
DETAIL_JS = """async (u) => {
  try {
    const r = await fetch(u, {credentials: 'same-origin'});
    if (r.status !== 200) return {status: r.status};
    const h = await r.text();
    if (h.includes('<title>Challenge Validation</title>')) return {status: r.status, challenge: true};
    let jp = null;
    for (const m of h.matchAll(/<script[^>]*application\\/ld\\+json[^>]*>([\\s\\S]*?)<\\/script>/g)) {
      try { const d = JSON.parse(m[1]); const x = [d].flat().find(o => o && o['@type'] === 'JobPosting'); if (x) { jp = x; break; } } catch (e) {}
    }
    const pick = (re) => { const m = h.match(re); return m ? m[1] : null; };
    return {status: 200, final: r.url, jp,
            easyApply: pick(/"easyApply"\\s*:\\s*"([^"]*)"/), applyLabel: pick(/"applyButtonLabel"\\s*:\\s*"([^"]*)"/),
            applyBlocked: pick(/"isApplyBlocked"\\s*:\\s*(true|false)/),
            externalApply: pick(/"(?:externalApplyUrl|applyUrl|applicationUrl)"\\s*:\\s*"(https?:[^"]+)"/)};
  } catch (e) { return {err: String(e)}; }
}"""


class Checker:
    """The site (Akamai) now and then answers a request with its 'Challenge Validation' page instead of the data: a puzzle
    the browser solves by itself in ~5 s. When that happens the tab is reloaded so Chrome solves it, then the request
    is repeated. Seen 23 Nov 2026 after ~30 requests."""
    def __init__(self, page, base):
        self.page, self.base, self.count = page, base, 0

    def evaluate(self, js, url):
        for _ in range(6):
            r = self.page.evaluate(js, url)
            if not r.get("challenge"):
                return r
            self.count += 1
            print("  the site's automatic check came up: letting Chrome solve it, then carrying on", flush=True)
            open_home(self.page)
            time.sleep(2)
        raise Blocked("the site's check kept coming back (6 times in a row)")


def get_page(page, base, n):
    """Results page n. The tab really goes to the page (like clicking 'next') and the list is read from the loaded page.
    (A fetch from inside the tab worked on 6 Nov, but on 23 Nov the site answered every such fetch with its check page,
    while real page loads pass the check by themselves.) Slow is not blocked: wait and retry (30+60+120 s)."""
    tab = page.page
    url = base if n == 1 else f"{base}?page={n}"
    for slow in range(4):
        err = ""
        try:
            tab.goto(url, wait_until="domcontentloaded", timeout=90000)
            tab.wait_for_function(f"!!({STATE_JS})", timeout=60000)   # a check page solves itself and reloads into the results
            sr = tab.evaluate(f"JSON.parse(JSON.stringify({STATE_JS}))")
            return sr.get("items") or [], json.dumps(sr.get("pagination") or {})
        except Exception as e:
            err = f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"
            try:
                if "access denied" in tab.title().lower():
                    raise Blocked("the site answered 'Access Denied'. Is a VPN set to another country? Milkround needs a UK address")
            except Blocked:
                raise
            except Exception:
                pass
        if slow == 3:
            raise ListBlocked(f"results page {n} failed 4 times (last: {err})")
        pause = (60, 300, 600)[slow]   # the site's refusals lifted after a few minutes once on 23 Nov, and not within 10 minutes later
        print(f"  results page {n} refused ({err}); waiting {pause // 60} min then trying again ({slow + 1}/3)", flush=True)
        time.sleep(pause)


def html_to_text(raw):
    """Advert HTML -> text with one paragraph per line and '- ' bullets (what the finder page expects)."""
    t = re.sub(r"(?i)<li[^>]*>", "\n- ", raw or "")
    t = re.sub(r"(?i)</(p|div|li|h\d|ul|ol|tr)>|<br\s*/?>", "\n", t)
    t = htmllib.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", x).strip() for x in t.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def as_list(v):
    return [x for x in (v if isinstance(v, list) else [v]) if x]


def detail_fields(d):
    """What we keep from one job page."""
    jp = d.get("jp") or {}
    org = jp.get("hiringOrganization") or {}
    return {
        "description": html_to_text(jp.get("description") or ""),
        "datePosted": jp.get("datePosted"), "validThrough": jp.get("validThrough"),
        "employmentType": as_list(jp.get("employmentType")), "industry": jp.get("industry"),
        "title": jp.get("title"), "hiringOrganization": org.get("name") if isinstance(org, dict) else None,
        "directApply": jp.get("directApply"), "easyApply": d.get("easyApply"), "applyLabel": d.get("applyLabel"),
        "applyBlocked": d.get("applyBlocked") == "true", "externalApply": d.get("externalApply"),
        "read": date.today().isoformat(),
    }


def needs_detail(conn, limit=0):
    """Open jobs (closing date today or later, or unknown) whose full description has not been read yet, newest first."""
    out = []
    today = date.today().isoformat()
    for jid, title, company, url, closing, raw in conn.execute(
            "SELECT job_id, title, company, job_url, closing_date, raw_record FROM jobs WHERE source=? "
            "ORDER BY posted_date DESC, rowid DESC", (SOURCE,)):
        if closing and closing != common.UNK and closing[:10] < today:
            continue
        try:
            if json.loads(raw or "{}").get("detail"):
                continue
        except ValueError:
            pass
        out.append((jid, title, company, url))
        if limit and len(out) >= limit:
            break
    return out


def save_detail(conn, jid, det):
    row = conn.execute("SELECT raw_record FROM jobs WHERE source=? AND job_id=?", (SOURCE, jid)).fetchone()
    raw = json.loads(row[0] or "{}")
    raw["detail"] = det
    sets, vals = ["raw_record = ?"], [json.dumps(raw, default=str)]
    if not det.get("gone"):
        url = SITE + urlsplit(det.get("url") or "").path if det.get("url") else None
        sets += ["description = ?"]
        vals += [det["description"]]
        for col, key in (("posted_date", "datePosted"), ("closing_date", "validThrough")):
            if det.get(key):
                sets.append(f"{col} = ?")
                vals.append(str(det[key])[:10])
        if url and "/job/" in url:
            sets += ["job_url = ?", "apply_url = ?"]
            vals += [url, det.get("externalApply") or url]
    conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE source=? AND job_id=?", vals + [SOURCE, jid])
    conn.commit()


def read_details(page, conn, delay, limit):
    todo = needs_detail(conn, limit)
    print(f"Job pages: {len(todo):,} open jobs still need their full description.", flush=True)
    ok = gone = failed = 0
    strikes = 0
    for n, (jid, title, company, url) in enumerate(todo, 1):
        u = milkround_url(url) if url and url != common.UNK else f"{SITE}/job/x/y-job{jid}"
        for attempt in range(4):
            d = page.evaluate(DETAIL_JS, u)   # page = the Checker
            st = d.get("status")
            if st in (200, 404, 410) or attempt == 3:
                break
            pause = 30 * 2 ** attempt   # 403/429/5xx or a dropped request: wait, then try again (30, 60, 120 s)
            print(f"  job {jid}: {d.get('err') or 'HTTP ' + str(st)}; waiting {pause}s then retrying ({attempt + 1}/3)", flush=True)
            time.sleep(pause)
        st = d.get("status")
        if st in (404, 410):
            save_detail(conn, jid, {"gone": True, "status": st, "checked": date.today().isoformat()})
            gone += 1
            print(f"[{n}/{len(todo)}] {jid} {title} - {company} GONE (the site says it was taken down)", flush=True)
        elif st == 200 and d.get("jp") and len((d["jp"] or {}).get("description") or "") >= 50:
            det = detail_fields(d)
            det["url"] = d.get("final") or u
            save_detail(conn, jid, det)
            ok += 1
            strikes = 0
            print(f"[{n}/{len(todo)}] {jid} {title} - {company} read: {len(det['description']):,} chars", flush=True)
        else:
            failed += 1
            strikes += 1
            why = d.get("err") or (f"HTTP {st}" if st != 200 else "no job data on the page")
            print(f"[{n}/{len(todo)}] {jid} {title} - {company} FAILED: {why}", flush=True)
            if strikes >= 10:
                raise Blocked("10 job pages in a row failed (blocked, or a VPN outside the UK?)")
        time.sleep(delay)
    print(f"Details done: {ok:,} read, {gone:,} gone, {failed:,} failed.", flush=True)
    return failed


def run_list(page, conn, a, base, last, st):
    """The results pages. Fills st (a dict) as it goes, so a stop part-way still reports what was read."""
    n = a.from_page
    while True:
        items, pag = get_page(page, base, n)
        if n == a.from_page:
            m = re.search(r'"(?:totalResults|totalCount|total|resultsCount)"\s*:\s*(\d+)', pag)
            st["total"] = m.group(1) if m else "?"
        got = 0
        for it in items:
            if not it.get("id") or str(it["id"]) in st["seen"]:
                continue
            job = to_job(it)
            st["seen"].add(job["job_id"])
            got += 1
            known = common.is_known(conn, SOURCE, job["job_id"])
            st["refreshed" if known else "new"] += 1
            print(f"[{len(st['seen'])}/{st['total']}] [{'refreshed' if known else 'new'}] {job['title']} | {job['company']} | "
                  f"{job['location']} | {job['salary']} | {job['job_id']}", flush=True)
            if not a.preview:
                common.save_job(conn, keep_detail(conn, job) if known else job)
            if a.limit and len(st["seen"]) >= a.limit:
                break
        print(f"Page {n}: {len(items)} cards, {got} new to this run", flush=True)
        if not got or (a.limit and len(st["seen"]) >= a.limit) or (last and n >= last):
            break
        n += 1
        time.sleep(a.delay)


def main():
    ap = argparse.ArgumentParser(description="Milkround results pages + job pages -> own sqlite + CSV")
    ap.add_argument("--term", default="permanent", help="search term / URL slug (default: permanent)")
    ap.add_argument("--pages", type=int, default=0, help="first N pages (0 = all)")
    ap.add_argument("--from-page", type=int, default=1)
    ap.add_argument("--to-page", type=int, default=0, help="last page (0 = until results run out)")
    ap.add_argument("--limit", type=int, default=0, help="stop after N jobs (list) and N job pages (details); 0 = no limit")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between list pages (can only be lowered to 1)")
    ap.add_argument("--detail-delay", type=float, default=1.0, help="seconds between job pages (floor 0.5)")
    ap.add_argument("--details-only", action="store_true", help="skip the list; read job pages of open jobs still missing a description")
    ap.add_argument("--no-details", action="store_true", help="list only; no job pages")
    ap.add_argument("--preview", action="store_true", help="show only; do not write to the database")
    a = ap.parse_args()
    if min(a.pages, a.from_page - 1, a.to_page, a.limit) < 0:
        ap.error("numbers cannot be negative; pages start at 1")
    if a.details_only and a.no_details:
        ap.error("--details-only and --no-details cannot be used together")
    a.delay = max(a.delay, 1.0)
    a.detail_delay = max(a.detail_delay, 0.5)
    last = a.to_page or (a.from_page + a.pages - 1 if a.pages else 0)
    base = f"{SITE}/jobs/{quote(a.term.strip().lower().replace(' ', '-'))}"

    from playwright.sync_api import sync_playwright
    conn = common.init_db(DB_FILE)
    if not a.preview:   # one-off: older rows kept the card's totaljobs.com link; the same path on milkround.com is the same job
        moved = conn.execute("UPDATE jobs SET job_url = replace(job_url, 'https://www.totaljobs.com/job/', ?), "
                             "apply_url = replace(apply_url, 'https://www.totaljobs.com/job/', ?) WHERE source = ? AND "
                             "(job_url LIKE 'https://www.totaljobs.com/job/%' OR apply_url LIKE 'https://www.totaljobs.com/job/%')",
                             (SITE + "/job/", SITE + "/job/", SOURCE)).rowcount
        conn.commit()
        if moved:
            print(f"Changed {moved:,} stored links from totaljobs.com to the same page on milkround.com.", flush=True)
    st = {"seen": set(), "new": 0, "refreshed": 0, "total": "?"}
    code, list_done = 0, False
    if a.details_only:
        print("Milkround - job pages only", flush=True)
    else:
        print(f"Milkround - {a.term!r}, pages {a.from_page}-{last or 'end'}" + (f", limit {a.limit}" if a.limit else ""), flush=True)
    try:
        with sync_playwright() as p:
            try:
                ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
            except Exception:
                raise RuntimeError("Cannot reach Chrome. Open it with open_chrome.command (Mac) or open_chrome.bat (Windows), leave it open, then run this again.")
            tab = ctx.new_page()  # our own tab in that Chrome
            try:
                page = Checker(tab, base)
                if not a.details_only:
                    try:
                        open_base(tab, base)
                        run_list(page, conn, a, base, last, st)
                        list_done = True
                        print(f"Summary: list done: {st['new']} new, {st['refreshed']} refreshed, {len(st['seen'])} jobs read "
                              f"(site reports {st['total']}).", flush=True)
                    except Blocked as e:
                        if a.no_details or a.preview:
                            raise
                        code = 2
                        print(f"\nLIST STOPPED: {e}. The site is refusing its results pages to this browser; "
                              "going on with the job pages, which still work.", flush=True)
                if not a.no_details and not a.preview:
                    open_home(tab)
                    if read_details(page, conn, a.detail_delay, a.limit) and not code:
                        code = 1
            finally:
                try:
                    tab.close()  # close our tab only; leave the Chrome open
                except Exception:
                    pass
    except KeyboardInterrupt:
        print("\nInterrupted.")
        code = 1
    except Blocked as e:
        print(f"\nBLOCKED: {e}. Stopping without retry.", file=sys.stderr, flush=True)
        code = 2
    except Exception as e:
        print(f"\nFATAL: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        code = 1
    common.flush_seen(conn)
    if not a.preview:
        try:
            common.export_csv(conn, SOURCE, CSV_FILE)
        except PermissionError:
            print("WARNING: could not update the CSV (open in Excel?). Close it and run again.", file=sys.stderr)
    conn.close()
    if not a.details_only and not list_done:
        print(f"Summary: stopped early: {st['new']} new, {st['refreshed']} refreshed, {len(st['seen'])} jobs read "
              f"(site reports {st['total']})." + (" Preview only; nothing written." if a.preview else ""))
    sys.exit(code)


if __name__ == "__main__":
    main()
