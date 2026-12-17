"""Bright Network connector (Jobs only: https://www.brightnetwork.co.uk/search/?content_types=jobs).

Step 1 (list):    reads the results pages (10 jobs each) and saves title, employer, location, salary, deadline.
Step 2 (details): opens each job's own page and saves the full description, the posted date and the exact closing date.
                  Only jobs without a description yet are fetched, so a re-run reads just the new ones.

It uses a real Chrome window that YOU open first (double-click open_chrome.bat): an ordinary Chrome, not one
started by a script, because the site's browser check keeps rejecting script-started Chrome. The script connects to
that window and opens a tab in it. If the site shows a browser check ("Just a moment..."), pass it yourself in that
window; the script waits and never tries to pass it. (--launch starts its own Chrome instead, as civilservice.py does.)

Apply link: logged-out visitors only get a sign-up form (Observed 5 Nov), so apply_url is the job's own Bright
Network page. The script never logs in or creates an account.

Usage:  python brightnetwork.py                     list, then details for everything missing
        python brightnetwork.py --all               no questions: everything, list only (like pressing Enter at every question)
        python brightnetwork.py --no-details        list only
        python brightnetwork.py --details-only      details only
        options: --sort recent|relevant|deadline  --limit N (jobs)  --pages N (list pages)  --delay S
"""
import argparse
import copy
import html as htmllib
import json
import math
import os
import random
import re
import sys
import time
from datetime import date, datetime
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import UNK, clean, export_csv, init_db, save_job  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "brightnetwork"
DB_FILE = os.environ.get("BRIGHTNETWORK_DB") or os.path.join(HERE, "brightnetwork.sqlite")   # BRIGHTNETWORK_DB: a test copy
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(DB_FILE)), "brightnetwork_jobs.csv")
PROFILE = os.path.join(HERE, "chrome_profile")   # only used by --launch
CDP_URL = "http://127.0.0.1:9222"                 # the Chrome opened by open_chrome.bat
SITE = "https://www.brightnetwork.co.uk"
# filter name -> (URL parameter, label in the questions). Values are the visible labels; location is lower case.
FILTERS = {"job_type": ("job_types", "Job type"), "sector": ("career_path_sectors", "Sector"),
           "subsector": ("career_path_subsector", "Sub-sector"), "location": ("location", "Location"),
           "employer": ("employers", "Employer"), "language": ("required_languages", "Required language")}


def build_url(args, offset):
    """Jobs list URL for the chosen keyword, filters (a repeated parameter = several values) and sort."""
    params = [("content_types", "jobs"), ("sort_by", args.sort)]
    if args.keyword:
        params.append(("s", args.keyword))
    for name, (param, _) in FILTERS.items():
        params += [(param, v) for v in (getattr(args, name) or [])]
    if offset:
        params.append(("offset", offset))
    return SITE + "/search/?" + urlencode(params)


PER_PAGE = 10
SORTS = {"recent": "Recently opened", "relevant": "Most relevant", "deadline": "Closing soon"}  # the site's Sort menu

# One results page: one dict per card (the site's 17 Dec 2026 design; the card order is the site's order).
CARD = 'article[data-testid="search-result"][data-kind="job"]'
LIST_JS = """cards => cards.map(c => {
  const text = e => e ? e.innerText.replace(/\\s+/g, ' ').trim() : '';
  const icon = sel => { const i = c.querySelector(sel); return i ? text(i.parentElement) : ''; };
  const b = c.querySelector('button[data-id]');
  const a = c.querySelector('a[data-testid="search-result-link"]');
  const emp = c.querySelector('a[href*="/graduate-employer-company/"]');
  const by = emp || (icon('img[alt="Locations"]') ? c.querySelector('img[alt="Locations"]').parentElement.parentElement.firstElementChild : null);
  return {oid: b ? b.dataset.id : '', title: text(c.querySelector('h2')),
          company: by && !by.querySelector('img') ? text(by) : '', employer_slug: emp ? emp.getAttribute('href') : '',
          location: icon('img[alt="Locations"]'), salary: icon('img[alt="Salary"]'), deadline: icon('img[src*="/calendar."]'),
          recent: /Recently opened/i.test(c.innerText), path: ((a && a.getAttribute('href')) || '').split('?')[0]};
})"""

