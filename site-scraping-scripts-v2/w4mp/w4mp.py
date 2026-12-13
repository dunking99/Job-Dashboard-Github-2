"""Fetch W4MP Jobs and save to both SQLite and a readable CSV."""
import csv
import re
import time
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

BASE_URL = "http://www.w4mpjobs.org"
SEARCH_URL = f"{BASE_URL}/SearchJobs.aspx?search=alljobs"
DB_PATH = Path(__file__).parent / "w4mp.sqlite"
CSV_PATH = Path(__file__).parent / "w4mp_jobs.csv"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY, source TEXT, title TEXT, company TEXT,
            location TEXT, salary TEXT, description TEXT, posted_date TEXT,
            closing_date TEXT, job_url TEXT, apply_url TEXT, raw_record TEXT
        )
    """)
    conn.commit()
    return conn

def parse_date(date_str):
    if not date_str: return ""
    try:
        return datetime.strptime(date_str.strip(), "%d %B %Y").date().isoformat()
    except ValueError:
        return ""

def main():
    conn = init_db()
    new_saved = 0
    readable_jobs = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)  # installed Chrome, no Playwright download
        page = browser.new_page()
        
        print(f"Loading W4MP Jobs: {SEARCH_URL}")
        page.goto(SEARCH_URL, wait_until="networkidle")

        # 1. Robustly select "All" and click GO SEARCH
        print("Attempting to select 'All' results...")
        try:
            # Playwright's get_by_label is much better at finding radio buttons
            page.get_by_label("All", exact=True).click()
            page.get_by_role("button", name="GO SEARCH").click()
            # Wait for the full page to reload with all 137 jobs
            page.wait_for_load_state("networkidle")
            page.wait_for_selector("article.job-advert", timeout=10000)
            print("  Successfully loaded all jobs on one page.")
        except Exception as e:
            print(f"  Could not load 'All' results: {e}")
            print("  Falling back to pagination...")

        page_num = 1
        previous_page_job_ids = set()

        while True:
            print(f"Scanning page {page_num}...")
            try:
                page.wait_for_selector("article.job-advert", timeout=5000)
            except:
                print("  No jobs found on this page.")
                break

            articles = page.query_selector_all("article.job-advert")
            current_page_job_ids = set()
            
            for article in articles:
                link_el = article.query_selector("a[href*='JobDetails.aspx?jobid=']")
                if not link_el: continue
                href = link_el.get_attribute("href")
                job_id_match = re.search(r"jobid=(\d+)", href)
                if not job_id_match: continue
                job_id = job_id_match.group(1)
                
                current_page_job_ids.add(job_id)

                def get_prop(prop):
                    el = article.query_selector(f"[itemprop='{prop}']")
                    return el.inner_text().strip() if el else ""

                title = get_prop("title")
                company = get_prop("hiringOrganization")
                location_raw = get_prop("jobLocation")
                salary_raw = get_prop("baseSalary")
                posted_raw = get_prop("datePosted")
                
                location = location_raw.replace("Location:", "").strip()
                salary = salary_raw.replace("Salary:", "").strip()

                dates_el = article.query_selector("#dates")
                closing_date = ""
                if dates_el:
                    dates_text = dates_el.inner_text()
                    close_match = re.search(r"closes on ([\d]+ [A-Za-z]+ [\d]{4})", dates_text)
                    if close_match:
                        closing_date = parse_date(close_match.group(1))

                job_url = urljoin(BASE_URL, href)
                posted_date = parse_date(posted_raw)

                readable_jobs.append({
                    "Job ID": job_id,
                    "Title": title,
                    "Company": company,
                    "Location": location,
                    "Salary": salary,
                    "Posted Date": posted_date,
                    "Closing Date": closing_date,
                    "Link": job_url
                })

                if not conn.execute("SELECT 1 FROM jobs WHERE job_id = ?", (job_id,)).fetchone():
                    conn.execute("""
                        INSERT INTO jobs (job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        job_id, "w4mp", title, company, location, salary, "", 
                        posted_date, closing_date, job_url, job_url, "{}"
                    ))
                    conn.commit()
                    new_saved += 1

            # If we successfully loaded "All" on page 1, we break out of the loop after page 1
            if len(articles) > 50:
                break

            # Infinite loop safety break
            if current_page_job_ids == previous_page_job_ids:
                break
            previous_page_job_ids = current_page_job_ids

            # Pagination fallback
            next_btn = page.query_selector("a:has-text('Next Page')")
            if not next_btn:
                break
                
            print("  Clicking 'Next Page'...")
            next_btn.click()
            # Wait for the ASP.NET postback to actually finish loading the next page
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1000)
            page_num += 1

        browser.close()

    if readable_jobs:
        with open(CSV_PATH, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=readable_jobs[0].keys())
            writer.writeheader()
            writer.writerows(readable_jobs)
        
    print(f"\n--- W4MP Run summary ---")
    print(f"New jobs saved to Database: {new_saved}")
    print(f"Total jobs in CSV: {len(readable_jobs)}")
    print(f"Readable CSV file: {CSV_PATH}")

if __name__ == "__main__":
    main()