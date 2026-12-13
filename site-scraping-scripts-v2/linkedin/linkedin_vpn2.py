"""LinkedIn (logged-out guest feed) + NordVPN rotation. Third script, built from linkedin.py + scrape_jobs.py.

  python linkedin_vpn.py --selftest            offline check of the parsing, clock and VPN-output reading
  python linkedin_vpn.py --show-pool           print the VPN locations it would use (no VPN, no scraping)
  python linkedin_vpn.py --max-jobs 50         small test: compare the printed jobs with the website
  python linkedin_vpn.py                       "graduate" in London until the feed ends
  python linkedin_vpn.py --no-vpn              no VPN: stop (exit 2) on the first block

Every line starts with [mm:ss] since the start. Every scraped job gets its own line.
On a block (HTTP 429) it switches to a random NordVPN location and carries on from the same page.
Exit codes: 0 finished / 1 error (VPN or network) / 2 stopped by blocks (switch limit, or --no-vpn).
"""
import sys, os, re, io, json, time, random, argparse, contextlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common
import requests
from bs4 import BeautifulSoup

SOURCE = "linkedin"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "linkedin.sqlite")
CSV_FILE = os.path.join(HERE, "linkedin_jobs.csv")
SETTINGS_FILE = os.path.join(HERE, "nordvpn_settings.json")   # this script's own copy, not linkedin_scraper's
LOCATIONS_FILE = os.path.join(HERE, "nordvpn_locations_22.txt")
FEED = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
COUNTRIES_API = "https://api.nordvpn.com/v1/servers/countries"
UA = "PersonalJobFinder/1.0"
PAGE = 10   # the feed returns 10 cards per request
T0 = time.time()
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def clock(seconds):
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def log(msg):
    print(f"[{clock(time.time() - T0)}] {msg}", flush=True)


# ---------- reading the feed ----------

def txt(node):
    return common.clean(node.get_text(" ", strip=True)) if node else common.UNK


def parse_list(html):
    jobs = []
    for c in BeautifulSoup(html, "html.parser").select("div.base-search-card"):
        m = re.search(r"jobPosting:(\d+)", c.get("data-entity-urn", ""))
        if not m:
            continue
        t = c.select_one("time")
        jobs.append({
            "job_id": m.group(1),
            "title": txt(c.select_one(".base-search-card__title")),
            "company": txt(c.select_one(".base-search-card__subtitle")),
            "location": txt(c.select_one(".job-search-card__location")),
            "posted_date": (t.get("datetime") or common.UNK) if t else common.UNK,
            "job_url": f"https://www.linkedin.com/jobs/view/{m.group(1)}",
            "salary": txt(c.select_one(".job-search-card__salary-info")),
        })
    return jobs


# ---------- the VPN pool (cities from nordvpn_locations_22.txt, ids from NordVPN's public list) ----------

def read_locations_file(path=LOCATIONS_FILE):
    """{country: [city, ...]} from the plain list at the top of the file (stops at 'With Numbers')."""
    out = {}
    for line in open(path, encoding="utf-8"):
        if line.strip().startswith("With Numbers"):
            break
        if ":" in line:
            country, rest = line.split(":", 1)
            out[country.strip()] = [x.strip() for x in rest.split(",") if x.strip() and x.strip() != "Fastest server"]
    return out


def build_pool(wanted, countries_json, min_servers):
    """[(country_id, country, city_id, city, servers)] for the wanted countries/cities with enough servers."""
    pool = []
    for c in countries_json:
        if c["name"] not in wanted:
            continue
        for ct in c["cities"]:
            if ct["name"] in wanted[c["name"]] and ct.get("serverCount", 0) >= min_servers:
                pool.append((c["id"], c["name"], ct["id"], ct["name"], ct.get("serverCount", 0)))
    return pool


def write_settings(pool, by):
    """The library's own settings file: cities we chose + its built-in random strategy."""
    from nordvpn_switcher_pro.windows_controller import find_nordvpn_executable
    old = json.load(open(SETTINGS_FILE)) if os.path.exists(SETTINGS_FILE) else {}
    json.dump({
        "exe_path": old.get("exe_path") or find_nordvpn_executable(),
        "connection_criteria": {"main_choice": "custom_region_city", "city_ids": [p[2] for p in pool],
                                "strategy": "randomized_country" if by == "country" else "randomized_city"},
        "cache_expiry_seconds": 86400,
        "used_servers_cache": old.get("used_servers_cache", {}),
    }, open(SETTINGS_FILE, "w"), indent=4)