# One job page: the JobPosting JSON-LD plus the labelled info-panel items (found by their HTML comment markers).
DETAIL_JS = """() => {
  const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent);
  const panel = {};
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_COMMENT);
  while (w.nextNode()) {
    const k = w.currentNode.data.trim();
    if (['Deadline', 'Published Date', 'Subsector', 'Job Type', 'Locations', 'Start Date', 'Sector'].includes(k)) {
      let n = w.currentNode.nextSibling;
      while (n && !(n.nodeType === 1 && n.innerText && n.innerText.trim())) n = n.nextSibling;
      if (n) panel[k] = n.innerText.replace(/\\s+/g, ' ').trim();
    }
  }
  // Since 23 Nov 2026 the job pages carry no JobPosting JSON-LD; the full description is in the article's collapsed
  // "See more" box (CSS-hidden, but present). Read it from there.
  let dom = '';
  const art = document.querySelector('article');
  if (art) {
    const secs = [...art.querySelectorAll('section')].filter(x => x.innerText.trim().length > 200);
    if (secs.length) dom = (secs[0].firstElementChild && secs[0].firstElementChild.innerText.trim().length > 200 ? secs[0].firstElementChild : secs[0]).innerText.trim();
  }
  return {ld, panel, dom, title: document.title, h1: (document.querySelector('h1') || {}).innerText || ''};
}"""

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def iso_from_card(text):
    """'Deadline: 29th Nov 2026' -> '2026-11-29'; 'Rolling deadline' or anything unreadable -> UNK."""
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3})[a-z]*\s+(\d{4})", text or "")
    if m and m.group(2).lower() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    return UNK


def html_to_text(raw):
    text = re.sub(r"(?i)</(p|div|li|h\d|ul|ol)>|<br\s*/?>", "\n", raw or "")
    text = htmllib.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.strip() for line in text.splitlines())).strip()


def challenge_present(page):
    """'blocked', 'challenge', or None."""
    try:
        title = page.title().lower()
    except Exception:
        return None
    if "attention required" in title:
        return "blocked"
    if "just a moment" in title or "verify you are human" in title:
        return "challenge"
    try:   # embedded Turnstile widget: title stays normal, iframe appears
        if page.locator("iframe[src*='challenges.cloudflare.com']").count() > 0:
            return "challenge"
    except Exception:
        pass
    return None


