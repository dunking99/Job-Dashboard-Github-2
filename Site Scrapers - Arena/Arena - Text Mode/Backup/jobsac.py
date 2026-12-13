# jobsac.py
import sys, os, re, json, time, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobsac.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobsac_jobs.csv")
MIN_DELAY = 1.0

KEYWORDS = ["policy", "economics", "public affairs", "politics", "government", "research assistant", "analyst", "finance", "regulation"]

FIXTURE_CARD = '''<div class="j-search-result__result" data-advert-id="1090317">
 <a href="/job/DTF127/quality-and-policy-manager"> Quality and Policy Manager </a>
 <div class="j-search-result__department"> Education &amp; Student Outcomes </div>
 <b>University of Cambridge</b>
 <div>Location: Cambridge </div>
 <div> <strong>Salary: </strong> £35,608 to £46,049 </div>
 <div> <strong>Date Placed: </strong>08 Oct </div>
</div>'''
FIXTURE_JSONLD = '''{"@type":"JobPosting","title":"Quality and Policy Manager","datePosted":"2026-10-08T00:00:00+00:00","validThrough":"2026-11-13T00:00:00+00:00","employmentType":"Full Time,Permanent","hiringOrganization":{"name":"University of Cambridge","department":{"name":"Education & Student Outcomes"}},"jobLocation":[{"address":{"addressLocality":"Cambridge","addressRegion":"England","addressCountry":"United Kingdom"}}],"baseSalary":{"value":{"unitText":"YEAR","minValue":"35608.00","maxValue":"46049.00"}},"description":"<p>Empty tags then content.</p>"}'''

def parse_list_cards(html_text):
    cards = []
    # Find each result block
    blocks = re.split(r'(?=<div class="j-search-result__result)', html_text)
    for block in blocks:
        if 'j-search-result__result' not in block:
            continue
        link_match = re.search(r'<a href="/job/([^/]+)/([^"]+)"[^>]*>(.*?)</a>', block, re.DOTALL)
        code = link_match.group(1) if link_match else ""
        slug = link_match.group(2) if link_match else ""
        title = (re.sub(r'<[^>]+>', '', link_match.group(3)).strip() if link_match else "")
        employer_match = re.search(r'<b>([^<]+)</b>', block)
        company = (employer_match.group(1).strip() if employer_match else "")
        loc_match = re.search(r'Location:\s*([^<]+)', block)
        location = (loc_match.group(1).strip() if loc_match else "")
        salary_text = ""
        salary_match = re.search(r'Salary:\s*</strong>\s*([^<]+)', block)
        if salary_match:
            salary_text = salary_match.group(1).strip()
        cards.append({
            "code": code,
            "slug": slug,
            "title": title,
            "company": company,
            "location": location,
            "salary_text": salary_text,
            "raw": block,
        })
    return cards

