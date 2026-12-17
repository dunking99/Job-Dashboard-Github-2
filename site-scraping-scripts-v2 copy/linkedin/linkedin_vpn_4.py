"""LinkedIn (logged-out guest feed) + NordVPN rotation. Built from linkedin.py + scrape_jobs.py + nordswitch.py.

  python linkedin_vpn_3.py --selftest            offline check of the parsing, clock and random picker
  python linkedin_vpn_3.py --show-pool           print the VPN locations it would use (no VPN, no scraping)
  python linkedin_vpn_3.py --max-jobs 50         small test: compare the printed jobs with the website
  python linkedin_vpn_3.py                       "graduate" in London until the feed ends
  python linkedin_vpn_4.py --no-vpn              no VPN: pause on the first block (you can switch by hand)
  python linkedin_vpn_4.py --resume              carry on from where the last run paused or quit
  python linkedin_vpn_4.py --start 400           begin at job position 400 (page 41)

It never just stops: at --max-jobs, on a problem (blocked out, VPN failing) or when you press Ctrl+C
(it finishes the page, then pauses) it waits for you. Enter = carry on, a number = that many more jobs, q = quit.
The position is saved after every page in linkedin_resume.json, so a closed window can still --resume.

Every line starts with [mm:ss] since the start. Every scraped job gets its own line.
On a block (HTTP 429) it switches to a random NordVPN location and carries on from the same page.
Exit codes: 0 finished / 1 error (VPN or network) / 2 stopped by blocks (switch limit, or --no-vpn).
"""
import sys, os, re, json, time, random, argparse, subprocess, signal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common
import requests
from bs4 import BeautifulSoup

SOURCE = "linkedin"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "linkedin.sqlite")
CSV_FILE = os.path.join(HERE, "linkedin_jobs.csv")
LOCATIONS_FILE = os.path.join(HERE, "nordvpn_locations_22.txt")
FEED = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
RESUME_FILE = os.path.join(HERE, "linkedin_resume.json")
COUNTRIES_API = "https://api.nordvpn.com/v1/servers/countries"
RECS_API = "https://api.nordvpn.com/v1/servers/recommendations"
IP_API = "https://ipinfo.io/json"
NORD_EXE = r"C:\Program Files\NordVPN\NordVPN.exe"
UA = "PersonalJobFinder/1.0"
PAGE = 10   # the feed returns 10 cards per request
T0 = time.time()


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
    """[(country_id, country, city_id, city, servers, code)] for the wanted countries/cities with enough servers."""
    pool = []
    for c in countries_json:
        if c["name"] not in wanted:
            continue
        for ct in c["cities"]:
            if ct["name"] in wanted[c["name"]] and ct.get("serverCount", 0) >= min_servers:
                pool.append((c["id"], c["name"], ct["id"], ct["name"], ct.get("serverCount", 0), c.get("code", "")))
    return pool


def ip_info():
    """Our public IP and country code (ipinfo.io), or None if the network is mid-switch."""
    try:
        return requests.get(IP_API, timeout=3).json()
    except Exception:
        return None


class Picker:
    """Random order with no visible pattern: every country (or city) is used once, in random order,
    before any repeats; the same one is never used twice in a row."""

    def __init__(self, pool, by):
        self.pool, self.by, self.bag, self.last = pool, by, [], None

    def next(self):
        if not self.bag:
            keys = list({p[1] for p in self.pool}) if self.by == "country" else [p[2] for p in self.pool]
            self.bag = random.sample(keys, len(keys))
        key = self.bag.pop()
        if key == self.last and self.bag:
            key, self.bag[0] = self.bag[0], key
        self.last = key
        if self.by == "country":
            return random.choice([p for p in self.pool if p[1] == key])   # random city inside that country
        return next(p for p in self.pool if p[2] == key)


def pick_server(city_id, used):
    """A random low-load server in that city, preferring ones not used yet this run."""
    r = requests.get(RECS_API, params={"filters[country_city_id]": city_id, "limit": 10}, timeout=15).json()
    if not r:
        raise RuntimeError("NordVPN returned no servers")
    fresh = [s for s in r if s["name"] not in used] or r
    return random.choice([s for s in fresh if s.get("load", 100) <= 50] or fresh)["name"]