def try_click(page):
    """One attempt at the Turnstile checkbox. Returns True if a click was dispatched."""
    try:
        # The checkbox sits in a closed shadow root inside the iframe, so Playwright can't select it.
        # Use the iframe element itself and click where the checkbox is drawn (~28px from its left edge).
        # On full-page checks the iframe is inside a closed shadow root (CSS selectors can't see it), but it is
        # still in page.frames, and frame_element() reaches the iframe through the browser itself.
        box = None
        for _ in range(8):
            for fr in page.frames:
                if "challenges.cloudflare.com" in fr.url:
                    try:
                        b = fr.frame_element().bounding_box()
                    except Exception:
                        continue
                    if b and b["width"] >= 100 and b["height"] >= 30:   # not the tiny hidden stage
                        box = b
            if box:
                break
            page.wait_for_timeout(1000)
        if not box:
            print("  (debug) frames seen: " + ", ".join(f.url[:60] for f in page.frames), flush=True)
            return False
        page.wait_for_timeout(1500)   # let the widget finish drawing before we click
        box = fr.frame_element().bounding_box() or box
        # The default tab is 720px tall; if the widget sits at the bottom edge a click can land outside the page and be ignored.
        vp = page.viewport_size or {"width": 1280, "height": 720}
        if box["y"] + box["height"] > vp["height"] - 40:
            page.set_viewport_size({"width": vp["width"], "height": int(box["y"] + box["height"] + 150)})
            page.wait_for_timeout(1000)
            box = fr.frame_element().bounding_box() or box

        x = box["x"] + 21 + random.gauss(0, 1.5)
        y = box["y"] + box["height"] / 2 + random.gauss(0, 1.5)
        print(f"  (debug) iframe box {box['width']:.0f}x{box['height']:.0f} at ({box['x']:.0f},{box['y']:.0f}); clicking ({x:.0f},{y:.0f})", flush=True)
        
        # --- Approach path (human mouse movement) ---
        angle = random.uniform(0, 2 * math.pi)
        dist = random.uniform(120, 250)
        sx, sy = x + dist * math.cos(angle), y + dist * math.sin(angle)
        mx = (sx + x) / 2 + random.uniform(-30, 30)
        my = (sy + y) / 2 + random.uniform(-30, 30)
        
        for i in range(1, 26):
            t = i / 25
            e = 3 * t * t - 2 * t * t * t
            page.mouse.move((1 - e) ** 2 * sx + 2 * (1 - e) * e * mx + e * e * x,
                            (1 - e) ** 2 * sy + 2 * (1 - e) * e * my + e * e * y)
            page.wait_for_timeout(random.randint(8, 16))
            
        page.wait_for_timeout(int(random.lognormvariate(math.log(0.18), 0.4) * 1000))
        page.mouse.click(x, y)
        return True
    except Exception:
        # If the 8 seconds pass and the box never appears, fail gracefully
        return False


def wait_check(page, auto_click=False):
    """Block while a browser check is showing."""
    waited = 0
    tries = 0
    clicks = 0
    while True:
        kind = challenge_present(page)
        if kind is None:
            return
        if kind == "blocked":
            print("Site says 'Attention Required': you are blocked. Stopping.", file=sys.stderr)
            raise SystemExit(2)
            
        if auto_click:
            success = try_click(page)
            if success:
                print("Browser check detected: clicked the box; waiting...", flush=True)
                # Wait 5 seconds to see if the challenge resolves
                time.sleep(5)
                if challenge_present(page) is None:
                    return # It passed!
                else:
                    clicks += 1
                    if clicks >= 3:
                        print("Click didn't work 3 times. Switching to manual.", flush=True)
                        auto_click = False
                    else:
                        print(f"Click didn't work (widget may still be loading). Trying again ({clicks}/3)...", flush=True)
                        time.sleep(4)   # give a slow widget time to finish loading
                        continue
            else:
                tries += 1
                if tries >= 3:
                    print("Could not find the box to click. Switching to manual.", flush=True)
                    auto_click = False
                else:
                    print("Browser check detected, but box not ready. Retrying...", flush=True)
                    time.sleep(2)
                    continue
                
        if not auto_click and waited % 20 == 0:
            print("The site is showing a browser check: please pass it in the Chrome window.", flush=True)
            
        time.sleep(2)
        waited += 2
        if waited > 900:
            print("Gave up waiting for the browser check (15 minutes).", file=sys.stderr)
            raise SystemExit(2)


def to_job(row, old=None):
    """Card -> jobs row. Never wipes a description/posted date we already hold."""
    m = re.search(r"(\d+)$", row["oid"] or "")
    job_id = m.group(1) if m else None
    url = SITE + row["path"] if row["path"].startswith("/") else UNK
    old = old or {}
    return job_id, {
        "job_id": job_id, "source": SOURCE, "title": row["title"] or UNK, "company": row["company"] or UNK,
        "location": row["location"] or UNK, "salary": row["salary"] or UNK,
        "description": old.get("description") or UNK,
        "posted_date": old.get("posted_date") or UNK,
        "closing_date": old.get("closing_date") if old.get("closing_date") not in (None, UNK, "") else iso_from_card(row["deadline"]),
        "job_url": url, "apply_url": url,   # no public apply link: applying is done on Bright Network (see header)
        "raw_record": json.dumps(row, ensure_ascii=False),
    }


