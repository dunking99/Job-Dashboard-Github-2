"""Fetch Gradcracker listings into the shared jobs database."""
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

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}

DEFAULT_DELAY = 1.0

# --- The disciplines you mapped out ------------------------------------------
DISCIPLINES = {
    "1": {"name": "Aerospace", "slug": "aerospace", "eng": True},
    "2": {"name": "Chemical/Process", "slug": "chemical-process", "eng": True},
    "3": {"name": "Civil/Building", "slug": "civil-building", "eng": True},
    "4": {"name": "Computing/Technology", "slug": "computing-technology", "eng": False},
    "5": {"name": "Electronic/Electrical", "slug": "electronic-electrical", "eng": True},
    "6": {"name": "Maths/Business", "slug": "maths-business", "eng": False},
    "7": {"name": "Mechanical/Manufacturing", "slug": "mechanical-manufacturing", "eng": True},
    "8": {"name": "Science", "slug": "science", "eng": False},
}

# --- URL and ID helpers ------------------------------------------------------

JOB_URL_RE = re.compile(
    r"/hub/(?P<employer_id>\d+)/(?P<employer_slug>[^/]+)/"
    r"graduate-job/(?P<job_id>\d+)/(?P<job_slug>[^/?#]+)"
)
APPLY_RE = re.compile(r"/out/(?P<employer_id>\d+)/(?P<job_id>\d+)")

def job_id_from_url(url):
    match = JOB_URL_RE.search(url or "")
    if not match:
        return None
    return (match.group("job_id"), match.group("employer_id"), match.group("employer_slug"))

def clean_slug(text):
    """Turns 'West Midlands' into 'west-midlands' or 'Data Science' into 'data-science'"""
    if not text: return ""
    text = text.lower().strip()
    text = text.replace("/", "-").replace(" ", "-")
    return re.sub(r"[^a-z0-9-]", "", text)

# --- Date parsing ------------------------------------------------------------

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

def parse_deadline(text):
    if not text: return ""
    text = text.strip()
    if text.lower().startswith("ongoing"): return ""
    match = re.search(r"(?P<month>[A-Za-z]+)\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s*(?P<year>\d{4})", text)
    if not match: return ""
    month = _MONTHS.get(match.group("month").lower())
    if not month: return ""
    try:
        return datetime(int(match.group("year")), month, int(match.group("day"))).date().isoformat()
    except ValueError:
        return ""

# --- Card parsing ------------------------------------------------------------

def _text(node):
    return common.clean(node.get_text(" ", strip=True)) if node else ""

def parse_card(article):
    link = article.find("a", href=JOB_URL_RE)
    if not link: return None
    job_url = urljoin(BASE_URL, link["href"])
    ids = job_id_from_url(job_url)
    if not ids: return None
    job_id, employer_id, employer_slug = ids

    title = _text(link) or _text(article.find(["h3", "h4"]))
    card_text = article.get_text("\n", strip=True)

    def field(label):
        pattern = re.compile(
            rf"{re.escape(label)}\s*[-–—:]\s*(.+?)(?=\n\s*(?:Deadline|Salary|Location|Degree required|Starting|Disciplines)\b|\Z)",
            re.IGNORECASE | re.DOTALL,
        )
        match = pattern.search(card_text)
        return common.clean(match.group(1)) if match else ""

    salary = field("Salary")
    location = field("Location")
    
    disciplines = ""
    sub = article.find(["h3", "h4"])
    if sub and sub is not link: disciplines = _text(sub).rstrip(".")

    employer = ""
    employer_link = article.find("a", href=re.compile(r"/hub/\d+/[^/]+$"))
    if employer_link: employer = _text(employer_link)
    if not employer: employer = employer_slug.replace("-", " ").title()

    apply_link = article.find("a", href=APPLY_RE)
    apply_url = urljoin(BASE_URL, apply_link["href"]) if apply_link else ""

    return {
        "job_id": job_id, "source": SOURCE, "title": title, "company": employer,
        "location": location, "salary": salary, "description": "",
        "posted_date": "", "closing_date": parse_deadline(field("Deadline")),
        "job_url": job_url, "apply_url": apply_url or job_url,
        "raw_record": json.dumps({
            "employer_id": employer_id, "employer_slug": employer_slug,
            "disciplines": disciplines, "degree_required": field("Degree required"),
            "starting": field("Starting"), "deadline_raw": field("Deadline"),
        })
    }