CONNECTED = re.compile(r"Connected to '(.+?)'(?: \((.+?)\))?\. New IP: (\S+)")


def quiet(fn, *a, **k):
    """Run a VPN-library call without its coloured chatter; return (result, cleaned output)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = fn(*a, **k)
    return res, ANSI.sub("", buf.getvalue())


def read_connected(output):
    m = CONNECTED.search(output)
    return (m.group(1), m.group(2) or "?", m.group(3)) if m else None


class Vpn:
    def __init__(self, pool, by):
        from nordvpn_switcher_pro import VpnSwitcher
        write_settings(pool, by)
        self.sw = VpnSwitcher(settings_path=SETTINGS_FILE)
        self.switches = 0

    def start(self):
        log("Starting VPN session (this disconnects NordVPN first)")
        quiet(self.sw.start_session)
        log("VPN session ready")

    def connect(self):
        log("Clicked connect on a random location (the library chooses it)")
        try:
            _, out = quiet(self.sw.rotate)
        except Exception as e:
            log(f"Connect failed: {str(e).splitlines()[0][:150]}")
            return False
        self.switches += 1
        got = read_connected(out)
        log("Connected: %s, %s, IP %s" % got if got else "Connected (could not read the server details)")
        return True

    def stop(self):
        try:
            quiet(self.sw.terminate)
            log("VPN disconnected")
        except Exception as e:
            log(f"(could not disconnect cleanly: {e}) Check the NordVPN app.")


# ---------- the run ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keywords", default="graduate")
    ap.add_argument("--location", default="London", help="the search location on LinkedIn (not the VPN location)")
    ap.add_argument("--max-jobs", type=int, default=0, help="stop after this many jobs; 0 = until the feed ends")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between pages (plus up to 2 s random)")
    ap.add_argument("--by", choices=["country", "city"], default="country",
                    help="VPN randomising: a different country (default) or a different city each switch")
    ap.add_argument("--min-servers", type=int, default=10, help="skip VPN cities with fewer servers than this")
    ap.add_argument("--max-switches", type=int, default=30, help="stop after this many VPN switches")
    ap.add_argument("--no-vpn", action="store_true")
    ap.add_argument("--show-pool", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    pool = []
    if a.show_pool or not a.no_vpn:
        pool = build_pool(read_locations_file(), requests.get(COUNTRIES_API, timeout=30).json(), a.min_servers)
        if a.show_pool:
            for p in sorted(pool, key=lambda p: (p[1], p[3])):
                print(f"{p[1]}: {p[3]} ({p[4]})")
            print(f"{len(pool)} cities in {len({p[0] for p in pool})} countries (min {a.min_servers} servers)")
            return 0

    conn = common.init_db(DB_FILE)
    http = requests.Session()
    http.trust_env = False
    vpn, seen, new, total, blocks_in_a_row, start, code = None, set(), 0, 0, 0, 0, 0
    log(f'Run: "{a.keywords}" in {a.location}, {PAGE} jobs per page, '
        f'{"no VPN" if a.no_vpn else f"VPN randomised by {a.by} ({len(pool)} cities)"}')
    try:
        if not a.no_vpn:
            vpn = Vpn(pool, a.by)
            vpn.start()
            if not vpn.connect():
                log("Could not connect to the VPN. Stopping.")
                return 1
        log(f"Scraper started, page 1")
        while not (a.max_jobs and total >= a.max_jobs):
            page = start // PAGE + 1
            try:
                r = http.get(FEED, params={"keywords": a.keywords, "location": a.location, "start": start},
                             headers={"User-Agent": UA}, timeout=20, allow_redirects=False)
            except requests.RequestException as e:
                log(f"Network error at page {page}: {str(e)[:120]}")
                blocks_in_a_row += 1
                if blocks_in_a_row > 3:
                    log("Network keeps failing. Stopping.")
                    return 1
                time.sleep(5)
                continue
            if r.status_code in (429, 403, 999) or 300 <= r.status_code < 400:
                log(f"BLOCKED at page {page} (start={start}, HTTP {r.status_code}). Total so far: {total} jobs")
                if a.no_vpn:
                    return 2
                if vpn.switches >= a.max_switches:
                    log(f"Reached the limit of {a.max_switches} VPN switches. Stopping.")
                    return 2
                blocks_in_a_row += 1
                if blocks_in_a_row > 5:
                    log("Blocked 5 times in a row, even after switching. Stopping.")
                    return 2
                log("Switching VPN location")
                if not vpn.connect():
                    time.sleep(5)
                    log("Trying once more")
                    if not vpn.connect():
                        log("Could not connect to a new location. Stopping.")
                        return 1
                log(f"Scraper resumed, page {page}")
                continue
            if r.status_code != 200:
                log(f"Unexpected HTTP {r.status_code} at page {page}. Stopping.")
                return 1
            blocks_in_a_row = 0
            cards = parse_list(r.text)
            if not cards:
                log(f"Page {page} (start={start}): no jobs. End of the feed.")
                break
            fresh = [c for c in cards if c["job_id"] not in seen]
            log(f"Page {page} (start={start}): {len(cards)} jobs")
            for c in fresh:
                if a.max_jobs and total >= a.max_jobs:
                    break
                seen.add(c["job_id"])
                known = common.is_known(conn, SOURCE, c["job_id"])
                common.save_job(conn, {**c, "source": SOURCE, "description": common.UNK, "closing_date": common.UNK,
                                       "apply_url": c["job_url"],
                                       "raw_record": json.dumps({**c, "keywords": a.keywords, "search_location": a.location})})
                total += 1
                new += not known
                print(f"          {total:>5} {'already stored' if known else 'NEW':<14} {c['title']} | {c['company']} | "
                      f"{c['location']} | {c['posted_date']}", flush=True)
            if not fresh:
                log("This page had nothing new to this run. End of the feed.")
                break
            start += PAGE
            time.sleep(a.delay + random.uniform(0, 2))
        return 0
    except KeyboardInterrupt:
        log("Stopped by you (Ctrl+C). Jobs already read are saved.")
        return 1
    finally:
        if vpn:
            vpn.stop()
        common.export_csv(conn, SOURCE, CSV_FILE)
        log(f"DONE: {total} jobs read, {new} new, {total - new} already stored, "
            f"{vpn.switches if vpn else 0} VPN connects, {conn.execute('select count(*) from jobs').fetchone()[0]} in the database")


def selftest():
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("ok   " if cond else "FAIL ") + name)
        ok &= bool(cond)

    html = ('<div class="base-search-card" data-entity-urn="urn:li:jobPosting:123"><h3 class="base-search-card__title"> Grad Analyst </h3>'
            '<h4 class="base-search-card__subtitle">Acme</h4><span class="job-search-card__location">London, England</span>'
            '<time datetime="2026-11-01">1 week ago</time></div>')
    j = parse_list(html)
    check("card parsed", len(j) == 1 and j[0]["job_id"] == "123" and j[0]["title"] == "Grad Analyst"
          and j[0]["company"] == "Acme" and j[0]["posted_date"] == "2026-11-01")
    check("clock", clock(0) == "00:00" and clock(125) == "02:05" and clock(3725) == "1:02:05")
    out = ANSI.sub("", "\x1b[32mConnected to 'United Kingdom #2589' (London). New IP: 103.214.47.142\x1b[0m")
    check("VPN output read", read_connected(out) == ("United Kingdom #2589", "London", "103.214.47.142"))
    check("quiet hides output", quiet(lambda: print("hidden") or 5) == (5, "hidden\n"))
    pool = build_pool({"Austria": ["Vienna", "Graz"], "Ireland": ["Dublin"]},
                      [{"id": 1, "name": "Austria", "cities": [{"id": 10, "name": "Vienna", "serverCount": 54}, {"id": 11, "name": "Graz", "serverCount": 3}]},
                       {"id": 2, "name": "Ireland", "cities": [{"id": 20, "name": "Dublin", "serverCount": 40}]}], 10)
    check("pool drops small cities", [p[3] for p in pool] == ["Vienna", "Dublin"])
    if os.path.exists(LOCATIONS_FILE):
        loc = read_locations_file()
        check("locations file", len(loc) == 22 and "London" in loc.get("United Kingdom", []) and "Fastest server" not in sum(loc.values(), []))
    print("ALL OK" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