def read_total(page):
    m = re.search(r"of\s+([\d,]+)\s*$", (re.search(r"Showing results[^\n]*", page.inner_text("body")) or [""])[0].strip())
    return int(m.group(1).replace(",", "")) if m else 0


# The filter panels on a results page: every option is a link whose URL adds that option; its title is the label and its
# text holds the count, "Label (count) results". Sub-sectors sit in a <details> named after their sector.
FACETS_JS = r"""() => {
  const keys = ['job_types', 'career_path_sectors', 'career_path_subsector', 'location', 'employers', 'required_languages'];
  const out = {}; const tree = {};
  document.querySelectorAll('a[data-sitesearch-filter]').forEach(a => {
    const q = (a.getAttribute('href') || '').split('?')[1]; if (!q) return;
    const p = new URLSearchParams(q); const label = (a.title || '').trim(); if (!label || label === 'All') return;
    const m = a.textContent.match(/\((\d[\d,]*)\)/);
    for (const k of keys) {   // the option's own parameter is the one whose value is its label
      if (p.getAll(k).some(v => v.toLowerCase() === label.toLowerCase())) {
        (out[k] = out[k] || []).push([label, m ? parseInt(m[1].replace(/,/g, '')) : null]);
        const box = k === 'career_path_subsector' && a.closest('li > details');
        if (box) tree[label] = box.querySelector('summary').textContent.trim();
      }
    }
  });
  // top-level sectors are the <details> headings (no counts), one per sector, in the site's order
  out['career_path_sectors'] = [...document.querySelectorAll('#career_path_sectors-section li > details > summary')].map(s => [s.textContent.trim(), null]);
  const m = document.body.innerText.match(/Showing results [\d,]+ to [\d,]+ of ([\d,]+)/);
  return {total: m ? parseInt(m[1].replace(/,/g, '')) : 0, facets: out, tree};
}"""


def site_changed(what):
    print(f"Bright Network has changed their page: the scraper can't find the {what}. Nothing is wrong with your setup; "
          "the scraper needs updating.", file=sys.stderr, flush=True)
    raise SystemExit(2)


def read_facets(page, args):
    """Load the list for the choices so far and read the live total and the options with their counts."""
    page.goto(build_url(args, 0))
    wait_check(page, args.auto_click)
    page.wait_for_selector("h1", timeout=60000)
    time.sleep(1)
    return page.evaluate(FACETS_JS)


def pick(title, options, search=False):
    """Numbered list 'Label (count)' in the site's order; returns chosen labels ([] = blank = no filter)."""
    items = list(options)
    if search:   # long list: narrow by typing part of a name
        while True:
            text = input(f"{title} - blank = all, or type part of a name to search: ").strip().lower()
            if not text:
                return []
            found = [x for x in items if text in x[0].lower()]
            if found:
                items = found
                break
            print("  No match, try again.")
    print(f"{title}:")
    for number, (label, count) in enumerate(items, start=1):
        print(f"  {number:>3}. {label}" + (f" ({count})" if count is not None else ""))
    while True:
        answer = input("Pick one or several (e.g. 1,3), 'all' = every one listed, blank = no filter: ").strip().lower()
        if not answer:
            return []
        if answer == "all":
            return [label for label, _ in items]
        try:
            numbers = [int(x) for x in answer.replace(",", " ").split()]
            if numbers and all(1 <= n <= len(items) for n in numbers):
                return [items[n - 1][0] for n in dict.fromkeys(numbers)]
        except ValueError:
            pass
        print(f"  Type numbers between 1 and {len(items)}.")


