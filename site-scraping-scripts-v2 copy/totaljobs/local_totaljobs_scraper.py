import sqlite3
import time
import random
import re
import json
import sys
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# --- Configuration ---
BASE_URL = "https://www.totaljobs.com"
DB_PATH = "totaljobs_jobs.sqlite"
MAX_PAGES = 2
DELAY_RANGE = (1.5, 3.0)

if len(sys.argv) > 1:
    SEARCH_TERM = sys.argv[1]
    FORMATTED_TERM = SEARCH_TERM.strip().replace(" ", "-").lower() 
else:
    print("Error: No search term provided.")
    sys.exit(1)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT, source TEXT, title TEXT, company TEXT,
            location TEXT, salary TEXT, description TEXT, posted_date TEXT,
            closing_date TEXT, job_url TEXT, apply_url TEXT, raw_record TEXT,
            PRIMARY KEY (source, job_id)
        )
    """)
    conn.commit()
    return conn

def save_job(conn, job):
    conn.execute("""
        INSERT INTO jobs (job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source, job_id) DO UPDATE SET
            title=excluded.title, company=excluded.company, location=excluded.location,
            salary=excluded.salary, description=excluded.description, posted_date=excluded.posted_date,
            closing_date=excluded.closing_date, job_url=excluded.job_url, apply_url=excluded.apply_url,
            raw_record=excluded.raw_record
    """, (
        job.get("job_id"), "totaljobs", job.get("title"), job.get("company"), 
        job.get("location"), job.get("salary"), job.get("description"), 
        job.get("posted_date"), job.get("closing_date"), job.get("job_url"), 
        job.get("apply_url"), json.dumps(job.get("raw_record", {}))
    ))
    conn.commit()

def main():
    conn = init_db()
    print(f"Starting LONG Scraper for: {SEARCH_TERM}")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False, 
            channel="chrome",
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080}
        )
        page = context.new_page()

        print("Warming up...")
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)
        time.sleep(2)

        total_scraped = 0

        for page_num in range(1, MAX_PAGES + 1):
            url = f"{BASE_URL}/jobs/{FORMATTED_TERM}/in-london?page={page_num}"
            print(f"\nLoading search page {page_num}...")
            
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_selector('article[data-genesis-element="CARD"]', timeout=15000)
                time.sleep(1)
            except Exception as e:
                print(f"Failed to load page {page_num}: {e}")
                break

            soup = BeautifulSoup(page.content(), "html.parser")
            cards = soup.find_all("article", attrs={"data-genesis-element": "CARD"})
            
            if not cards:
                break
                
            print(f"Found {len(cards)} items. Extracting details...")

            for card in cards:
                try:
                    link_el = card.find("a", attrs={"data-genesis-element": "ANCHOR"})
                    if not link_el: continue
                    
                    job_url = urljoin(BASE_URL, link_el["href"])
                    
                    if "/job/" not in job_url or "action=facet_selected" in job_url:
                        continue

                    job_id_match = re.search(r"job(\d+)", job_url)
                    job_id = job_id_match.group(1) if job_id_match else job_url
                    title = link_el.get_text(strip=True)
                    
                    company_el = card.find(attrs={"data-at": "job-item-company-name"})
                    company = company_el.get_text(strip=True) if company_el else ""
                    location_el = card.find(attrs={"data-at": "job-item-location"})
                    location = location_el.get_text(strip=True) if location_el else ""
                    salary_el = card.find(attrs={"data-at": "job-item-salary"})
                    salary = salary_el.get_text(strip=True) if salary_el else ""
                    
                    print(f"  -> Visiting: {title[:40]}...")
                    page.goto(job_url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(1)
                    
                    job_soup = BeautifulSoup(page.content(), "html.parser")
                    description = ""
                    posted_date = ""
                    closing_date = ""
                    
                    script_tag = job_soup.find("script", type="application/ld+json")
                    if script_tag:
                        try:
                            data = json.loads(script_tag.string)
                            if isinstance(data, list) and data: data = data[0]
                            description = data.get("description", "")
                            posted_date = data.get("datePosted", "")
                            closing_date = data.get("validThrough", "")
                        except: pass
                    
                    if not description:
                        desc_div = job_soup.find("div", class_=re.compile("description|job-details"))
                        if desc_div: description = desc_div.get_text(strip=True)

                    job_data = {
                        "job_id": job_id, "title": title, "company": company,
                        "location": location, "salary": salary, "description": description[:5000],
                        "posted_date": posted_date, "closing_date": closing_date,
                        "job_url": job_url, "apply_url": job_url,
                        "raw_record": {"card_html": str(card), "search_term": SEARCH_TERM}
                    }
                    
                    save_job(conn, job_data)
                    total_scraped += 1
                    time.sleep(random.uniform(*DELAY_RANGE))
                    
                except Exception as e:
                    print(f"    Error parsing job: {e}")

        browser.close()
    conn.close()
    print(f"\n--- Run summary ---")
    print(f"Successfully scraped and saved {total_scraped} jobs for '{SEARCH_TERM}' to {DB_PATH}")

if __name__ == "__main__":
    main()
