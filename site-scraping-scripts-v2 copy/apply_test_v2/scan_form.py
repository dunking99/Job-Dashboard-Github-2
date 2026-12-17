"""Scan a form link and print every question it finds. Read only: types nothing, ticks nothing, submits nothing.

  python3 scan_form.py <link>                 every page of the form (up to 15)
  python3 scan_form.py <link> --pages 1       page 1 only
  python3 scan_form.py <link> --pages 1-3     pages 1 to 3
  python3 scan_form.py <link> --pages 2-4     pages 2 to 4 (clicks Next on page 1 first, see below)

The link opens in a new tab of the apply Chrome (port 9224). That tab is left open so you can compare it with the output.
To move from one page to the next the script clicks Next, the same button the filler uses. Clicking Next on a real site
saves that page on the site. The Next finder never clicks anything that submits, and the scan stops at a Review page.
Starting after page 1 only works if the form lets you go on with page 1 empty; if it does not, the script says so and stops.
"""
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import apply  # noqa: E402
import fillers  # noqa: E402
from fillers import engine  # noqa: E402

MAX_PAGES = 15
TEXT_KINDS = ("text", "date", "written", "combo")
DROPDOWN_KINDS = ("choice", "listbox")
TICK_KINDS = ("radio", "checkbox", "multichoice")
OPTION_KINDS = DROPDOWN_KINDS + ("radio", "multichoice")   # a single checkbox's "option" is its own label
WHAT = {
    "text": "TEXT BOX: type an answer",
    "date": "TEXT BOX (date): type an answer",
    "written": "TEXT BOX (long): type an answer",
    "combo": "TEXT BOX (with suggestions): type an answer",
    "choice": "DROPDOWN: pick one option",
    "listbox": "DROPDOWN (custom): pick one option",
    "radio": "RADIO: tick one option",
    "checkbox": "CHECKBOX: tick yes or no",
    "multichoice": "CHECKBOXES: tick any that apply",
    "file": "FILE: upload",
}


def page_range(spec):
    """(first, last) page to show. 'all' means 1 to MAX_PAGES."""
    if spec in (None, "", "all"):
        return 1, MAX_PAGES
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", spec)
    if not m:
        sys.exit(f"--pages must be 'all', a page such as 1, or a range such as 1-3 (not {spec!r})")
    first, last = int(m[1]), int(m[2] or m[1])
    if first < 1 or last < first:
        sys.exit("--pages: the page numbers must start at 1 or more and go up")
    return first, min(last, MAX_PAGES)


def unlabeled(f):
    """True when the scraper found no question text: nothing, or only the box's name or id."""
    label = (f.get("label") or "").strip()
    return len(label) < 2 or label == (f.get("name") or "")


def show_page(n, page):
    """Print every question on this page. Returns the list of questions."""
    found = engine.scan(page)
    fields = [f for f in found if not engine.SKIP_RE.search(f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", ""))]
    print(f"\n=== Page {n}: {page.url} ===")
    if len(found) > len(fields):
        print(f"  ({len(found) - len(fields)} page item(s) skipped, such as the language selector or cookie banner: the filler ignores them too)")
    if not fields:
        print("  (no questions on this page)")
    for i, f in enumerate(fields, 1):
        label = (f.get("label") or "").strip()
        req = " (required)" if f.get("req") else ""
        flag = "   <-- NO LABEL: the scraper could not read this question" if unlabeled(f) else ""
        print(f"  {i:>2}. {WHAT.get(f['kind'], f['kind'])}  |  {label or '?'}{req}{flag}")
        if f.get("opts") and f["kind"] in OPTION_KINDS:
            print("        options: " + " | ".join(str(o) for o in f["opts"]))
        if f.get("value"):
            print(f"        already has: {str(f['value'])[:60]!r}")
    return fields


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("link", help="the form's web address")
    ap.add_argument("--pages", default="all", help="all, a page (1), or a range (1-3, 2-4)")
    ap.add_argument("--cdp", default=apply.CDP, help="the apply Chrome address (default: port 9224)")
    a = ap.parse_args()
    first, last = page_range(a.pages)

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctxb = apply.connect_chrome(p, a.cdp).contexts[0]
        page = apply.open_tab(ctxb)
        print(f"Opening {a.link} in a new tab of the apply Chrome. Pages {first} to {last}.", flush=True)
        page.goto(a.link, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)

        # The platform's own module knows the way in (job advert -> Apply -> Apply Manually) and how to find Next.
        platform = apply.platform_of(a.link)
        mod = fillers.get(platform)
        if mod and hasattr(mod, "start"):
            print(f"Platform: {platform}. Going from the job advert to the form first ...", flush=True)
            ctx = {"page": page, "me": {}, "test": True}
            mod.start(page, ctx)
            page = ctx.get("page", page)
            page.wait_for_timeout(2500)
        is_review = getattr(mod, "is_review", None) or engine.looks_like_review
        find_next = getattr(mod, "find_next", None) or engine.find_next

        seen = []
        for n in range(1, last + 1):
            if is_review(page):
                print(f"\nPage {n} is a Review page. Stopping: nothing after this is a question page.")
                break
            if n >= first:
                seen += show_page(n, page)
            if n == last:
                break
            nxt, label = find_next(page)
            if nxt is None:
                print(f"\nNo Next button on page {n}: this is the last page.")
                break
            before = engine.signature(page)
            print(f"\nClicking '{label}' on page {n} (this saves page {n} on the site) ...", flush=True)
            nxt.click()
            page.wait_for_load_state("domcontentloaded")
            page.wait_for_timeout(2500)
            if engine.signature(page) == before:
                print(f"\n'{label}' did not move on from page {n}. Usually a required question is still empty. Stopping.")
                break

    kinds = [f["kind"] for f in seen]
    nolabel = sum(unlabeled(f) for f in seen)
    print(f"\nSummary: {len(seen)} questions. "
          f"{sum(k in TEXT_KINDS for k in kinds)} text boxes, "
          f"{sum(k in DROPDOWN_KINDS for k in kinds)} dropdowns, "
          f"{sum(k in TICK_KINDS for k in kinds)} radio/checkbox, "
          f"{sum(k == 'file' for k in kinds)} file uploads, "
          f"{nolabel} with no label.")


if __name__ == "__main__":
    main()