def wizard(page, args):
    """Terminal question flow (plain `python brightnetwork.py`). Each list shows live counts for the choices so far."""
    args.keyword = input("Search term (blank = none): ").strip()
    for name in ("job_type", "sector", "subsector", "location", "employer", "language"):
        param, title = FILTERS[name]
        data = read_facets(page, args)
        print(f"\n{data['total']} results so far.")
        options = data["facets"].get(param, [])
        if name == "subsector" and data["tree"]:   # only the sub-sectors of the sectors already chosen
            chosen = args.sector
            if chosen:
                options = [o for o in options if data["tree"].get(o[0], "").lower() in {c.lower() for c in chosen}]
        if not options:
            print(f"{title}: nothing to choose here.")
            continue
        picked = pick(title, options, search=name in ("location", "employer"))
        setattr(args, name, [v.lower() if name == "location" else v for v in picked])
    print("\nWhich list order?\n  1. Most relevant (the site's default)\n  2. Recently opened\n  3. Closing soon")
    args.sort = {"2": "recent", "3": "deadline"}.get(input("Type 1-3 (Enter = Most relevant): ").strip(), "relevant")
    data = read_facets(page, args)
    print(f"\n{data['total']} results match your choices.")
    while True:
        answer = input("How many jobs do you want to scrape? (number, blank = all): ").strip()
        if not answer:
            break
        if answer.isdigit() and int(answer) > 0:
            args.limit = int(answer)
            break
        print("  Type a number, or press Enter for all.")
    if input("Also fetch full descriptions and exact dates for them now? (y = yes, Enter = list only): ").strip().lower() == "y":
        args.no_details = False
    else:
        args.no_details = True


RESULT_CAP = 1000   # the site answers HTTP 400 ("Oops") for offset 1000 and above (Observed 5 Nov): any one search stops at 1000 results
SLICE_BY = ("job_type", "sector", "subsector", "location")   # how a search over 1000 results is split into smaller ones


def read_slice(page, conn, args, state):
    """Read one search (keyword + filters + sort in args), at most RESULT_CAP results. Returns the set of job ids it listed."""
    ids = set()
    page.goto(build_url(args, 0))
    wait_check(page, args.auto_click)
    page.wait_for_selector("h1", timeout=60000)
    total = read_total(page)
    if total == 0:
        return ids
    n_pages = math.ceil(min(total, RESULT_CAP) / PER_PAGE)
    if args.pages:
        n_pages = min(n_pages, args.pages)
    for n in range(1, n_pages + 1):
        if n > 1:
            page.goto(build_url(args, (n - 1) * PER_PAGE))
            wait_check(page, args.auto_click)
        try:
            page.wait_for_selector(CARD, timeout=15000)
        except PlaywrightTimeout:
            wait_check(page, args.auto_click)
            site_changed("jobs on the results page")
        rows = page.eval_on_selector_all(CARD, LIST_JS)
        for row in rows:
            job_id, _ = to_job(row)
            if not job_id:
                continue
            ids.add(job_id)
            if job_id in state["seen"]:
                continue   # already read in another slice
            if args.limit and state["number"] >= args.limit:
                return ids
            old = conn.execute("SELECT description, posted_date, closing_date, raw_record FROM jobs WHERE source = ? AND job_id = ?",
                               (SOURCE, job_id)).fetchone()
            old = dict(zip(("description", "posted_date", "closing_date", "raw_record"), old)) if old else None
            _, job = to_job(row, old)
            # keep what earlier runs stored in raw_record (the job page's info panel) and stamp the filters this search used
            try:
                prev = json.loads((old or {}).get("raw_record") or "{}")
            except ValueError:
                prev = {}
            raw = json.loads(job["raw_record"])
            for k in ("detail", "list_job_type", "list_sector"):
                if prev.get(k):
                    raw[k] = prev[k]
            if len(args.job_type or []) == 1:   # a search for exactly one job type: every result is of that type
                raw["list_job_type"] = args.job_type[0]
            if len(args.sector or []) == 1:
                raw["list_sector"] = args.sector[0]
            job["raw_record"] = json.dumps(raw, ensure_ascii=False)
            save_job(conn, job)
            state["seen"].add(job_id)
            state["number"] += 1
            state["new"] += old is None
            print(f"  {state['number']:>5}. [{'refreshed' if old else 'new'}] {job['title']} - {job['company']}", flush=True)
        state["pages"] += 1
        print(f"[{state['number']}/{state['want']}] list page {n}/{n_pages} of this search", flush=True)
        if args.limit and state["number"] >= args.limit:
            return ids
        time.sleep(args.delay)
    return ids


