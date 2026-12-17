"""Follow Bright Network interstitial apply links in Safari and record where each one lands.

Reads brightnetwork_apply_links.csv (job_id, company, title, job_url, apply_interstitial_url, note).
For each chosen row: opens the interstitial link in a new Safari tab, watches the tab's URL until it leaves
brightnetwork.co.uk, saves that URL, closes the tab. It never opens Bright Network job pages and never edits
brightnetwork.py or the sqlite. The interstitial URL itself (it holds the account's user ids) is NOT written to the output.

Output: brightnetwork_apply_destinations.csv  (job_id, company, final_url, status, seconds). Resumable: rows already
in the output with status "ok" are skipped.

Usage:  python safari_trace_apply_links.py --test            10 rows: 7 normal + 3 with a blank company
        python safari_trace_apply_links.py --limit N         first N rows not done yet
        options: --delay S (seconds between links, default 5)  --wait S (give up on one link after S seconds, default 25)
"""
import argparse
import csv
import os
import subprocess
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
IN_CSV = os.path.join(HERE, "brightnetwork_apply_links.csv")
OUT_CSV = os.path.join(HERE, "brightnetwork_apply_destinations.csv")
FIELDS = ["job_id", "company", "final_url", "status", "seconds"]

SCRIPT = r'''
on run argv
	set theURL to item 1 of argv
	set maxWait to (item 2 of argv) as integer
	tell application "Safari"
		if (count of windows) is 0 then make new document
		tell front window
			set newTab to make new tab with properties {URL:theURL}
			set current tab to newTab
		end tell
	end tell
	set u to ""
	set ticks to maxWait * 4
	repeat ticks times
		delay 0.25
		try
			tell application "Safari" to set u to URL of newTab
		end try
		if u is not missing value then
			if u does not contain "brightnetwork.co.uk" and u starts with "http" then exit repeat
		end if
	end repeat
	try
		tell application "Safari" to close newTab
	end try
	return u
end run
'''


def trace(url, wait):
    r = subprocess.run(["osascript", "-e", SCRIPT, url, str(wait)], capture_output=True, text=True, timeout=wait + 30)
    if r.returncode != 0:
        return "", "error: " + r.stderr.strip()[:120]
    final = r.stdout.strip()
    host = urlparse(final).netloc
    if final.startswith("http") and "brightnetwork.co.uk" not in host:
        return final, "ok"
    return final.split("?")[0], "stayed on brightnetwork.co.uk (no redirect within %ss)" % wait


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--delay", type=float, default=5.0)
    ap.add_argument("--wait", type=int, default=25)
    args = ap.parse_args()

    with open(IN_CSV, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    done = set()
    if os.path.exists(OUT_CSV):
        with open(OUT_CSV, encoding="utf-8-sig", newline="") as f:
            done = {r["job_id"] for r in csv.DictReader(f) if r["status"] == "ok"}
    todo = [r for r in rows if r["job_id"] not in done]
    if args.test:
        normal = [r for r in todo if not r["note"].strip()][:7]
        blank = [r for r in todo if r["note"].strip()][:3]
        todo = normal + blank
    elif args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} links to follow ({len(done)} already done).", flush=True)

    new_file = not os.path.exists(OUT_CSV)
    with open(OUT_CSV, "a", encoding="utf-8-sig", newline="") as out:
        w = csv.DictWriter(out, FIELDS)
        if new_file:
            w.writeheader()
        for n, r in enumerate(todo, 1):
            t0 = time.time()
            final, status = trace(r["apply_interstitial_url"], args.wait)
            secs = round(time.time() - t0, 1)
            w.writerow({"job_id": r["job_id"], "company": r["company"], "final_url": final, "status": status, "seconds": secs})
            out.flush()
            print(f"[{n}/{len(todo)}] {r['job_id']} {r['company'][:30] or '(blank company)'} -> {status} {final[:90]} ({secs}s)", flush=True)
            time.sleep(args.delay)


if __name__ == "__main__":
    main()
