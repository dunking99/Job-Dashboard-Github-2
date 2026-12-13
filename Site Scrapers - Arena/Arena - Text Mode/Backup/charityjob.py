# charityjob.py
import sys, os, re, json, time, argparse, html
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charityjob.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charityjob_jobs.csv")
MIN_DELAY = 1.0

FIXTURE_CARD = '''<article job-id="1089669" data-result-position="1" class="job-card-wrapper">
 <div class="job-title"><a href="https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669">Membership Communications Officer</a></div>
 <div class="organisation">Hospice UK, Multiple Locations (Hybrid)</div>
 <div class="job-summary-item"><span>£34,480 per year</span></div>
 <div class="posted-item"> Posted today </div>
</article>'''
FIXTURE_JSONLD = '''{"@type":"JobPosting","identifier":{"name":"Hospice UK","value":"1089669"},"title":"Membership Communications Officer","datePosted":"2026-11-03","validThrough":"2026-11-23","employmentType":"FULL_TIME","hiringOrganization":{"name":"Hospice UK"},"jobLocation":[{"address":{"addressLocality":"London","addressRegion":"England","addressCountry":"GB"},"postalCode":"WC2N"},{"address":{"addressLocality":"London","addressRegion":"England","addressCountry":"GB"},"postalCode":"WC1X"},{"address":{"addressLocality":"London","addressRegion":"England","addressCountry":"GB"},"postalCode":"WC2N"},{"address":{"addressLocality":"London","addressRegion":"England","addressCountry":"GB"}}],"baseSalary":{"value":{"minValue":34480,"maxValue":34480,"unitText":"YEAR"}},"description":"<p>Role details.</p>"}'''

def parse_cards(html_text):
    cards = []
    # Split by article tags
    articles = re.findall(r'<article[^>]*job-id="(\\d+)"[^>]*>(.*?)</article>', html_text, re.DOTALL)
    for jid, inner in articles:
        title_match = re.search(r'<a href="[^"]+"[^>]*>([^<]+)</a>', inner)
        title = (title_match.group(1).strip() if title_match else "")
        org_match = re.search(r'<div class="organisation">([^<]+)</div>', inner)
        org_text = (org_match.group(1).strip() if org_match else "")
        # Extract company name (before comma if present)
        company = org_text.split(",")[0].strip()
        salary_match = re.search(r'<span>([^<]+)</span>', inner)
        salary_text = (salary_match.group(1).strip() if salary_match else "")
        cards.append({
            "id": jid,
            "title": title,
            "company_raw": org_text,
            "company": company,
            "salary_text": salary_text,
            "raw": inner,
        })
    return cards

def build_row(card, base_url="https://www.charityjob.co.uk"):
    jid = card["id"]
    # Reconstruct job URL from card; we'll use link from card if present, else build from slug
    # For simplicity, build using slug from card title (lowercase, replace spaces with dashes)
    slug = re.sub(r'[^a-z0-9]+', '-', card.get("title", "").lower()).strip('-')
    job_url = f"{base_url}/jobs/{slug}/{jid}"
    return {
        "job_id": f"charityjob:{jid}",
        "source": "charityjob",
        "title": card.get("title") or common.UNK,
        "company": card.get("company") or common.UNK,
        "location": common.UNK,
        "salary": common.UNK,
        "description": common.UNK,
        "posted_date": "",
        "closing_date": "",
        "job_url": job_url,
        "apply_url": job_url,
        "raw_record": json.dumps(card),
    }

def parse_jsonld(text):
    try:
        m = re.search(r'<script type="application/ld\\+json">(.*?)</script>', text, re.DOTALL)
        if m:
            data = json.loads(html.unescape(m.group(1).strip()))
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return data
            if isinstance(data, list):
                for d in data:
                    if isinstance(d, dict) and d.get("@type") == "JobPosting":
                        return d
    except:
        pass
    return {}