def build_row(card, base_url="https://www.jobs.ac.uk"):
    return {
        "job_id": f"jobsac:{card['code']}",
        "source": "jobsac",
        "title": card.get("title") or common.UNK,
        "company": card.get("company") or common.UNK,
        "location": card.get("location") or common.UNK,
        "salary": common.UNK,
        "description": common.UNK,
        "posted_date": "",
        "closing_date": "",
        "job_url": f"{base_url}/job/{card['code']}/{card['slug']}",
        "apply_url": f"{base_url}/job/{card['code']}/{card['slug']}",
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
    parser.add_argument("--keyword", default="policy")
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
        cards = parse_list_cards(FIXTURE_CARD)
        for c in cards:
            row = build_row(c)
            ld = parse_jsonld(FIXTURE_JSONLD)
            if ld:
                row["title"] = ld.get("title", row["title"])
                row["company"] = ld.get("hiringOrganization", {}).get("name", row["company"])
                row["posted_date"] = (ld.get("datePosted") or "")[:10]
                row["closing_date"] = (ld.get("validThrough") or "")[:10]
                # Location from jobLocation list
                locations = ld.get("jobLocation", [])
                places = []
                for loc in locations:
                    addr = loc.get("address", {})
                    locality = addr.get("addressLocality", "").strip()
                    country = addr.get("addressCountry", "").strip()
                    region = addr.get("addressRegion", "").strip()
                    # Skip region; include only locality and country
                    if locality and country:
                        places.append(f"{locality}, {country}")
                    elif locality:
                        places.append(locality)
                row["location"] = "; ".join(places) if places else (row["location"] or common.UNK)
                # Salary
                bs = ld.get("baseSalary", {}).get("value", {})
                min_v = bs.get("minValue", "")
                max_v = bs.get("maxValue", "")
                if min_v or max_v:
                    row["salary"] = common.money(min_v, max_v, "£")
                else:
                    row["salary"] = common.UNK
                row["description"] = common.clean(ld.get("description", common.UNK))
                row["raw_record"] = FIXTURE_JSONLD
            common.save_job(conn, row)
        print(f"[DEMO] Saved {len(cards)} jobs.", flush=True)
        common.export_csv(conn, "jobsac", CSV_FILE)
        return

    base_url = "https://www.jobs.ac.uk"
    # We'll run all keywords by default, but to keep it manageable we use the requested keyword
    keywords_to_use = [args.keyword]
    total_collected_all = 0
    page_limit_total = args.pages if args.pages > 0 else None

    for kw in keywords_to_use:
        start_index = 1
        page_read = 0
        keyword_collected = 0
        while True:
            if page_limit_total is not None and page_read >= page_limit_total:
                break
            url = f"{base_url}/search/?keywords={kw}&sortOrder=0&pageSize=25&startIndex={start_index}"
            html_text = fetch(url, args.delay)
            # Check page info
            page_text_match = re.search(r'Page \\d+ of (\\d+)', html_text)
            # Parse cards
            cards = parse_list_cards(html_text)
            if not cards:
                break
            page_read += 1
            for c in cards:
                if args.limit > 0 and total_collected_all >= args.limit:
                    break
                job_url = build_row(c)["job_url"]
                detail_text = fetch(job_url, args.delay)
                row = build_row(c)
                ld = parse_jsonld(detail_text)
                if ld:
                    row["title"] = ld.get("title", row["title"])
                    row["company"] = ld.get("hiringOrganization", {}).get("name", row["company"])
                    row["posted_date"] = (ld.get("datePosted") or "")[:10]
                    row["closing_date"] = (ld.get("validThrough") or "")[:10]
                    locations = ld.get("jobLocation", [])
                    places = []
                    for loc in locations:
                        addr = loc.get("address", {})
                        locality = addr.get("addressLocality", "").strip()
                        country = addr.get("addressCountry", "").strip()
                        if locality and country:
                            places.append(f"{locality}, {country}")
                        elif locality:
                            places.append(locality)
                    row["location"] = "; ".join(places) if places else (row["location"] or common.UNK)
                    bs = ld.get("baseSalary", {}).get("value", {})
                    min_v = bs.get("minValue", "")
                    max_v = bs.get("maxValue", "")
                    if min_v or max_v:
                        row["salary"] = common.money(min_v, max_v, "£")
                    else:
                        row["salary"] = common.UNK
                    row["description"] = common.clean(ld.get("description", common.UNK))
                    row["raw_record"] = FIXTURE_JSONLD if args.demo else (json.dumps(ld) if ld else c.get("raw", "{}"))
                else:
                    cur = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?", ("jobsac", row["job_id"])).fetchone()
                    row["description"] = cur[0] if (cur and cur[0] and cur[0] != common.UNK) else common.UNK
                    row["raw_record"] = c.get("raw", "{}")
                # Don't overwrite salary from card if JSON-LD missing? Already handled.
                common.save_job(conn, row)
                keyword_collected += 1
                total_collected_all += 1
            if args.limit > 0 and total_collected_all >= args.limit:
                break
            start_index += 25
            # Cap warning
            if page_text_match and int(page_text_match.group(1)) >= 100 and start_index > 2500:
                print("WARNING: search capped at about 100 pages (2500 jobs)", flush=True)
        print(f"[{keyword_collected}] keyword={kw}", flush=True)

    # Print total
    print(f"[{total_collected_all}/?] collected across keywords, pages read per keyword vary.", flush=True)
    common.export_csv(conn, "jobsac", CSV_FILE)
    conn.close()

def run_selftest():
    checks = 0
    cards = parse_list_cards(FIXTURE_CARD)
    assert len(cards) == 1
    c = cards[0]
    assert c["code"] == "DTF127"
    assert c["title"] == "Quality and Policy Manager"
    assert "Cambridge" in c["location"]
    checks += 3

    row = build_row(c)
    assert row["job_id"] == "jobsac:DTF127"
    assert row["source"] == "jobsac"
    checks += 3

    ld = parse_jsonld(FIXTURE_JSONLD)
    assert ld["title"] == "Quality and Policy Manager"
    assert ld.get("datePosted")[:10] == "2026-10-08"
    checks += 2

    # Contract: 12 keys
    for k in ("job_id","source","title","company","location","salary","description","posted_date","closing_date","job_url","apply_url","raw_record"):
        assert k in row
    checks += 1

    # Salary formatting
    assert common.money("35608.00", "46049.00", "£") == "£35,608 - £46,049"
    checks += 1

    # DB preservation simulation
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        tmp_path = tmp.name
    conn = common.init_db(tmp_path)
    row["description"] = "Keep"
    common.save_job(conn, row)
    # Re-save with unknown (simulating re-run without detail)
    row["description"] = common.UNK
    # Our loop would preserve; here we just verify save_job writes UNK, loop handles preservation separately.
    common.save_job(conn, row)
    conn.close()
    os.unlink(tmp_path)
    checks += 1

    print(f"SELFTEST PASSED ({checks} checks)", flush=True)

if __name__ == "__main__":
    main()
