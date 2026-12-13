"""Fetch Gradcracker listings into the shared jobs database."""
import json
import math
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

SOURCE = "gradcracker"
BASE_URL = "https://www.gradcracker.com"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}
DEFAULT_DELAY = 1.0

# --- Helpers -----------------------------------------------------------------

def clean_slug(text):
    if not text: return ""
    text = text.lower().strip().replace("/", "-").replace(" ", "-")
    return re.sub(r"[^a-z0-9-]", "", text)

def get_live_filters(session):
    """Fetches the Gradcracker homepage and extracts the exact menu options."""
    print("Fetching latest filters from Gradcracker...")
    url = f"{BASE_URL}/search/all-disciplines/graduate-jobs"
    r = session.get(url, headers=HEADERS, timeout=30)
    soup = BeautifulSoup(r.text, "html.parser")
    
    disciplines = {}
    locations = {}
    
    # 1. Extract Disciplines
    # Gradcracker puts these under a specific header
    try:
        disc_header = soup.find(string=re.compile(r"JOBS ACCEPTING", re.I))
        if disc_header:
            disc_list = disc_header.find_next("ul")
            for li in disc_list.find_all("li"):
                label = li.find("label")
                if label:
                    text = label.get_text(strip=True).split('\n')[0].strip()
                    # Clean up counts (e.g. "Computing/Technology 723" -> "Computing/Technology")
                    name = re.sub(r"\d+$", "", text).strip()
                    slug = clean_slug(name)
                    is_eng = name.lower() in ["aerospace", "chemical/process", "civil/building", "electronic/electrical", "mechanical/manufacturing"]
                    disciplines[str(len(disciplines)+1)] = {"name": name, "slug": slug, "eng": is_eng}
    except Exception:
        pass

    # 2. Extract Locations
    try:
        loc_header = soup.find(string=re.compile(r"REGION/CITY", re.I))
        if loc_header:
            loc_list = loc_header.find_next("ul")
            for li in loc_list.find_all("li"):
                label = li.find("label")
                if label:
                    text = label.get_text(strip=True).split('\n')[0].strip()
                    name = re.sub(r"\d+$", "", text).strip()
                    slug = clean_slug(name)
                    # Check for sub-locations
                    subs = []
                    sub_ul = li.find("ul")
                    if sub_ul:
                        for sub_li in sub_ul.find_all("li"):
                            sub_label = sub_li.find("label")
                            if sub_label:
                                sub_text = sub_label.get_text(strip=True).split('\n')[0].strip()
                                subs.append(re.sub(r"\d+$", "", sub_text).strip())
                    locations[str(len(locations)+1)] = {"name": name, "slug": slug, "subs": subs}
    except Exception:
        pass

    return disciplines, locations

def pick_from_menu(title, options_dict, allow_all=True):
    if not options_dict:
        return None
    print(f"\n--- {title} ---")
    for k, v in options_dict.items():
        name = v if isinstance(v, str) else v["name"]
        print(f"  {k}. {name}")
    prompt = "\nSelect a number" + (" (or press Enter for All): " if allow_all else ": ")
    choice = input(prompt).strip()
    if not choice and allow_all:
        return None
    return options_dict.get(choice)

# --- Scraping Logic ----------------------------------------------------------

JOB_URL_RE = re.compile(r"/hub/(?P<employer_id>\d+)/(?P<employer_slug>[^/]+)/graduate-job/(?P<job_id>\d+)/(?P<job_slug>[^/?#]+)")
APPLY_RE = re.compile(r"/out/(?P<employer_id>\d+)/(?P<job_id>\d+)")

def parse_deadline(text):
    if not text: return ""
    text = text.strip()
    if text.lower().startswith("ongoing"): return ""
    match = re.search(r"(?P<month>[A-Za-z]+)\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s*(?P<year>\d{4})", text)
    if not match: return ""
    months = {"january":1, "february":2, "march":3, "april":4, "may":5, "june":6, "july":7, "august":8, "september":9, "october":10, "november":11, "december":12}
    month = months.get(match.group("month").lower())
    if not month: return ""
    try:
        return datetime(int(match.group("year")), month, int(match.group("day"))).date().isoformat()
    except ValueError:
        return ""

def parse_card(article):
    link = article.find("a", href=JOB_URL_RE)
    if not link: return None
    job_url = urljoin(BASE_URL, link["href"])
    match = JOB_URL_RE.search(job_url)
    if not match: return None
    job_id, employer_id, employer_slug = match.group("job_id"), match.group("employer_id"), match.group("employer_slug")

    title = common.clean(link.get_text(" ", strip=True)) or common.clean(article.find(["h3", "h4"]).get_text(strip=True))
    
    card_text = article.get_text("\n", strip=True)
    lines = [line.strip() for line in card_text.split('\n') if line.strip()]
    data = {"Deadline": "", "Salary": "", "Location": "", "Degree required": "", "Starting": ""}
    
    current_key = None
    for line in lines:
        if line in data:
            current_key = line
        elif current_key:
            if line in ["View Job", "Add to Shortlist"] or "Follow this employer" in line:
                current_key = None
            else:
                if data[current_key]:
                    data[current_key] += " " + line
                else:
                    data[current_key] = line

    employer = employer_slug.replace("-", " ").title()
    apply_link = article.find("a", href=APPLY_RE)
    apply_url = urljoin(BASE_URL, apply_link["href"]) if apply_link else ""

    return {
        "job_id": job_id, "source": SOURCE, "title": title, "company": employer,
        "location": data["Location"] or "", "salary": data["Salary"] or "", "description": "",
        "posted_date": "", "closing_date": parse_deadline(data["Deadline"]),
        "job_url": job_url, "apply_url": apply_url or job_url,
        "raw_record": json.dumps({"employer_id": employer_id, "degree_required": data["Degree required"], "starting": data["Starting"]})
    }