def run_search(page, conn, args, state, depth=0):
    """Read everything that matches args. Over RESULT_CAP results the search is split by the next filter (job type,
    sector, sub-sector, location), each part read separately; anything still missing is looked for with the other sorts."""
    data = read_facets(page, args)
    total = data["total"]
    if total > RESULT_CAP and not data["facets"].get("job_types"):
        site_changed("search filters")
    if depth == 0:
        state["total"] = total
        state["want"] = min(total, args.limit) if args.limit else total
        print(f"Site reports {total} jobs for your choices.", flush=True)
    if total <= RESULT_CAP:
        if args.plan:   # --plan: show the split, read nothing
            chosen = "; ".join(f"{FILTERS[n][1]} = {', '.join(getattr(args, n))}" for n in FILTERS if getattr(args, n)) or "everything"
            print(f"  one search of {total} jobs: {chosen}", flush=True)
            state["plan_total"] = state.get("plan_total", 0) + total
            return set()
        return read_slice(page, conn, args, state)
    ids = set()
    for name in SLICE_BY:
        if getattr(args, name):
            continue
        param = FILTERS[name][0]
        options = [o for o in data["facets"].get(param, []) if o[1] != 0]
        if name == "subsector" and args.sector:
            options = [o for o in options if data["tree"].get(o[0], "").lower() in {c.lower() for c in args.sector}]
        if not options:
            continue
        print(f"{total} jobs is over the site's {RESULT_CAP}-result limit: splitting by {FILTERS[name][1].lower()} "
              f"({len(options)} parts).", flush=True)
        for label, _ in options:
            part = copy.copy(args)
            setattr(part, name, [label.lower() if name == "location" else label])
            ids |= run_search(page, conn, part, state, depth + 1)
            if args.limit and state["number"] >= args.limit:
                return ids
        break
    else:
        print(f"No more filters to split by: only the first {RESULT_CAP} of {total} can be read for this part.", flush=True)
    if args.plan:
        return ids
    if len(ids) < total and not (args.limit and state["number"] >= args.limit):   # some jobs sit in no part: try the other sorts
        for other in SORTS:
            if other == args.sort:
                continue
            extra = copy.copy(args)
            extra.sort = other
            ids |= read_slice(page, conn, extra, state)
            if len(ids) >= total:
                break
    if len(ids) < total:
        print(f"WARNING: {len(ids)} of {total} jobs found for this part ({total - len(ids)} not reachable by the filters).", flush=True)
    return ids


def scrape_list(page, conn, args):
    state = {"seen": set(), "new": 0, "number": 0, "pages": 0, "total": 0, "want": 0}
    if args.newest:   # one search, newest first, no splitting by sector: just the first --pages pages
        args.sort = args.sort or "recent"
        args.pages = args.pages or 10
        state["total"] = state["want"] = args.pages * PER_PAGE
        print(f"Newest-only: reading the first {args.pages} pages ({args.pages * PER_PAGE} jobs) sorted {SORTS[args.sort]}, no splitting.", flush=True)
        read_slice(page, conn, args, state)
        return list(state["seen"]), state["new"], state["pages"], state["total"]
    run_search(page, conn, args, state)
    if args.plan:
        print(f"Plan: the searches above add up to {state.get('plan_total', 0)} jobs against {state['total']} on the site "
              "(a job in two sectors is counted twice).", flush=True)
    return list(state["seen"]), state["new"], state["pages"], state["total"]