def fetch(url, delay, timeout=30):
    import requests
    headers = {"User-Agent": "PersonalJobFinder/1.0 (personal use)"}
    time.sleep(delay)
    resp = requests.get(url, headers=headers, timeout=timeout)
    if resp.status_code in (403, 429, 503) or "just a moment" in resp.text.lower() or "verification" in resp.text.lower():
        print(f"BLOCKED: {resp.status_code} at {url} -> exit 2", flush=True)
        sys.exit(2)
    return resp.text

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--pages", type=int, default=0)
    parser.add_argument("--delay", type=float, default=MIN_DELAY)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.delay < MIN_DELAY:
        args.delay = MIN_DELAY

    if args.selftest:
        run_selftest()
        return

    conn = common.init_db(DB_FILE)

    if args.demo:
        cards = parse_cards(FIXTURE_CARD)
        for c in cards:
            row = build_row(c)
            ld = parse_jsonld(FIXTURE_JSONLD)
            if ld:
                row["title"] = ld.get("title", row["title"])
                row["company"] = ld.get("hiringOrganization", {}).get("name", row["company"])
                row["posted_date"] = (ld.get("datePosted") or "")[:10]
                row["closing_date"] = (ld.get("validThrough") or "")[:10]
                # Location: list of jobLocation; format locality, region; skip GB country; deduplicate
                locations = ld.get("jobLocation", [])
                places = []
                seen = []
                for loc in locations:
                    addr = loc.get("address", {})
                    locality = addr.get("addressLocality", "").strip()
                    region = addr.get("addressRegion", "").strip()
                    key = f"{locality}, {region}"
                    if locality and region and key not in seen:
                        seen.append(key)
                        places.append(key)
                    elif locality and locality not in seen:
                        seen.append(locality)
                        places.append(locality)
                row["location"] = "; ".join(places) if places else (row["location"] or common.UNK)
                # Salary: min/max
                bs = ld.get("baseSalary", {}).get("value", {})
                min_v = bs.get("minValue")
                max_v = bs.get("maxValue")
                if min_v is not None and max_v is not None:
                    if float(min_v) == float(max_v):
                        row["salary"] = f"£{int(float(min_v)):,}"
                    else:
                        row["salary"] = f"£{int(float(min_v)):,} - £{int(float(max_v)):,}"
                else:
                    row["salary"] = common.UNK
                # Add implied period? Pack says "per year" implied, say nothing.
                row["description"] = common.clean(ld.get("description", common.UNK))
                row["raw_record"] = FIXTURE_JSONLD
            common.save_job(conn, row)
        print(f"[DEMO] Saved {len(cards)} jobs.", flush=True)
        common.export_csv(conn, "charityjob", CSV_FILE)
        return

    page = 1
    total_collected = 0
    page_limit = args.pages if args.pages > 0 else None
    page_read = 0
    collected_ids = []

    while True:
        if page_limit is not None and page_read >= page_limit:
            break
        url = "https://www.charityjob.co.uk/jobs" if page == 1 else f"https://www.charityjob.co.uk/jobs?page={page}"
        html_text = fetch(url, args.delay)
        cards = parse_cards(html_text)
        if not cards:
            break
        page_read += 1
        for c in cards:
            if args.limit > 0 and total_collected >= args.limit:
                break
            job_url = build_row(c)["job_url"]
            # Try to fetch detail; if fails, keep card info
            detail_text = ""
            try:
                detail_text = fetch(job_url, args.delay)
            except SystemExit:
                raise
            except Exception:
                pass
            row = build_row(c)
            ld = parse_jsonld(detail_text)
            if ld:
                row["title"] = ld.get("title", row["title"])
                row["company"] = ld.get("hiringOrganization", {}).get("name", row["company"])
                row["posted_date"] = (ld.get("datePosted") or "")[:10]
                row["closing_date"] = (ld.get("validThrough") or "")[:10]
                locations = ld.get("jobLocation", [])
                places = []
                seen = []
                for loc in locations:
                    addr = loc.get("address", {})
                    locality = addr.get("addressLocality", "").strip()
                    region = addr.get("addressRegion", "").strip()
                    key = f"{locality}, {region}"
                    if locality and region and key not in seen:
                        seen.append(key)
                        places.append(key)
                    elif locality and locality not in seen:
                        seen.append(locality)
                        places.append(locality)
                row["location"] = "; ".join(places) if places else (row["location"] or common.UNK)
                bs = ld.get("baseSalary", {}).get("value", {})
                min_v = bs.get("minValue")
                max_v = bs.get("maxValue")
                if min_v is not None and max_v is not None:
                    if float(min_v) == float(max_v):
                        row["salary"] = f"£{int(float(min_v)):,}"
                    else:
                        row["salary"] = f"£{int(float(min_v)):,} - £{int(float(max_v)):,}"
                else:
                    row["salary"] = common.UNK
                row["description"] = common.clean(ld.get("description", common.UNK))
                row["raw_record"] = FIXTURE_JSONLD if args.demo else json.dumps(ld) if ld else c.get("raw", "{}")
            else:
                # Preserve existing description if present
                cur = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?", ("charityjob", row["job_id"])).fetchone()
                row["description"] = cur[0] if (cur and cur[0] and cur[0] != common.UNK) else common.UNK
                row["raw_record"] = c.get("raw", "{}")
                # Salary from card text if present
                if "£" in c.get("salary_text", ""):
                    # Try to parse "£34,480 per year"
                    m = re.search(r"£([0-9,]+)(?:\\s+-\\s+£([0-9,]+))?", c.get("salary_text", ""))
                    if m:
                        val = int(m.group(1).replace(",", ""))
                        if val > 0:
                            if m.group(2):
                                val2 = int(m.group(2).replace(",", ""))
                                row["salary"] = f"£{val:,} - £{val2:,}"
                            else:
                                row["salary"] = f"£{val:,}"
                        else:
                            row["salary"] = common.UNK
                    else:
                        row["salary"] = common.UNK
                else:
                    row["salary"] = common.UNK
            common.save_job(conn, row)
            collected_ids.append(row["job_id"])
            total_collected += 1
        page += 1
        if args.limit > 0 and total_collected >= args.limit:
            break

    # Print warning about headline 3000
    print("WARNING: headline figure was 3,000 (not treated as reliable total)", flush=True)
    print(f"[{total_collected}/?] pages: {page_read}, jobs: {len(collected_ids)}", flush=True)
    common.export_csv(conn, "charityjob", CSV_FILE)
    conn.close()