class Vpn:
    """NordVPN through its own command line (NordVPN.exe -c -n <server>), checked by our public IP + country."""

    def __init__(self, pool, by, exe):
        if not os.path.exists(exe):
            raise SystemExit(f"NordVPN.exe not found at {exe} (use --nord-exe)")
        self.exe, self.picker, self.used, self.switches, self.ip = exe, Picker(pool, by), set(), 0, None

    def run(self, *args):
        try:
            subprocess.run([self.exe, *args], capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            pass   # the IP check decides whether it worked

    def start(self):
        log("Disconnecting NordVPN first, to read your own IP")
        self.run("-d")
        time.sleep(3)
        self.ip = (ip_info() or {}).get("ip")
        log(f"Your own IP: {self.ip}")

    def connect(self):
        _, country, city_id, city, _, code = self.picker.next()
        try:
            srv = pick_server(city_id, self.used)
        except Exception as e:
            log(f"Could not get a server in {city}, {country}: {str(e)[:100]}")
            return False
        log(f"Clicked connect: {city}, {country} (server {srv})")
        t = time.time()
        self.run("-c", "-n", srv)
        while time.time() - t < 120:   # ponytail: 2 min cap per connect, as in nordswitch.py
            info = ip_info()
            if info and info.get("ip") != self.ip and info.get("country") == code:
                self.ip = info["ip"]
                self.used.add(srv)
                self.switches += 1
                log(f"Connected: {city}, {country}, IP {self.ip} ({time.time() - t:.0f}s to connect)")
                return True
            time.sleep(1)
        log(f"Connect timed out after 120s ({city}, {country}). Giving up on this location")
        return False

    def stop(self):
        self.run("-d")
        log("VPN disconnected")


PAUSE = {"on": False}


def on_sigint(*_):
    if PAUSE["on"]:
        raise KeyboardInterrupt   # second Ctrl+C: quit
    PAUSE["on"] = True
    print("\n          Ctrl+C: will pause after this page (press Ctrl+C again to quit)", flush=True)


def parse_answer(text, default_n):
    """'' -> default_n, 'q' -> 'quit', '250' -> 250, anything else -> None (not understood)."""
    t = text.strip().lower()
    if t in ("q", "quit"):
        return "quit"
    if t == "":
        return default_n
    return int(t) if t.isdigit() and int(t) > 0 else None


def ask(reason, default_n, vpn):
    """Pause until you answer. Returns None to quit, else how many more jobs to read (0 = no new limit)."""
    if not sys.stdin.isatty():
        log(f"PAUSED: {reason}. No keyboard here, so stopping.")
        return None
    log(f"PAUSED: {reason}." + (" VPN still connected." if vpn else ""))
    signal.signal(signal.SIGINT, signal.default_int_handler)   # Ctrl+C while waiting = quit
    try:
        while True:
            more = f"Enter = {default_n} more jobs" if default_n else "Enter = carry on"
            try:
                ans = parse_answer(input(f"          {more}, a number = that many more jobs, q = quit: "), default_n)
            except (EOFError, KeyboardInterrupt):
                return None
            if ans == "quit":
                return None
            if ans is not None:
                break
            print("          (not understood)")
    finally:
        signal.signal(signal.SIGINT, on_sigint)
    if vpn and vpn.ip and (ip_info() or {}).get("ip") != vpn.ip:
        log("The VPN connection changed while paused. Reconnecting")
        vpn.connect()
    log("Resumed")
    return ans


def save_resume(keywords, location, start, total, path=None):
    json.dump({"keywords": keywords, "location": location, "start": start, "total": total}, open(path or RESUME_FILE, "w"))


def load_resume(keywords, location, path=None):
    """The saved start position for this same search, else 0."""
    try:
        d = json.load(open(path or RESUME_FILE))
    except (OSError, ValueError):
        return 0
    return d.get("start", 0) if (d.get("keywords"), d.get("location")) == (keywords, location) else 0


def clear_resume():
    try:
        os.remove(RESUME_FILE)
    except OSError:
        pass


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
    ap.add_argument("--nord-exe", default=NORD_EXE, help="path to NordVPN.exe")
    ap.add_argument("--start", type=int, default=0, help="begin at this job position (0, 10, 20 ...)")
    ap.add_argument("--resume", action="store_true", help="begin where the last run paused or quit")
    ap.add_argument("--chunk", type=int, default=100, help="how many more jobs a bare Enter gives at a pause")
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
    vpn, seen, new, total, blocks_in_a_row, code = None, set(), 0, 0, 0, 0
    start = a.start or (load_resume(a.keywords, a.location) if a.resume else 0)
    limit, switch_cap = a.max_jobs, a.max_switches
    signal.signal(signal.SIGINT, on_sigint)

    def go_on(reason, default_n=0):
        """Pause on a limit or a problem. True = carry on (maybe with a new job limit), False = quit."""
        nonlocal limit
        n = ask(reason, default_n, vpn)
        if n is None:
            return False
        if n:
            limit = total + n
        return True

    log(f'Run: "{a.keywords}" in {a.location}, {PAGE} jobs per page, '
        f'{"no VPN" if a.no_vpn else f"VPN: random {a.by} each switch, {len(pool)} cities in {len({p[1] for p in pool})} countries"}')
    try:
        if not a.no_vpn:
            vpn = Vpn(pool, a.by, a.nord_exe)
            vpn.start()
            while not (vpn.connect() or vpn.connect()):
                if not go_on("Could not connect to the VPN (two locations tried)"):
                    return 1
        log(f"Scraper started, page {start // PAGE + 1}" + (f" (skipping the first {start} jobs)" if start else ""))
        while True:
            if limit and total >= limit:
                if not go_on(f"reached {total} jobs, next start={start}", a.max_jobs or a.chunk):
                    return 0
                continue
            if PAUSE["on"]:
                PAUSE["on"] = False
                if not go_on(f"paused by you, next start={start}"):
                    return 0
                continue
            page = start // PAGE + 1
            try:
                r = http.get(FEED, params={"keywords": a.keywords, "location": a.location, "start": start},
                             headers={"User-Agent": UA}, timeout=20, allow_redirects=False)
            except requests.RequestException as e:
                log(f"Network error at page {page}: {str(e)[:120]}")
                blocks_in_a_row += 1
                if blocks_in_a_row > 3:
                    if not go_on("Network keeps failing"):
                        return 1
                    blocks_in_a_row = 0
                    continue
                time.sleep(5)
                continue
            if r.status_code in (429, 403, 999) or 300 <= r.status_code < 400:
                log(f"BLOCKED at page {page} (start={start}, HTTP {r.status_code}). Total so far: {total} jobs")
                if a.no_vpn:
                    if not go_on("Blocked, and there is no VPN (switch your connection by hand if you like)"):
                        return 2
                    continue
                if vpn.switches >= switch_cap:
                    if not go_on(f"Reached the limit of {switch_cap} VPN switches"):
                        return 2
                    switch_cap += a.max_switches
                    continue
                blocks_in_a_row += 1
                if blocks_in_a_row > 5:
                    if not go_on("Blocked 5 times in a row, even after switching"):
                        return 2
                    blocks_in_a_row = 0
                    continue
                log("Switching VPN location")
                if not vpn.connect():
                    time.sleep(5)
                    log("Trying once more")
                    if not vpn.connect():
                        if not go_on("Could not connect to a new location"):
                            return 1
                        continue
                http = requests.Session()   # fresh session: drop any cookies LinkedIn tied to the old IP
                http.trust_env = False
                log(f"Scraper resumed, page {page} (fresh session, no cookies)")
                continue
            if r.status_code != 200:
                if not go_on(f"Unexpected HTTP {r.status_code} at page {page}"):
                    return 1
                continue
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
            save_resume(a.keywords, a.location, start, total)
            time.sleep(a.delay + random.uniform(0, 2))
        clear_resume()   # the feed ended: nothing left to resume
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
        if load_resume(a.keywords, a.location):
            log(f"To carry on later: python linkedin_vpn_4.py --resume   (next start={load_resume(a.keywords, a.location)})")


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
    pool = build_pool({"Austria": ["Vienna", "Graz"], "Ireland": ["Dublin"]},
                      [{"id": 1, "name": "Austria", "cities": [{"id": 10, "name": "Vienna", "serverCount": 54}, {"id": 11, "name": "Graz", "serverCount": 3}]},
                       {"id": 2, "name": "Ireland", "cities": [{"id": 20, "name": "Dublin", "serverCount": 40}]}], 10)
    check("pool drops small cities", [p[3] for p in pool] == ["Vienna", "Dublin"])
    big = [(i, f"C{i}", i * 10 + k, f"T{i}{k}", 50, "XX") for i in range(5) for k in range(3)]
    pk = Picker(big, "country")
    draw = [pk.next()[1] for _ in range(15)]
    check("answers", parse_answer("", 100) == 100 and parse_answer("q", 100) == "quit" and parse_answer("250", 100) == 250
          and parse_answer("x", 100) is None and parse_answer("0", 100) is None)
    import tempfile
    rf = os.path.join(tempfile.mkdtemp(), "r.json")
    save_resume("graduate", "London", 400, 400, rf)
    check("resume saved and read back", load_resume("graduate", "London", rf) == 400 and load_resume("other", "London", rf) == 0
          and load_resume("graduate", "London", rf + "x") == 0)
    check("picker: every country once per round", all(len(set(draw[i:i + 5])) == 5 for i in (0, 5, 10)))
    check("picker: never the same country twice in a row", all(x != y for x, y in zip(draw, draw[1:])))
    pc = Picker(big, "city")
    d2 = [pc.next()[2] for _ in range(30)]
    check("picker by city: every city once per round", len(set(d2[:15])) == 15 and len(set(d2[15:])) == 15)
    if os.path.exists(LOCATIONS_FILE):
        loc = read_locations_file()
        check("locations file", len(loc) == 22 and "London" in loc.get("United Kingdom", []) and "Fastest server" not in sum(loc.values(), []))
    print("ALL OK" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
