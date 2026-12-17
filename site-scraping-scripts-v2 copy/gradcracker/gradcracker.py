"""Fetch Gradcracker listings into the shared jobs database.

Gradcracker is server-rendered: the listing page already contains title,
employer, salary, location, deadline, degree requirement and start date.
A detail fetch is optional (use --with-details) and only adds the full
description; the canonical apply link is present on the card as a /out/
redirect.

Usage:
    python gradcracker.py "software" --discipline computing
    python gradcracker.py "" --discipline all-disciplines --pages 3
    python gradcracker.py "finance" --discipline all-disciplines --list-results
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402


SOURCE = "gradcracker"
BASE_URL = "https://www.gradcracker.com"

# The search URL is /search/{discipline}/{role-slug}.  "all-disciplines" and
# "graduate-jobs" are the broad defaults; narrower slugs exist (e.g.
# "computing", "engineering-graduate-jobs", "finance-graduate-jobs").
DEFAULT_DISCIPLINE = "all-disciplines"
DEFAULT_ROLE = "graduate-jobs"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}

DEFAULT_DELAY = 1.0
DEFAULT_MAX_NEW = 100


# --- URL and ID helpers ------------------------------------------------------

JOB_URL_RE = re.compile(
    r"/hub/(?P<employer_id>\d+)/(?P<employer_slug>[^/]+)/"
    r"graduate-job/(?P<job_id>\d+)/(?P<job_slug>[^/?#]+)"
)
APPLY_RE = re.compile(r"/out/(?P<employer_id>\d+)/(?P<job_id>\d+)")


def job_id_from_url(url):
    """Return (job_id, employer_id, employer_slug) or None."""
    match = JOB_URL_RE.search(url or "")
    if not match:
        return None
    return (
        match.group("job_id"),
        match.group("employer_id"),
        match.group("employer_slug"),
    )


# --- Date parsing ------------------------------------------------------------

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}


def parse_deadline(text):
    """'12pm, November 6th, 2026' -> '2026-11-06'; 'Ongoing' -> ''."""
    if not text:
        return ""
    text = text.strip()
    if text.lower().startswith("ongoing"):
        return ""

    match = re.search(
        r"(?P<month>[A-Za-z]+)\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s*(?P<year>\d{4})",
        text,
    )
    if not match:
        return ""
    month = _MONTHS.get(match.group("month").lower())
    if not month:
        return ""
    try:
        return datetime(
            int(match.group("year")), month, int(match.group("day"))
        ).date().isoformat()
    except ValueError:
        return ""


def parse_start_date(text):
    """Start date is free text ('September 2027', 'July or September 2027').
    Store as-is rather than forcing ISO, because it is often a range."""
    return common.clean(text) if text else ""


# --- Card parsing ------------------------------------------------------------

def _text(node):
    return common.clean(node.get_text(" ", strip=True)) if node else ""


def parse_card(article):
    """Parse one <article wire:key> job card into a dict."""
    link = article.find("a", href=JOB_URL_RE)
    if not link:
        return None
    job_url = urljoin(BASE_URL, link["href"])
    ids = job_id_from_url(job_url)
    if not ids:
        return None
    job_id, employer_id, employer_slug = ids

    # Title: usually the link text, but fall back to a heading inside the card.
    title = _text(link) or _text(article.find(["h3", "h4"]))

    # The card lays out meta as "Label - Value" pairs.  Walk the text once and
    # pick out each labelled field; this is more robust than relying on a
    # specific wrapper class per field.
    card_text = article.get_text("\n", strip=True)

    def field(label):
        # Match "Label - value" possibly spanning a newline.
        pattern = re.compile(
            rf"{re.escape(label)}\s*[-–—:]\s*(.+?)(?=\n\s*(?:Deadline|Salary|"
            rf"Location|Degree required|Starting|Disciplines)\b|\Z)",
            re.IGNORECASE | re.DOTALL,
        )
        match = pattern.search(card_text)
        return common.clean(match.group(1)) if match else ""

    deadline_raw = field("Deadline")
    salary = field("Salary")
    location = field("Location")
    degree_required = field("Degree required")
    starting_raw = field("Starting")

    # Disciplines sit in the <h3>/sub-line just below the title, often as
    # "### Chemistry, Materials, Nuclear, Chemical."
    disciplines = ""
    sub = article.find(["h3", "h4"])
    if sub and sub is not link:
        disciplines = _text(sub).rstrip(".")

    # Employer name: prefer the visible text, fall back to the slug.
    employer = ""
    employer_link = article.find("a", href=re.compile(r"/hub/\d+/[^/]+$"))
    if employer_link:
        employer = _text(employer_link)
    if not employer:
        employer = employer_slug.replace("-", " ").title()

    # Apply link: /out/{employer_id}/{job_id}
    apply_link = article.find("a", href=APPLY_RE)
    apply_url = urljoin(BASE_URL, apply_link["href"]) if apply_link else ""

    return {
        "job_id": job_id,
        "source": SOURCE,
        "title": title,
        "company": employer,
        "location": location,
        "salary": salary,
        "description": "",  # filled by detail fetch if enabled
        "posted_date": "",  # Gradcracker does not expose a posting date on the card
        "closing_date": parse_deadline(deadline_raw),
        "job_url": job_url,
        "apply_url": apply_url or job_url,
        "raw_record": {
            "employer_id": employer_id,
            "employer_slug": employer_slug,
            "disciplines": disciplines,
            "degree_required": degree_required,
            "starting": parse_start_date(starting_raw),
            "deadline_raw": deadline_raw,
        },
    }


def parse_listing_page(html_text):
    """Return every card on a Gradcracker search page."""
    soup = BeautifulSoup(html_text, "html.parser")
    cards = []
    seen = set()
    for article in soup.select("article[wire\\:key]"):
        card = parse_card(article)
        if card and card["job_id"] not in seen:
            seen.add(card["job_id"])
            cards.append(card)
    return cards


# --- Optional detail fetch ---------------------------------------------------

def fetch_detail(session, card):
    """Fetch the job detail page and extract the description body."""
    try:
        response = session.get(card["job_url"], headers=HEADERS, timeout=30)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"    [warn] detail fetch failed for {card['job_id']}: {exc}")
        return ""
    soup = BeautifulSoup(response.text, "html.parser")
    body = soup.select_one(".body-content")
    return common.clean(body.get_text(" ", strip=True)) if body else ""


# --- Search page fetch -------------------------------------------------------

def build_search_url(discipline, role, page):
    url = f"{BASE_URL}/search/{discipline}/{role}"
    if page > 1:
        url += f"?page={page}"
    return url


def fetch_listing_page(session, url):
    response = session.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


# --- Main --------------------------------------------------------------------

def run(keywords, discipline, role, pages, max_new, delay, with_details, preview, list_results):
    conn = common.init_db()
    session = requests.Session()

    keyword_filter = (keywords or "").strip().lower()
    new = refreshed = 0
    seen = set()

    print(f"Gradcracker — discipline={discipline!r}, role={role!r}, pages={pages}")
    if keyword_filter:
        print(f"  Keyword filter: {keyword_filter!r}")

    try:
        for page in range(1, pages + 1):
            url = build_search_url(discipline, role, page)
            print(f"  Page {page}: {url}")
            html_text = fetch_listing_page(session, url)
            cards = parse_listing_page(html_text)
            print(f"    {len(cards)} cards")

            if list_results:
                for index, card in enumerate(cards, 1):
                    print(
                        f"      {index:>3}. {card['title']} — {card['company']} "
                        f"| {card['location']} | {card['salary']} "
                        f"| closes: {card['closing_date'] or 'rolling'}"
                    )

            for card in cards:
                if card["job_id"] in seen:
                    continue
                seen.add(card["job_id"])

                if keyword_filter:
                    haystack = " ".join(
                        str(card.get(k, "")) for k in ("title", "company", "location")
                    ).lower()
                    if keyword_filter not in haystack:
                        continue

                if preview:
                    continue

                if common.is_known(conn, SOURCE, card["job_id"]):
                    refreshed += 1
                    continue

                if max_new is not None and new >= max_new:
                    break

                if with_details:
                    card["description"] = fetch_detail(session, card)
                    time.sleep(delay)

                common.save_job(conn, card)
                new += 1
                print(f"    + {card['title'][:60]} @ {card['company'][:40]}")

            if len(cards) < 1 or page >= pages:
                break
            time.sleep(delay)

    except KeyboardInterrupt:
        print("\nInterrupted.")
    except requests.RequestException as exc:
        print(f"\nFATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        conn.close()
        sys.exit(1)

    conn.close()
    print("\n--- Gradcracker run summary ---")
    if preview:
        print(f"Preview only: {len(seen)} unique cards seen; no DB writes.")
    else:
        print(f"New jobs saved: {new}   Already known (skipped): {refreshed}")


def main():
    parser = argparse.ArgumentParser(
        description="Fetch Gradcracker graduate roles into the shared jobs table."
    )
    parser.add_argument("keywords", nargs="?", default="", help="optional keyword filter")
    parser.add_argument("--discipline", default=DEFAULT_DISCIPLINE,
                        help=f"discipline slug (default: {DEFAULT_DISCIPLINE})")
    parser.add_argument("--role", default=DEFAULT_ROLE,
                        help=f"role slug (default: {DEFAULT_ROLE})")
    parser.add_argument("--pages", type=int, default=1, help="pages to fetch (default: 1)")
    parser.add_argument("--max-new", type=int, default=DEFAULT_MAX_NEW,
                        help=f"cap new jobs per run (default: {DEFAULT_MAX_NEW})")
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY,
                        help=f"seconds between page/detail requests (default: {DEFAULT_DELAY})")
    parser.add_argument("--with-details", action="store_true",
                        help="fetch each job's detail page for the full description")
    parser.add_argument("--preview", action="store_true",
                        help="parse and report but do not write to the database")
    parser.add_argument("--list-results", action="store_true",
                        help="print every parsed card for comparison with the site")
    args = parser.parse_args()

    if args.pages < 1:
        parser.error("--pages must be at least 1")

    run(
        keywords=args.keywords,
        discipline=args.discipline,
        role=args.role,
        pages=args.pages,
        max_new=args.max_new,
        delay=args.delay,
        with_details=args.with_details,
        preview=args.preview,
        list_results=args.list_results,
    )


if __name__ == "__main__":
    main()