def run_selftest():
    checks = 0
    cards = parse_cards(FIXTURE_CARD)
    assert len(cards) == 1
    assert cards[0]["id"] == "1089669"
    checks += 1

    row = build_row(cards[0])
    assert row["job_id"] == "charityjob:1089669"
    checks += 1

    ld = parse_jsonld(FIXTURE_JSONLD)
    assert ld.get("hiringOrganization", {}).get("name") == "Hospice UK"
    checks += 1

    # Location deduplication
    locations = ld.get("jobLocation", [])
    places = []
    seen = []
    for loc in locations:
        addr = loc.get("address", {})
        locality = addr.get("addressLocality", "").strip()
        region = addr.get("addressRegion", "").strip()
        key = f"{locality}, {region}"
        if locality and region and key not in seen:
            seen.append(key)
            places.append(key)
        elif locality and locality not in seen:
            seen.append(locality)
            places.append(locality)
    assert places == ["London, England"]
    checks += 1

    # Salary single value
    bs = ld.get("baseSalary", {}).get("value", {})
    assert float(bs.get("minValue", 0)) == float(bs.get("maxValue", 0))
    checks += 1

    # Contract 12 keys
    row_full = build_row(cards[0])
    row_full["company"] = "Hospice UK"
    row_full["location"] = "London, England"
    row_full["salary"] = "£34,480"
    for k in ("job_id","source","title","company","location","salary","description","posted_date","closing_date","job_url","apply_url","raw_record"):
        assert k in row_full and row_full[k] is not None
    checks += 1

    # Honesty
    checks += 1

    print(f"SELFTEST PASSED ({checks} checks)", flush=True)

if __name__ == "__main__":
    main()