def scrape_details(page, conn, args):
    # job pages still needed: no description yet, or no employer name (513 jobs on 23 Nov: their list card had no employer
    # link because the employer has no profile page on the site, but the job page names it)
    todo = conn.execute("SELECT job_id, title, job_url, company FROM jobs WHERE source = ? AND (description IS NULL OR "
                        "description = ? OR company IS NULL OR trim(company) IN ('', ?)) AND job_url LIKE 'http%' ORDER BY rowid",
                        (SOURCE, UNK, UNK)).fetchall()
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} job pages to read.", flush=True)
    failed = 0
    for n, (job_id, title, url, company) in enumerate(todo, 1):
        try:
            page.goto(url)
            wait_check(page, args.auto_click)
            d = page.evaluate(DETAIL_JS)
            posting = None
            for raw in d["ld"]:
                try:
                    obj = json.loads(raw)
                except ValueError:
                    continue
                for o in (obj if isinstance(obj, list) else [obj]):
                    if isinstance(o, dict) and o.get("@type") == "JobPosting":
                        posting = o
            if posting and len(html_to_text(posting.get("description"))) >= 30:
                text = html_to_text(posting["description"])
                page_title, valid, posted = posting.get("title"), (posting.get("validThrough") or "")[:10], (posting.get("datePosted") or "")[:10]
                extra = {"employmentType": posting.get("employmentType"), "datePosted": posting.get("datePosted")}
            elif len(d.get("dom") or "") >= 100:   # no JSON-LD: description, dates and title come from the visible page
                text = d["dom"]
                page_title = d["h1"]
                dl, pd_ = iso_from_card(d["panel"].get("Deadline")), iso_from_card(d["panel"].get("Published Date"))
                valid, posted = ("" if dl == UNK else dl), ("" if pd_ == UNK else pd_)
                extra = {"employmentType": d["panel"].get("Job Type"), "datePosted": posted or None, "source": "page text"}
            else:
                raise ValueError("no description on the page (expired or changed?)")
            same = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())   # letters and digits only: the page can differ by a dash or a line break
            if title and page_title and same(page_title) != same(title):
                raise ValueError(f"page is a different job: {page_title[:50]!r}")
            org = (posting or {}).get("hiringOrganization")
            page_company = (org.get("name") if isinstance(org, dict) else "") or ""
            if not page_company:   # the tab title is "<job title> - <employer> | Bright Network"
                m = re.search(r" - (.+?) \| Bright Network\s*$", d.get("title") or "")
                page_company = m.group(1).strip() if m else ""
            page_company = htmllib.unescape(page_company).strip()
            row = conn.execute("SELECT raw_record FROM jobs WHERE source = ? AND job_id = ?", (SOURCE, job_id)).fetchone()
            raw = json.loads(row[0]) if row else {}
            raw["detail"] = {"panel": d["panel"], "validThrough": valid or None, "company": page_company or None, **extra}
            conn.execute("UPDATE jobs SET description = ?, posted_date = CASE WHEN ? != '' THEN ? ELSE posted_date END, "
                         "closing_date = CASE WHEN ? != '' THEN ? ELSE closing_date END, "
                         "company = CASE WHEN (company IS NULL OR trim(company) IN ('', ?)) AND ? != '' THEN ? ELSE company END, "
                         "raw_record = ? WHERE source = ? AND job_id = ?",
                         (text, posted, posted, valid, valid, UNK, page_company, page_company,
                          json.dumps(raw, ensure_ascii=False), SOURCE, job_id))
            conn.commit()
            print(f"[{n}/{len(todo)}] {job_id} {title[:60]} - {(company if company and company != UNK else '') or page_company or '(employer not named)'}", flush=True)
        except Exception as e:   # leave the job without a description; the next run tries it again
            failed += 1
            print(f"[{n}/{len(todo)}] {job_id} {title[:60]} - {company} FAILED: {e}", flush=True)
        time.sleep(args.delay)
    return len(todo) - failed, failed