def parse_listing_page(html_text):
    soup = BeautifulSoup(html_text, "html.parser")
    cards = []
    seen = set()
    for article in soup.select("article[wire\\:key]"):
        card = parse_card(article)
        if card and card["job_id"] not in seen:
            seen.add(card["job_id"])
            cards.append(card)
    return cards

# --- Interactive Wizard ------------------------------------------------------

def run():
    print("\n=========================================")
    print("      Gradcracker Job Fetcher Wizard     ")
    print("=========================================\n")

    # 1. Discipline
    print("Choose a discipline:")
    for num, data in DISCIPLINES.items():
        print(f"  {num}. {data['name']}")
    disc_choice = input("\nEnter number (default 6 for Maths/Business): ").strip() or "6"
    disc = DISCIPLINES.get(disc_choice, DISCIPLINES["6"])

    # 2. Sub-discipline (optional)
    print(f"\nSelected: {disc['name']}")
    print("Examples: 'data-science', 'fintech-finance', 'building-surveying'")
    sub_disc = clean_slug(input("Enter a sub-discipline (or press Enter to skip): "))

    # 3. Location (optional)
    print("\nExamples: 'london', 'west-midlands', 'luton'")
    location = clean_slug(input("Enter a location (or press Enter to skip): "))

    # 4. Employer (optional)
    print("\nExamples: 'barclays', 'oc-igroup', 'baesystems'")
    employer = clean_slug(input("Enter an employer (or press Enter to skip): "))

    # 5. Keyword filter (optional)
    keyword = input("\nEnter a keyword to filter the results (or press Enter to skip): ").strip().lower()

    # 6. Pages
    pages_input = input("\nHow many pages to scan? (approx 20 jobs per page) [Default: 1]: ").strip()
    pages = int(pages_input) if pages_input.isdigit() else 1

    # 7. Preview or Save
    preview_input = input("\nDo you want to just PREVIEW (P) or SAVE to database (S)? [Default: P]: ").strip().upper()
    preview = preview_input != "S"

    # Construct the URL based on your rules
    url_parts = [disc["slug"]]
    if sub_disc:
        url_parts.append(sub_disc)
    
    # The "engineering" rule you discovered
    base_job_type = "engineering-graduate-jobs" if disc["eng"] else "graduate-jobs"
    
    if sub_disc:
        url_base = f"{disc['slug']}/{sub_disc}-{base_job_type}"
    else:
        url_base = f"{disc['slug']}/{base_job_type}"

    if location:
        url_base += f"-in-{location}"
    if employer:
        url_base += f"-with-{employer}"

    print("\n-----------------------------------------")
    print(f"URL path: {url_base}")
    print(f"Keyword:  {keyword or '(none)'}")
    print(f"Pages:    {pages}")
    print(f"Mode:     {'Preview Only' if preview else 'Save to DB'}")
    print("-----------------------------------------\n")

    conn = common.init_db()
    session = requests.Session()
    new = refreshed = 0
    seen = set()

    try:
        for page in range(1, pages + 1):
            url = f"{BASE_URL}/search/{url_base}"
            if page > 1:
                url += f"?page={page}"
            
            print(f"Scanning page {page}...")
            response = session.get(url, headers=HEADERS, timeout=30)
            
            if response.status_code == 404:
                print(f"  ERROR: 404 Not Found. The URL might be invalid: {url}")
                break
                
            response.raise_for_status()
            cards = parse_listing_page(response.text)
            print(f"  Found {len(cards)} cards on this page.")

            for card in cards:
                if card["job_id"] in seen: continue
                seen.add(card["job_id"])

                if keyword:
                    haystack = " ".join(str(card.get(k, "")) for k in ("title", "company", "location")).lower()
                    if keyword not in haystack: continue

                if preview:
                    print(f"  [PREVIEW] {card['title']} — {card['company']} | {card['location']} | {card['salary']}")
                    continue

                if common.is_known(conn, SOURCE, card["job_id"]):
                    refreshed += 1
                    continue

                common.save_job(conn, card)
                new += 1
                print(f"  [+] Saved: {card['title'][:60]}")

            if page < pages: time.sleep(DEFAULT_DELAY)

    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as exc:
        print(f"\nFATAL ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
    finally:
        conn.close()

    print("\n--- Run summary ---")
    if preview:
        print(f"Preview finished. {len(seen)} unique jobs seen. No database writes.")
    else:
        print(f"New jobs saved: {new} | Already known: {refreshed}")

if __name__ == "__main__":
    run()