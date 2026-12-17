"""Shared run loop for the "many organisations, one database" sources (policy_orgs, intl_orgs).

Each organisation is read on its own: one that fails (blocked, page changed, feed gone) is reported and skipped, and
the others carry on. Jobs are saved with common.save_job under job_id "<org key>:<the feed's own id>".

Extra tables in the source's sqlite:
  org_runs(run_at, org, platform, listed, new, error)   one row per organisation per run
  job_order(job_id, pos)                                 every job listed at the last FULL run (all organisations,
                                                         no --limit/--org); the finder hides stored jobs not in it
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402
import feeds   # noqa: E402

UNK = common.UNK
MIN_DELAY = 1.0


class Known(set):
    """Stored ids of one organisation. With a budget (a --limit test run), once the budget is used up every other id
    also answers "known", so readers stop opening detail pages they would not save anyway."""
    budget = None

    def __contains__(self, x):
        if set.__contains__(self, x):
            return True
        if Known.budget is None:
            return False
        if Known.budget <= 0:
            return True
        Known.budget -= 1
        return False


def org_key(name):
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-").replace("--", "-")


def keep_old(conn, source, job):
    """A refresh that has no description (detail page skipped for a stored job) keeps the stored one."""
    row = conn.execute("SELECT description, posted_date, closing_date, salary, location FROM jobs WHERE source=? AND job_id=?",
                       (source, job["job_id"])).fetchone()
    if not row:
        return False
    if '"_title_from_url": true' in job["raw_record"]:
        old_title = conn.execute("SELECT title FROM jobs WHERE source=? AND job_id=?", (source, job["job_id"])).fetchone()[0]
        job["title"] = old_title or job["title"]
    for i, k in enumerate(("description", "posted_date", "closing_date", "salary", "location")):
        if job[k] in ("", UNK) and row[i] not in (None, "", UNK):
            job[k] = row[i]
    return True


def to_row(source, org, j):
    raw = {"org": org["name"], "platform": org["platform"], "slug": org["slug"], "item": j["raw"]}
    return {
        "job_id": f"{org_key(org['name'])}:{j['id']}", "source": source,
        "title": j["title"] or UNK, "company": j.get("company") or org.get("company") or org["name"],
        "location": j["location"] or org.get("location") or UNK, "salary": j["salary"] or UNK,
        "description": j["description"] or UNK, "posted_date": j["posted"] or UNK, "closing_date": j["closing"] or UNK,
        "job_url": j["url"] or UNK, "apply_url": j["apply_url"] or UNK,
        "raw_record": json.dumps(raw, ensure_ascii=False, default=str),
    }


def parse_args(label, argv=None):
    p = argparse.ArgumentParser(description=f"Collect every job from the {label} list of organisations.")
    p.add_argument("--limit", type=int, default=0, help="stop after saving this many jobs (a test run; closes nothing)")
    p.add_argument("--delay", type=float, default=MIN_DELAY, help=f"seconds between requests (minimum {MIN_DELAY})")
    p.add_argument("--org", action="append", default=[], help="only organisations whose name contains this (repeatable)")
    p.add_argument("--list", action="store_true", help="list the organisations and their feeds, then stop")
    p.add_argument("--chrome", nargs="?", const="http://127.0.0.1:9235", default=None,
                   help="read pages that block plain requests through a Chrome opened with open_chrome.command (port 9235)")
    p.add_argument("--all", action="store_true", help="no questions (accepted for the dashboard; this script never asks)")
    a = p.parse_args(argv)
    if a.delay < MIN_DELAY:
        p.error(f"--delay must be at least {MIN_DELAY}")
    return a


def run(source, label, orgs, db_file, csv_file, argv=None, custom=None):
    """custom: {platform name: function(org, delay, known) -> list of feeds.J dicts} for site-specific readers."""
    a = parse_args(label, argv)
    custom = custom or {}
    if a.list:
        for o in orgs:
            print(f"{o['name']:45} {o['platform']:15} {o['slug']}")
        print(f"{len(orgs)} organisations")
        return 0
    chosen = [o for o in orgs if not a.org or any(s.lower() in o["name"].lower() for s in a.org)]
    if not chosen:
        print("No organisation matches --org.")
        return 1
    full = not a.org and not a.limit
    if a.chrome:
        feeds.CDP["url"] = a.chrome
    else:
        chosen = [o for o in chosen if not o.get("chrome_only")] if not a.org else chosen
        skipped = [o["name"] for o in orgs if o.get("chrome_only") and o not in chosen]
        if skipped and not a.org:
            print(f"Skipping {len(skipped)} organisations whose pages need a real Chrome (run with --chrome): {', '.join(skipped)}", flush=True)
    conn = common.init_db(db_file)
    conn.execute("CREATE TABLE IF NOT EXISTS org_runs (run_at TEXT, org TEXT, platform TEXT, listed INTEGER, new INTEGER, error TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER)")
    conn.commit()
    run_at = datetime.now().isoformat(timespec="seconds")
    new = refreshed = saved = listed_total = 0
    failed, blocked, order = [], [], []
    print(f"{label}: {len(chosen)} organisations to read" + (" (full run)" if full else ""), flush=True)
    for oi, org in enumerate(chosen, 1):
        key = org_key(org["name"])
        known = Known(r[0].split(":", 1)[1] for r in conn.execute("SELECT job_id FROM jobs WHERE source=? AND job_id LIKE ?", (source, key + ":%")))
        if a.limit:
            Known.budget = max(0, a.limit - saved)
        print(f"--- org {oi}/{len(chosen)}: {org['name']} ({org['platform']})", flush=True)
        err, jobs = "", []
        try:
            if org["platform"] in custom:
                jobs = custom[org["platform"]](org, a.delay, known)
            else:
                jobs = feeds.read(org["platform"], org["slug"], a.delay, known, org.get("opts"))
        except feeds.Blocked as e:
            err = f"blocked: {e}"
            blocked.append(org["name"])
        except Exception as e:   # one organisation never stops the others
            err = f"{type(e).__name__}: {str(e)[:200]}"
            failed.append(org["name"])
        if err:
            print(f"    FAILED {org['name']}: {err}", flush=True)
        n_org = new_org = 0
        seen = set()
        for j in jobs:
            if not j["title"] or j["id"] in seen:
                continue
            seen.add(j["id"])
            row = to_row(source, org, j)
            order.append(row["job_id"])
            n_org += 1
            if a.limit and saved >= a.limit:
                continue
            existed = keep_old(conn, source, row)
            common.save_job(conn, row)
            saved += 1
            if existed:
                refreshed += 1
            else:
                new += 1
                new_org += 1
            print(f"[{saved}/{a.limit or '?'}] {'refreshed' if existed else 'new'} {row['title'][:90]} | {row['company']} | {row['location'][:40]}", flush=True)
        listed_total += n_org
        print(f"    {org['name']}: {n_org} jobs listed, {new_org} new", flush=True)
        conn.execute("INSERT INTO org_runs VALUES (?,?,?,?,?,?)", (run_at, org["name"], org["platform"], n_org, new_org, err))
        conn.commit()
        if a.limit and saved >= a.limit:
            print(f"Stopping: --limit {a.limit} reached.", flush=True)
            break
    if full and not failed and not blocked:
        conn.execute("DELETE FROM job_order")
        conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?,?)", [(j, i) for i, j in enumerate(order)])
        conn.commit()
        print("Full run: the list of live jobs (job_order) was replaced.", flush=True)
    elif full:
        # some organisations failed: keep their old jobs live, replace only the ones that were read
        good = {org_key(o["name"]) for o in chosen if o["name"] not in failed and o["name"] not in blocked}
        conn.executemany("DELETE FROM job_order WHERE job_id LIKE ?", [(k + ":%",) for k in good])
        conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?,?)", [(j, i) for i, j in enumerate(order)])
        conn.commit()
    feeds.chrome_close()
    common.flush_seen(conn)
    n = common.export_csv(conn, source, csv_file)
    stored = conn.execute("SELECT COUNT(*) FROM jobs WHERE source=?", (source,)).fetchone()[0]
    conn.close()
    print(f"{listed_total} jobs listed across {len(chosen)} organisations", flush=True)
    if failed:
        print(f"Failed ({len(failed)}): {', '.join(failed)}", flush=True)
    if blocked:
        print(f"Blocked ({len(blocked)}): {', '.join(blocked)}", flush=True)
    print(f"Summary: New jobs saved: {new}  Refreshed: {refreshed}  Listed: {listed_total}  Organisations: {len(chosen)} "
          f"(failed {len(failed)}, blocked {len(blocked)})  Stored: {stored}  CSV rows: {n}", flush=True)
    if blocked and len(blocked) == len(chosen):
        return 2
    return 1 if (failed or blocked) else 0