# --- Wizard ------------------------------------------------------------------

def run():
    session = requests.Session()
    
    print("\n=========================================")
    print("      Gradcracker Job Fetcher Wizard     ")
    print("=========================================\n")
    
    print("1. Scrape EVERYTHING (All disciplines, locations, employers)")
    print("2. Build a SPECIFIC search (Discipline, Location, Employer)")
    mode = input("\nChoice [Default: 2]: ").strip() or "2"

    disc_obj, sub_disc_slug = None, ""
    loc_obj, sub_loc_slug = None, ""
    employer_slug = ""

    # Dynamically fetch the menus from the website itself!
    live_disciplines, live_locations = get_live_filters(session)

    if mode == "2":
        disc_obj = pick_from_menu("Discipline", live_disciplines)
        if disc_obj:
            # If you want sub-disciplines, I would need to fetch those too, 
            # but this gets you the main ones.
            pass
        
        loc_obj = pick_from_menu("Location", live_locations)
        if loc_obj and loc_obj["subs"]:
            sub_options = {str(i+1): s for i, s in enumerate(loc_obj["subs"])}
            sub_choice = pick_from_menu("Sub-Location", sub_options)
            if sub_choice:
                sub_loc_slug = clean_slug(sub_choice)

        employer_input = input("\nEmployer (leave blank to skip): ").strip()
        if employer_input:
            employer_slug = clean_slug(employer_input)

    # Construct URL
    if not disc_obj:
        url_base = "all-disciplines/graduate-jobs"
    else:
        job_type = "engineering-graduate-jobs" if disc_obj["eng"] else "graduate-jobs"
        url_base = f"{disc_obj['slug']}/{sub_disc_slug + '-' if sub_disc_slug else ''}{job_type}"
    
    if loc_obj:
        loc_slug = sub_loc_slug if sub_loc_slug else loc_obj["slug"]
        url_base += f"-in-{loc_slug}"
    
    if employer_slug:
        url_base += f"-with-{employer_slug}"

    print("\nFetching search results to calculate totals...")
    url = f"{BASE_URL}/search/{url_base}"
    response = session.get(url, headers=HEADERS, timeout=30)
    
    if response.status_code == 404:
        print(f"\nERROR: 404 Not Found. The combination of filters you chose doesn't exist on the site.")
        return

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("article[wire\\:key]")
    
    if not cards:
        print("\nNo jobs found for this search.")
        return

    total_jobs = 0
    job_match = re.search(r"([\d,]+)\s+Graduate Opportunities", soup.text)
    if job_match:
        total_jobs = int(job_match.group(1).replace(",", ""))
    else:
        total_jobs = len(cards) 

    total_pages = 1
    for a in soup.find_all("a", href=re.compile(r"\?page=\d+")):
        m = re.search(r"\?page=(\d+)", a["href"])
        if m: total_pages = max(total_pages, int(m.group(1)))

    print(f"\nFound {total_jobs:,} jobs across {total_pages} pages.")
    
    limit_input = input("How many pages to scan? (e.g. '3', '50J' for 50 jobs, or Enter for ALL): ").strip().upper()
    
    max_pages = total_pages
    max_jobs = None
    
    if limit_input.endswith("J"):
        try:
            max_jobs = int(limit_input[:-1])
            max_pages = math.ceil(max_jobs / 20) + 1 
        except ValueError: pass
    elif limit_input.isdigit():
        max_pages = int(limit_input)

    preview_input = input("Do you want to PREVIEW (P) or SAVE (S)? [Default: P]: ").strip().upper()
    preview = preview_input != "S"

    print("\n-----------------------------------------")
    print(f"Mode: {'Preview Only' if preview else 'Save to DB'}")
    print(f"Limit: {max_jobs if max_jobs else max_pages} {'Jobs' if max_jobs else 'Pages'}")
    print("-----------------------------------------\n")

    conn = common.init_db()
    new_saved = 0
    seen_ids = set()

    try:
        for page in range(1, max_pages + 1):
            if page > 1:
                time.sleep(DEFAULT_DELAY)
                page_url = f"{url}?page={page}"
                r = session.get(page_url, headers=HEADERS, timeout=30)
                soup_page = BeautifulSoup(r.text, "html.parser")
                cards = soup_page.select("article[wire\\:key]")

            print(f"Scanning page {page}/{max_pages}...")
            for article in cards:
                if max_jobs and new_saved >= max_jobs:
                    break
                    
                card = parse_card(article)
                if not card or card["job_id"] in seen_ids: continue
                seen_ids.add(card["job_id"])

                if preview:
                    print(f"  [PREVIEW] {card['title'][:50]} | {card['location']} | {card['salary']}")
                    continue

                if common.is_known(conn, SOURCE, card["job_id"]):
                    continue

                common.save_job(conn, card)
                new_saved += 1
                print(f"  [+] Saved: {card['title'][:50]}")

            if max_jobs and new_saved >= max_jobs:
                print(f"\nReached limit of {max_jobs} jobs.")
                break
                
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as exc:
        print(f"\nFATAL ERROR: {exc}")
    finally:
        conn.close()

    if not preview:
        print(f"\n--- Run summary ---\nNew jobs saved: {new_saved}")

if __name__ == "__main__":
    run()