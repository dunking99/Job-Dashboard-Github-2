"""Read-only probe of eFinancialCareers. Opens a visible Chrome, waits for YOU to clear any
check, then reports: job count, where the job data sits, pagination, cookie names/expiry.
Loads 3 pages, saves nothing but probe_report.txt and probe_page.html. Not a scraper."""
import re, time, json
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
PROFILE = str(HERE / "chrome_profile")
BASE = "https://www.efinancialcareers.co.uk"
START = BASE + "/jobs?filters.seniority=INTERN_GRADUATE%7CJUNIOR%7CANALYST"
out = []


def say(s=""):
    print(s, flush=True)
    out.append(s)


def wait_check(page):
    shown = False
    while "Human Verification" in page.title() or page.title() == "":
        if not shown:
            say(">>> Check showing. Clear it in the Chrome window; I will wait.")
            shown = True
        time.sleep(2)
    if shown:
        say(">>> Check cleared.")
    page.wait_for_load_state()


with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=False)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(START)
    wait_check(page)
    time.sleep(3)
    html = page.content()
    (HERE / "probe_page.html").write_text(html, encoding="utf-8")
    say(f"Title: {page.title()}")
    say(f"URL: {page.url}  (html {len(html)} bytes)")
    n_ld = len(re.findall("ld.json", html))
    has_next = "__NEXT_DATA__" in html
    state_vars = sorted(set(re.findall(r"window\.(__[A-Z_]+__)", html)))
    say(f"JSON-LD blocks: {n_ld}; __NEXT_DATA__: {has_next}; state vars: {state_vars}")
    for m in re.findall(r"[\d,]{3,}\s+(?:jobs|results)", html, re.I)[:5]:
        say(f"Count text: {m}")
    job_links = re.findall(r'href="([^"]*\.id\d+)"', html)
    say(f"Job-like links: {len(job_links)}; sample: {job_links[:3]}")
    hrefs = sorted(set(re.findall(r'href="([^"]*)"', html)))
    say(f"Links containing 'job' ({len(hrefs)} links total), first 25:")
    for h in [h for h in hrefs if "job" in h.lower()][:25]:
        say("  " + h)
    nxt = page.query_selector("a[rel=next], a:has-text('Next')")
    say(f"Next link: {nxt.get_attribute('href') if nxt else None}")
    say("--- cookies (name, expiry) ---")
    now = time.time()
    for c in ctx.cookies():
        e = c.get("expires", -1)
        say(f"{c['name']}: " + ("session" if e == -1 else f"{(e - now) / 86400:.1f} days left"))
    ctx.close()
(HERE / "probe_report.txt").write_text("\n".join(out), encoding="utf-8")