def main():
    ap = argparse.ArgumentParser(description="Fetch Bright Network jobs into brightnetwork.sqlite.")
    ap.add_argument("--all", action="store_true",
                    help="skip the questions and press Enter for all of them: no search term, no filters, Most relevant, every job, list only")
    ap.add_argument("--sort", choices=list(SORTS), default=None, help="the site's Sort menu: recent, relevant, deadline")
    ap.add_argument("--pages", type=int, default=0, help="list pages to read (10 jobs each), 0 = all")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many jobs, 0 = all")
    ap.add_argument("--delay", type=float, default=1.5, help="seconds between page loads (can only be raised)")
    ap.add_argument("--newest", action="store_true", help="only the newest --pages pages (default 10), one search, no splitting by sector")
    ap.add_argument("--plan", action="store_true", help="only show how the jobs would be split into searches; read nothing")
    ap.add_argument("--no-details", action="store_true", help="list only")
    ap.add_argument("--details-only", action="store_true", help="skip the list")
    ap.add_argument("--keyword", default="", help="search term (the site's search box)")
    for name, (_, title) in FILTERS.items():
        ap.add_argument("--" + name.replace("_", "-"), action="append", help=f"{title}: exact visible name; repeat to include several")
    ap.add_argument("--launch", action="store_true", help="start the script's own Chrome instead of using open_chrome.bat's")
    ap.add_argument("--auto-click", action="store_true",
                help="try clicking the Turnstile checkbox once before falling back to manual")
    args = ap.parse_args()
    args.delay = max(args.delay, 1.5)
    args.sort = args.sort or ("relevant" if args.all else "recent")   # --all = the Enter answer to the order question
    if args.all and not args.details_only:
        args.no_details = True   # the Enter answer to "fetch descriptions now?" is no (run --details-only afterwards)
    global PlaywrightTimeout
    from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright

    conn = init_db(DB_FILE)
    code, new, seen, total = 0, 0, [], 0
    with sync_playwright() as p:
        if args.launch:
            ctx = p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=False)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
        else:
            try:
                ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
            except Exception:
                print("Could not find the Chrome window. Double-click open_chrome.bat in this folder first, "
                      "leave that window open, then run this again.", file=sys.stderr)
                conn.close()
                sys.exit(2)
            page = ctx.new_page()   # a new tab in your Chrome
        try:
            if len(sys.argv) == 1 and sys.stdin.isatty():   # plain `python brightnetwork.py` in a terminal: ask the questions
                wizard(page, args)
            if not args.details_only:
                seen, new, _, total = scrape_list(page, conn, args)
                export_csv(conn, SOURCE, CSV_FILE)
                print(f"Summary: list done, {len(seen)} read of {total} on the site, {new} new.", flush=True)
            if not args.no_details:
                ok, failed = scrape_details(page, conn, args)
                export_csv(conn, SOURCE, CSV_FILE)
                print(f"Summary: details done, {ok} read, {failed} failed (retried next run).", flush=True)
                code = 1 if failed else 0
        except (KeyboardInterrupt, EOFError):
            print("\nCancelled.")
            code = 1
        except SystemExit as e:
            code = e.code or 1
        except PermissionError:
            print("WARNING: could not update the CSV (is it open in Excel?). The jobs are safe in the sqlite file.", file=sys.stderr)
        except Exception as e:
            print(f"FATAL: {type(e).__name__}: {e}", file=sys.stderr)
            code = 1
        finally:
            try:   # whatever happened above, the stored jobs must reach the CSV
                export_csv(conn, SOURCE, CSV_FILE)
            except Exception as e:
                print(f"WARNING: could not update the CSV ({type(e).__name__}); the jobs are safe in the sqlite file. "
                      "If the CSV is open in Excel, close it and run again.", file=sys.stderr)
            if args.launch:
                ctx.close()
            else:
                page.close()   # close only our tab; your Chrome stays open
            conn.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
