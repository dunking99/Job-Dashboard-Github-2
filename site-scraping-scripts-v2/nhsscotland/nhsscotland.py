"""NHS Scotland Jobs (apply.jobs.scot.nhs.uk, the JobTrain portal for all NHS Scotland health boards). Built 25 Nov 2026.

Bulk route (found 25 Nov 2026, no login): the search page loads its result cards from
    GET https://apply.jobs.scot.nhs.uk/Home/_JobCard?Skip=<n>
12 cards per call, plus a hidden field totalMatchRecords (the site's own count). ~840 jobs = ~70 requests (~2 min).
Each card has: title, job reference, salary, closing date, job family, location, employment type, hours, live date,
employer (NHS board), department and the JobDetail link.

Descriptions (optional, --details): https://apply.jobs.scot.nhs.uk/Job/JobDetail?JobId=<id>, 1 request per job.

Usage:  python nhsscotland.py [--limit 5] [--details] [--details-only] [--delay 1]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "nhsscotland", "NHS Scotland Jobs"
HERE = Path(__file__).resolve().parent
BASE = "https://apply.jobs.scot.nhs.uk"
CARDS = BASE + "/Home/_JobCard"
DETAIL = BASE + "/Job/JobDetail?JobId={}"
MIN_DELAY = 1.0
PAGE = 12
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+44\s?|\b0)\d[\d\s]{8,12}\d")


def parse_cards(h):
    total = re.search(r'id="totalMatchRecords"\s+value="(\d+)"', h)
    total = int(total.group(1)) if total else None
    links = [m for m in re.finditer(r'href="/Job/JobDetail\?JobId=(\d+)"', h)]
    jobs, seen = [], set()
    # split the fragment at each JobDetail link's card: take text from one link to the next
    bounds = [m.start() for m in links] + [len(h)]
    starts = []
    for i, m in enumerate(links):
        if m.group(1) in seen:
            continue
        seen.add(m.group(1))
        starts.append((m.group(1), i))
    # cards: the link (title) comes first inside each card; fields follow until the next card
    card_re = re.compile(r'<div[^>]+class="[^"]*\bjob-card\b', re.I)
    card_pos = [m.start() for m in card_re.finditer(h)]
    if not card_pos:
        card_pos = bounds[:-1]
    card_pos.append(len(h))
    for i in range(len(card_pos) - 1):
        chunk = h[card_pos[i]:card_pos[i + 1]]
        m = re.search(r'JobDetail\?JobId=(\d+)', chunk)
        if not m:
            continue
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", chunk))
        t = t.replace("&nbsp;", " ")
        parts = [x.strip() for x in t.split("|") if x.strip() and x.strip() not in ("&nbsp;",)]
        fields = {}
        for k in range(len(parts) - 1):
            if parts[k].endswith(":"):
                fields.setdefault(parts[k][:-1], parts[k + 1])
        flags = {"New", "Closing Soon", "More..", "Save", "Saved"}
        tm = re.search(r'data-testid="a-job-detail-([^"]+)"', chunk)
        title = g.common.clean(tm.group(1)) if tm else next((p for p in parts if p not in flags and not p.endswith(":") and len(p) > 2), g.UNK)
        jobs.append({"id": m.group(1), "title": title, "fields": fields})
    return total, jobs


def to_job(c):
    f = c["fields"]
    return {
        "job_id": c["id"], "title": g.txt(c["title"]),
        "company": g.txt(f.get("Employer (NHS Board)") or f.get("Employer")),
        "location": g.txt(f.get("Location")), "salary": g.txt(f.get("Salary")),
        "description": g.UNK, "posted_date": g.iso(f.get("Live date")), "closing_date": g.iso(f.get("Closing date")),
        "job_url": DETAIL.format(c["id"]), "apply_url": g.UNK,
        "raw_record": {"card": f, "details": False},
    }


def details(http, jid):
    """Job page -> (description from the 'Job Advert' block, apply link). The apply link is JobTrain's own form."""
    h = http.get(DETAIL.format(jid)).text
    m = re.search(r'href="(/DecideInternalExternal/[^"]+)"', h)
    apply_url = BASE + m.group(1).replace("&amp;", "&") if m else g.UNK
    k = h.find('class="job-advert__media-rich')
    body = h[k:] if k >= 0 else h[h.find('id="jobDetailsPage"'):]
    for stop in ('class="job-advert__links', 'data-testid="div-bottom-job-apply-button"'):
        e = body.find(stop)
        if e > 0:
            body = body[:e]
            break
    body = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", "", "<div " + body)
    text = g.html_to_text(body, limit=20000)
    if text != g.UNK:
        text = PHONE_RE.sub("[phone removed]", EMAIL_RE.sub("[email removed]", text))
    return text, apply_url


def main():
    p = g.base_args("NHS Scotland Jobs connector", MIN_DELAY)
    p.add_argument("--details", action="store_true")
    p.add_argument("--details-only", action="store_true")
    a = p.parse_args()
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "nhsscotland.sqlite", "nhsscotland_jobs.csv", a)
    blocked = complete = False
    try:
        if not a.details_only:
            skip, total, empty = 0, None, 0
            while total is None or skip < total:
                h = http.get(CARDS, params={"Skip": skip}).text
                t, cards = parse_cards(h)
                if total is None:
                    total = t or 0
                    run.total(total)
                if not cards:
                    empty += 1
                    if empty >= 2:
                        break
                for c in cards:
                    job = to_job(c)
                    if job["job_id"] in run.order:
                        continue
                    run.listed(job["job_id"])
                    if run.known(job["job_id"]) and not a.force:
                        run.conn.execute("UPDATE jobs SET closing_date=? WHERE source=? AND job_id=?",
                                         (job["closing_date"], SOURCE, job["job_id"]))
                        run.skip(job["title"], job["company"])
                    else:
                        run.save(job)
                    if a.limit and run.n >= a.limit:
                        break
                run.conn.commit()
                if a.limit and run.n >= a.limit:
                    break
                skip += PAGE
            complete = not a.limit and total is not None and len(set(run.order)) >= 0.9 * total
        if a.details or a.details_only:
            todo = [r[0] for r in run.conn.execute(
                "SELECT job_id FROM jobs WHERE source=? AND raw_record LIKE '%\"details\": false%' ORDER BY rowid", (SOURCE,))]
            if a.limit and a.details_only:
                todo = todo[:a.limit]
            print(f"Job pages to read: {len(todo)}", flush=True)
            for i, jid in enumerate(todo, 1):
                try:
                    desc, apply_url = details(http, jid)
                except g.Blocked:
                    raise
                except Exception as e:
                    run.fail(jid, e)
                    continue
                row = run.conn.execute("SELECT title, company, raw_record FROM jobs WHERE source=? AND job_id=?", (SOURCE, jid)).fetchone()
                raw = json.loads(row[2] or "{}")
                raw["details"] = True
                run.conn.execute("UPDATE jobs SET description=?, apply_url=?, raw_record=? WHERE source=? AND job_id=?",
                                 (desc, apply_url, json.dumps(raw, ensure_ascii=False), SOURCE, jid))
                run.conn.commit()
                print(f"[{i}/{len(todo)}] details {row[0]} | {row[1]}", flush=True)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    sys.exit(run.finish(complete and not blocked, blocked))


if __name__ == "__main__":
    main()
