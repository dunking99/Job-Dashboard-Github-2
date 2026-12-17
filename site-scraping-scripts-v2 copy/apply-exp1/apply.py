"""Semi-automatic applying: read each job's application questions, collect Alex's answers once, fill the form, STOP before Submit.

  apply.py extract [--bands Strong Possible] [--limit N] [--job SITE:JOB_ID]   read the questions of open, well-scored jobs
  apply.py todo                      write answers_to_write.csv: every question that still needs an answer from Alex
  apply.py import [file]             read Alex's answers back from answers_to_write.csv (blank rows are ignored)
  apply.py status                    which jobs are ready to fill, which still need answers
  apply.py extract --browser         read forms that have no public question list (SmartRecruiters, Pinpoint, Teamtailor...)
                                     in the apply Chrome: page 1 only, nothing is typed or sent
  apply.py fill SITE:JOB_ID [--test] open the job's form in the "apply" Chrome (port 9224), fill it, and stop.
                                     It never clicks Submit: Alex checks the page and presses it himself.
       --continue                    carry on in the tab that is already open (after you filled a page by hand)
       --create-account              allowed to make an account on that site with your details (password -> Keychain)
       --url URL --platform NAME     fill any form link (no job needed; with --test for trying a filler)

Platforms: Greenhouse (in this file, unchanged) + one module per platform in fillers/ (Workday, Oleeo, Oracle,
SmartRecruiters, iCIMS, SuccessFactors, Ashby, Workable, Lever, Pinpoint, Teamtailor, Milkround, Civil Service Jobs...).
The platform comes from portals.sqlite (resolve_portals.py) or the job's own links (platform_of). See FILLERS.md.
Passwords: macOS Keychain only (keychain.py), never in files or logs.

Answers are reused: a profile field (name, email, degree...) comes from applicant.json; a choice question answered once
("Do you require visa sponsorship?") is reused for every job with the same wording; written answers are per company and
question, so "Why QRT?" is never pasted into a Citadel form.
"""
import argparse
import csv
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
DB = HERE / "apply.sqlite"
TODO = HERE / "answers_to_write.csv"
UA = {"User-Agent": "PersonalJobFinder/1.0"}
CDP = "http://127.0.0.1:9224"

sys.path.insert(0, str(ROOT))

# ---------------------------------------------------------------- platforms
PLATFORMS = [("greenhouse", "Greenhouse"), ("grnh.se", "Greenhouse"), ("myworkdayjobs", "Workday"), ("workday", "Workday"),
             ("oraclecloud", "Oracle"), ("taleo", "Oracle"), ("successfactors", "SuccessFactors"), ("sapsf", "SuccessFactors"),
             ("oleeo", "Oleeo"), ("tal.net", "Oleeo"), ("avature", "Avature"), ("lever.co", "Lever"), ("ashbyhq", "Ashby"),
             ("smartrecruiters", "SmartRecruiters"), ("workable", "Workable"), ("icims", "iCIMS"), ("pinpointhq", "Pinpoint"),
             ("civilservicejobs", "Civil Service Jobs"), ("teamtailor", "Teamtailor"),
             ("jobs.nhs.uk", "NHS Jobs"), ("trac.jobs", "Trac"), ("eploy.net", "Eploy"), ("webitrent", "iTrent"),
             ("eu-careers.europa.eu", "EPSO"), ("epso.europa.eu", "EPSO"), ("careers.un.org", "UN Inspira"), ("inspira.un.org", "UN Inspira"),
             ("jobs.scot.nhs.uk", "JobTrain"), ("jobtrain", "JobTrain"), ("jobsgopublic", "Jobs Go Public"),
             ("eightfold", "Eightfold"), ("careers.britishcouncil.org", "Eightfold")]


def platform_of(*urls):
    for u in urls:
        low = (u or "").lower()
        for key, name in PLATFORMS:
            if key in low:
                return name
    return ""


def greenhouse_ids(job_id, *urls):
    """(board slug, job number) from an ATS job id like greenhouse:slug:123 or any Greenhouse link."""
    m = re.match(r"greenhouse:([^:]+):(\d+)$", job_id or "")
    if m:
        return m.group(1), m.group(2)
    for u in urls:
        u = u or ""
        m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([A-Za-z0-9_-]+)/jobs/(\d+)", u)
        if m:
            return m.group(1), m.group(2)
        m = re.search(r"[?&]for=([A-Za-z0-9_-]+).*?[?&]token=(\d+)", u)
        if m:
            return m.group(1), m.group(2)
    return None


# ---------------------------------------------------------------- database
def db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
        company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
    CREATE TABLE IF NOT EXISTS questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
        options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
    CREATE TABLE IF NOT EXISTS answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
    """)
    return c


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def word_limit(label):
    m = re.search(r"(\d{2,4})\s*(?:words|word limit|-word)", label or "", re.I) or re.search(r"(?:max(?:imum)?|limit|up to)\D{0,15}(\d{2,4})\s*words", label or "", re.I)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- profile fields (applicant.json)
# label pattern -> applicant key. First match wins; checked against the lower-cased question label.
PROFILE = [
    (r"^preferred (first )?name", "preferred_name"), (r"^first name|^given name|^forename", "first_name"),
    (r"^last name|^surname|^family name", "last_name"), (r"e-?mail", "email"), (r"phone|mobile", "phone"),
    (r"linkedin", "linkedin"), (r"^website|portfolio|github", "website"), (r"pronoun", "pronouns"),
    (r"(current|most recent)? ?(school|university|institution) ?(name)?$|^school$|^university", "school"),
    (r"^(current )?(academic )?degree( type| level)?$|^degree", "degree"),
    (r"^(field of study|major)\b|^undergraduate qualification - degree & major|^(academic )?discipline|^subject|subject (of study|studied)|degree subject", "field_of_study"),
    (r"(expected |anticipated )?grad(uation)? date|graduat\w* (month|year|date)|when do you graduate", "graduation_month_year"),
    (r"predicted grade|degree classification|^grade", "grade"),
    (r"sponsor|require (a )?visa|need (a )?visa", "visa_sponsorship"),
    (r"right to work|(authori[sz]ed|entitled|eligible|permitted) to work|legally (authori[sz]ed|entitled|eligible)", "right_to_work_uk"),
    (r"^(how|where) did you (hear|find|learn)|^source\b", "heard_about"), (r"^(current )?(city|location)$|where are you (currently )?based", "city"),
    (r"^country", "country"), (r"start date|available to start|availability", "available_from"),
]
FILE_FIELDS = {"resume": "cv_file", "cover_letter": "cover_letter_file"}


def profile_key(label):
    low = (label or "").lower().strip()
    for pat, key in PROFILE:
        if re.search(pat, low):
            return key
    return None


# ---------------------------------------------------------------- Greenhouse reader
def gh_fetch(slug, num):
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{num}?questions=true"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None          # job taken down
        raise


def gh_questions(d):
    out, pos = [], 0
    for q in d.get("questions", []) + (d.get("location_questions") or []):
        label = (q.get("label") or "").strip()
        fields = q.get("fields") or []
        types = [f.get("type") for f in fields]
        for f in fields:
            t, name = f.get("type"), f.get("name")
            if t == "textarea" and "input_file" in types:
                continue                                  # CV / cover letter: the file box is enough
            if name in ("latitude", "longitude"):
                continue                                  # filled by the page itself when a city is picked
            if name == "location":
                kind = "location"
            elif t == "input_file":
                kind = "file"
            elif t == "textarea":
                kind = "written"
            elif t in ("multi_value_single_select", "multi_value_multi_select"):
                kind = "choice" if t.endswith("single_select") else "multichoice"
            else:
                kind = "text"
            opts = [v.get("label") for v in f.get("values") or []]
            pos += 1
            out.append((pos, name, label, kind, int(bool(q.get("required"))), json.dumps(opts), word_limit(label)))
    return out


# ---------------------------------------------------------------- extract
def candidate_jobs(bands, only=None):
    """Open, non-duplicate jobs in the wanted bands, with their links (read-only from the source DBs)."""
    import sources
    S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
    status = {}
    if (ROOT / "lifecycle.sqlite").exists():
        L = sqlite3.connect(f"file:{ROOT / 'lifecycle.sqlite'}?mode=ro", uri=True)
        status = {(s, j): st for s, j, st in L.execute("select site, job_id, status from status")}
    want = {}
    q = "select site, job_id, title, company, score, band from scores where dup = 0 and band in (%s)" % ",".join("?" * len(bands))
    for site, jid, title, comp, score, band in S.execute(q, bands):
        if only and (site, jid) != only:
            continue
        if status.get((site, jid)) == "closed":
            continue
        want.setdefault(site, {})[jid] = (title, comp, score, band)
    for site, jobs in want.items():
        path = None
        if site in sources.SOURCES:
            try:
                path = sources.db_path(site)
            except Exception:
                path = None
        if not path or not os.path.exists(path):
            cands = [p for p in (ROOT / site).glob("*.sqlite") if p.stat().st_size > 0]
            path = str(max(cands, key=lambda p: p.stat().st_size)) if cands else None
        if not path:
            continue
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        for jid, ju, au, cd in c.execute("select job_id, job_url, apply_url, closing_date from jobs"):
            if jid in jobs:
                title, comp, score, band = jobs[jid]
                yield site, jid, ju or "", au or "", cd or "", title, comp, score, band


def cmd_extract(a):
    c = db()
    only = tuple(a.job.split(":", 1)) if a.job else None
    found = done = gone = 0
    if a.browser:
        return extract_browser(a)
    other = {"found": 0, "done": 0, "gone": 0}
    for site, jid, ju, au, cd, title, comp, score, band in candidate_jobs(a.bands, only):
        plat = platform_of(au, ju, jid)
        if plat != "Greenhouse":
            if not a.greenhouse_only:
                extract_other(a, c, other, site, jid, ju, au, cd, title, comp, score, band)
            continue
        if a.platforms and "Greenhouse" not in a.platforms:
            continue
        ids = greenhouse_ids(jid, au, ju)
        if not ids:
            continue
        key = f"{site}:{jid}"
        found += 1
        if not a.refresh and c.execute("select 1 from jobs where key=? and state!='error'", (key,)).fetchone():
            continue
        if a.limit and done >= a.limit:
            break
        try:
            d = gh_fetch(*ids)
        except Exception as e:
            c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                      (key, site, jid, plat, "", title, comp, score, band, cd, "error", datetime.now().isoformat(timespec="seconds")))
            print(f"[{done + 1}] ERROR {comp} - {title}: {e}", flush=True)
            done += 1
            continue
        state = "gone" if d is None else "read"
        form = (d or {}).get("absolute_url") or f"https://job-boards.greenhouse.io/{ids[0]}/jobs/{ids[1]}"
        deadline = ((d or {}).get("application_deadline") or cd or "")[:10]
        c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (key, site, jid, plat, form, title, comp, score, band, deadline, state, datetime.now().isoformat(timespec="seconds")))
        c.execute("delete from questions where key=?", (key,))
        if d:
            for row in gh_questions(d):
                c.execute("insert into questions values(?,?,?,?,?,?,?,?)", (key,) + row)
        else:
            gone += 1
        done += 1
        nq = c.execute("select count(*), sum(kind='written') from questions where key=?", (key,)).fetchone()
        print(f"[{done}] {state:4} {band:8} {comp} - {title}: {nq[0]} questions, {nq[1] or 0} written", flush=True)
        c.commit()
        time.sleep(a.delay)
    c.commit()
    print(f"Summary: {found} Greenhouse jobs in the chosen bands, {done} read now ({gone} taken down).")
    if not a.greenhouse_only:
        print(f"Other platforms: {other['found']} jobs with a filler, {other['done']} read now ({other['gone']} taken down). "
              f"Jobs marked 'browser' get their questions from  apply.py extract --browser  or the first fill.")


# ---------------------------------------------------------------- other platforms (fillers/)
PORTALS = HERE / "portals.sqlite"
_PORTALS = {}


def portal(site, jid):
    """(final_url, platform) found by resolve_portals.py, or ('', '')."""
    if not _PORTALS and PORTALS.exists():
        P = sqlite3.connect(f"file:{PORTALS}?mode=ro", uri=True)
        _PORTALS.update({(s, j): (u or "", pl or "") for s, j, u, pl in P.execute("select site, job_id, final_url, platform from portals")})
        _PORTALS.setdefault(("", ""), ("", ""))
    return _PORTALS.get((site, jid), ("", ""))


def has_filler(plat):
    import fillers
    return plat == "Greenhouse" or bool(fillers.name_for(plat))


def job_platform(site, jid, ju="", au=""):
    purl, pplat = portal(site, jid)
    plat = platform_of(au, ju, jid)
    if plat == "Greenhouse":
        return plat, au or ju
    return (pplat or plat), (purl or au or ju)


def extract_other(a, c, cnt, site, jid, ju, au, cd, title, comp, score, band):
    import fillers
    plat, url = job_platform(site, jid, ju, au)
    if (a.platforms and plat not in a.platforms) or not url:
        return
    mod = fillers.get(plat)
    if not mod:
        return
    key = f"{site}:{jid}"
    cnt["found"] += 1
    if not a.refresh and c.execute("select 1 from jobs where key=? and state!='error'", (key,)).fetchone():
        return
    if a.limit and cnt["done"] >= a.limit:
        return
    job = {"key": key, "site": site, "job_id": jid, "url": url, "title": title, "company": comp, "deadline": cd}
    now = datetime.now().isoformat(timespec="seconds")
    try:
        r = mod.read(job) if hasattr(mod, "read") else None
    except Exception as e:
        c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (key, site, jid, mod.NAME, url, title, comp, score, band, cd, "error", now))
        print(f"[{cnt['done'] + 1}] ERROR {plat} {comp} - {title}: {type(e).__name__}: {str(e)[:100]}", flush=True)
        cnt["done"] += 1
        c.commit()
        return
    if r is None:
        r = {"state": "browser", "form_url": getattr(mod, "form_url", lambda u: u)(url), "deadline": cd, "questions": []}
    c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (key, site, jid, mod.NAME, r["form_url"], title, comp, score, band, (r.get("deadline") or cd or "")[:10], r["state"], now))
    c.execute("delete from questions where key=?", (key,))
    for row in r["questions"]:
        c.execute("insert or replace into questions values(?,?,?,?,?,?,?,?)", (key,) + tuple(row))
    cnt["done"] += 1
    cnt["gone"] += r["state"] == "gone"
    nq = len(r["questions"])
    print(f"[{cnt['done']}] {r['state']:7} {mod.NAME:15} {band:8} {comp} - {title}: "
          f"{nq if r['state'] == 'read' else '-'} questions", flush=True)
    c.commit()
    time.sleep(a.delay)


def connect_chrome(p, cdp):
    try:
        return p.chromium.connect_over_cdp(cdp)
    except Exception:
        sys.exit("The apply Chrome is not open. Double-click apply/open_chrome_apply.command first.")


def extract_browser(a):
    """Open each 'browser' job of a public-form platform, go to the form, record page 1's questions. Types nothing."""
    import fillers
    from fillers import engine
    from playwright.sync_api import sync_playwright
    c = db()
    rows = c.execute("select key, platform, form_url, company, title from jobs where state='browser' order by score desc").fetchall()
    rows = [r for r in rows if fillers.get(r[1]) and not getattr(fillers.get(r[1]), "ACCOUNT", True)
            and (not a.platforms or r[1] in a.platforms) and (not a.job or r[0] == a.job)]
    if a.limit:
        rows = rows[:a.limit]
    print(f"{len(rows)} public forms to read in the browser.")
    with sync_playwright() as p:
        ctxb = connect_chrome(p, a.cdp).contexts[0]
        for n, (key, plat, url, comp, title) in enumerate(rows, 1):
            mod = fillers.get(plat)
            page = ctxb.new_page()
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
                back = re.sub(r"/(applications/new|application|apply/?)$", "", url.split("?")[0])
                if resp is not None and resp.status >= 400 and back != url.split("?")[0]:
                    page.goto(back, wait_until="domcontentloaded", timeout=45000)   # form link 404: start from the job page
                ctx = {"page": page, "me": {}, "test": True}
                if hasattr(mod, "start"):
                    mod.start(page, ctx)
                page = ctx.get("page", page)
                page.wait_for_timeout(2500)
                fields = [f for f in engine.scan(page) if f.get("type") != "password"]
                if not fields and engine.job_gone(page):
                    c.execute("update jobs set state='gone' where key=?", (key,))
                    c.commit()
                    print(f"[{n}] gone    {plat:15} {comp} - {title}: the site says it is closed", flush=True)
                    continue
                c.execute("delete from questions where key=?", (key,))
                engine.record(c, key, 1, fields)
                print(f"[{n}] {plat:15} {comp} - {title}: {len(fields)} questions on page 1", flush=True)
            except Exception as e:
                print(f"[{n}] ERROR {plat} {comp} - {title}: {type(e).__name__}: {str(e)[:100]}", flush=True)
            finally:
                try:
                    page.close()
                except Exception:
                    pass
            time.sleep(a.delay)


# ---------------------------------------------------------------- answers
def answer_for(c, me, key, company, field, label, kind):
    """(answer, where it came from) or (None, None)."""
    if kind == "file":
        p = me.get(FILE_FIELDS.get(field, ""), "")
        return (p, "applicant.json") if p else (None, None)
    pk = profile_key(label)
    if pk and me.get(pk):
        return me[pk], "applicant.json"
    n = norm(label)
    r = c.execute("select answer from answers where scope=? and qtext=?", (norm(company), n)).fetchone()
    if r:
        return r[0], "your answer for this company"
    if kind != "written":
        r = c.execute("select answer from answers where scope='*' and qtext=?", (n,)).fetchone()
        if r:
            return r[0], "your answer (reused)"
    return None, None


def load_me(test=False):
    p = HERE / ("applicant.test.json" if test else "applicant.json")
    return {k: v for k, v in json.load(open(p)).items() if not k.startswith("_")}


def cmd_todo(a):
    c, me = db(), load_me(a.test)
    rows, seen, uses, strong = [], set(), {}, {}
    for key, comp, title, band, dl in c.execute("select key, company, title, band, deadline from jobs where state in ('read', 'browser') "
                                                "order by score desc"):
        for field, label, kind, req, opts, wl in c.execute(
                "select field, label, kind, required, options, word_limit from questions where key=? order by pos", (key,)).fetchall():
            if not req and kind == "written":
                pass
            elif not req:
                continue
            if answer_for(c, me, key, comp, field, label, kind)[0] is not None:
                continue
            if kind == "file" or profile_key(label):
                continue                       # comes from applicant.json once that is filled in
            scope = comp if kind == "written" else "*"
            dedup = (norm(scope), norm(label))
            uses.setdefault(dedup, set()).add(key)
            if band == "Strong":
                strong.setdefault(dedup, set()).add(key)
            if dedup in seen:
                continue
            seen.add(dedup)
            o = json.loads(opts)
            rows.append({"company": scope if kind == "written" else "(any company)", "job": f"{comp} - {title}" if kind == "written" else "",
                         "deadline": dl if kind == "written" else "", "question": label, "type": kind, "required": "yes" if req else "no",
                         "word_limit": wl or "", "options": " | ".join(o[:40]), "your_answer": "", "_k": dedup})
    for r in rows:
        k = r.pop("_k")
        r["jobs_it_unlocks"] = len(uses[k])
        r["strong_jobs"] = len(strong.get(k, ()))
    rows.sort(key=lambda r: (r["type"] == "written", -r["strong_jobs"], -r["jobs_it_unlocks"], r["company"]))
    order = ["jobs_it_unlocks", "strong_jobs", "type", "question", "options", "word_limit", "your_answer", "company", "job", "deadline", "required"]
    rows = [{k: r[k] for k in order} for r in rows]
    with open(TODO, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["question"])
        w.writeheader()
        w.writerows(rows)
    nw = sum(r["type"] == "written" for r in rows)
    print(f"Wrote {TODO.name}: {len(rows)} questions to answer ({len(rows) - nw} choice/short ones answered once for every job, "
          f"{nw} written answers per company). Fill the 'your_answer' column, save, then run: apply.py import")


def cmd_import(a):
    c, n = db(), 0
    with open(a.file or TODO, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ans = (r.get("your_answer") or "").strip()
            if not ans:
                continue
            scope = "*" if r["company"] == "(any company)" else norm(r["company"])
            c.execute("insert or replace into answers values(?,?,?,?)", (scope, norm(r["question"]), ans, datetime.now().isoformat(timespec="seconds")))
            n += 1
    c.commit()
    print(f"Saved {n} answers.")


def readiness(c, me, key, comp):
    missing = []
    for field, label, kind, req in c.execute("select field, label, kind, required from questions where key=? order by pos", (key,)).fetchall():
        if req and answer_for(c, me, key, comp, field, label, kind)[0] is None:
            missing.append(label)
    return missing


def cmd_status(a):
    c, me = db(), load_me(a.test)
    jobs = c.execute("select key, company, title, band, deadline, state from jobs order by (deadline = ''), deadline, score desc").fetchall()
    ready = 0
    for key, comp, title, band, dl, state in jobs:
        if state != "read":
            continue
        miss = readiness(c, me, key, comp)
        ready += not miss
        if a.verbose or not miss:
            print(f"{'READY ' if not miss else 'needs ' + str(len(miss)):9} {dl or '-':10} {band:8} {key:45} {comp} - {title}")
    states = dict(c.execute("select state, count(*) from jobs group by 1").fetchall())
    print(f"Summary: {states.get('read', 0)} forms read, {ready} ready to fill, {states.get('gone', 0)} taken down, {states.get('error', 0)} errors"
          f", {states.get('browser', 0)} still to read in the browser (extract --browser, or the first fill).")
    plats = c.execute("select platform, state, count(*) from jobs group by 1, 2 order by 1").fetchall()
    if a.verbose:
        for pl, st, n in plats:
            print(f"   {pl:20} {st:8} {n}")


# ---------------------------------------------------------------- filler (Greenhouse)
def cmd_fill(a):
    from playwright.sync_api import sync_playwright
    c, me = db(), load_me(a.test)
    if a.me:
        me = {k: v for k, v in json.load(open(a.me)).items() if not k.startswith("_")}
    key = a.job
    if a.url:
        return fill_other(a, c, me, None)
    row = c.execute("select form_url, company, title, platform from jobs where key=?", (key,)).fetchone()
    if not row or row[3] != "Greenhouse":
        return fill_other(a, c, me, row)
    url, comp, title, plat = row
    qs = c.execute("select field, label, kind, required, options from questions where key=? order by pos", (key,)).fetchall()
    print(f"Filling {comp} - {title} ({plat})\n{url}")
    with sync_playwright() as p:
        try:
            browser = p.chromium.connect_over_cdp(a.cdp)
        except Exception:
            sys.exit("The apply Chrome is not open. Double-click apply/open_chrome_apply.command first.")
        ctx = browser.contexts[0]
        page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        btn = page.locator("button:has-text('Apply'), a:has-text('Apply')").first
        if page.locator("#first_name").count() == 0 and btn.count():
            btn.click()
            page.wait_for_timeout(1500)
        COUNTRY["value"] = me.get("country") or "United Kingdom"
        filled = skipped = 0
        for field, label, kind, req, opts in qs:
            ans, src = answer_for(c, me, key, comp, field, label, kind)
            if ans is None:
                skipped += 1
                print(f"  -  left for you: {label[:80]}{' (required)' if req else ''}")
                continue
            try:
                ok = gh_fill_one(page, field, kind, ans, json.loads(opts))
            except Exception as e:
                ok = False
                print(f"  !  could not fill {label[:60]}: {type(e).__name__}: {str(e)[:120]}")
            if ok:
                filled += 1
                print(f"  ok {label[:60]} <- {str(ans)[:50]!r} ({src})")
            else:
                skipped += 1
        print(f"Filled {filled}, left {skipped}. The form is open in the apply Chrome. NOT submitted: check it and press Submit yourself.")
        if a.screenshot:
            page.screenshot(path=a.screenshot, full_page=True)
            print(f"Screenshot: {a.screenshot}")


def best_option(ans, opts):
    """(option, exact?) - exact wording first, then the closest option that contains the answer (or the reverse)."""
    a = norm(ans)
    for o in opts:
        if norm(o) == a:
            return o, True
    near = [o for o in opts if a and (re.search(r"\b" + re.escape(a) + r"\b", norm(o)) or norm(o) in a)]
    near.sort(key=len)
    return (near[0], False) if near else (None, False)


COUNTRY = {}


def gh_fill_one(page, field, kind, ans, opts):
    if kind == "file":
        if not os.path.exists(ans):
            print(f"  !  file not found: {ans}")
            return False
        page.locator(f"input[type=file][id='{field}']").first.set_input_files(ans)
        return True
    if kind == "multichoice":                    # a list of tick boxes, all with name=field
        done = 0
        for w in [s.strip() for s in str(ans).split(";") if s.strip()]:
            opt, exact = best_option(w, opts)
            if not opt:
                print(f"  !  {w!r} is not one of the ticks: {opts[:8]}")
                continue
            boxes = page.locator(f"input[type=checkbox][name='{field}']")
            for i in range(boxes.count()):
                b = boxes.nth(i)
                if norm(b.evaluate("e => (e.labels[0] || {}).innerText || ''")) == norm(opt):
                    b.check()
                    done += 1
                    if not exact:
                        print(f"  ?  ticked {opt!r} for your answer {w!r}: check it")
        return done > 0
    el = page.locator(f"[id='{field}']").first
    if kind == "location":
        el = page.locator("#candidate-location").first
    if el.count() == 0:
        print(f"  !  no box found for {field}")
        return False
    if kind == "location":                       # type the city, pick the suggestion in the right country
        el.click()
        el.fill(str(ans))
        page.wait_for_timeout(2000)
        country = norm(COUNTRY.get("value") or "united kingdom")
        opts_now = page.locator("[id^=react-select-candidate-location-option]")
        for i in range(opts_now.count()):
            t = opts_now.nth(i).inner_text()
            if country in norm(t) or norm(t).endswith(" uk"):
                opts_now.nth(i).click()
                page.wait_for_timeout(300)
                shown = el.evaluate("e => (e.closest('.select__control, [class*=control]') || e.parentElement).innerText || ''")
                if country in norm(shown):
                    print(f"     city chosen: {shown.strip()}")
                    return True
                break
        print(f"  !  no {COUNTRY.get('value')} suggestion for {ans!r}: left for you")
        el.fill("")
        return False
    if kind in ("text", "written"):
        el.fill(str(ans))
        return True
    opt, exact = best_option(ans, opts) if opts else (ans, True)
    if not opt:
        print(f"  !  {ans!r} is not one of the choices: {opts[:8]}")
        return False
    if el.evaluate("e => e.tagName.toLowerCase()") == "select":
        el.select_option(label=opt)
    else:                                        # searchable drop-down: type, then click the option with exactly that text
        el.click()
        el.fill(opt)
        page.wait_for_timeout(600)
        menu = page.locator("[id^=react-select][role=option]:visible, .select__option:visible")
        pick = None
        for i in range(menu.count()):
            if norm(menu.nth(i).inner_text()) == norm(opt):
                pick = menu.nth(i)
                break
        if pick is None:
            print(f"  !  {opt!r} not offered in the list on the page: left for you")
            el.fill("")
            el.press("Escape")
            return False
        pick.click()
    if not exact:
        print(f"  ?  chose {opt!r} for your answer {ans!r}: check it")
    return True


# ---------------------------------------------------------------- filler (every other platform: fillers/)
def source_job(site, jid):
    """(title, company, job_url, apply_url) from the source database, or four blanks."""
    import sources
    path = None
    if site in sources.SOURCES:
        try:
            path = sources.db_path(site)
        except Exception:
            path = None
    if not path or not os.path.exists(path):
        cands = [p for p in (ROOT / site).glob("*.sqlite") if p.stat().st_size > 0]
        path = str(max(cands, key=lambda p: p.stat().st_size)) if cands else None
    if not path:
        return "", "", "", ""
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    r = c.execute("select title, company, job_url, apply_url from jobs where job_id=?", (jid,)).fetchone()
    c.close()
    return tuple("" if x in (None, "_unknown_") else x for x in r) if r else ("", "", "", "")


def ensure_job(c, key):
    """The jobs row for key; made from portals.sqlite + the relevance scores when extract has not read it yet."""
    row = c.execute("select form_url, company, title, platform from jobs where key=?", (key,)).fetchone()
    if row:
        return row
    site, jid = key.split(":", 1)
    purl, pplat = portal(site, jid)
    title = comp = band = ""
    score = 0
    try:
        S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
        r = S.execute("select title, company, score, band from scores where site=? and job_id=?", (site, jid)).fetchone()
        if r:
            title, comp, score, band = r
    except Exception:
        pass
    if not purl:
        for s2, j2, ju, au, cd, t, cp, sc, bd in candidate_jobs([band or "Strong", "Possible", "Strong"], (site, jid)):
            pplat, purl = job_platform(s2, j2, ju, au)
            break
    if not purl:    # opened from a job finder and not in the scores: use the advert's own link
        t2, cp2, ju, au = source_job(site, jid)
        title, comp = title or t2, comp or cp2
        pplat, purl = job_platform(site, jid, ju, au)
    if not purl:
        sys.exit(f"{key}: no link found for this job.")
    import fillers
    mod = fillers.get(pplat)
    form = getattr(mod, "form_url", lambda u: u)(purl) if mod else purl
    c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (key, site, jid, getattr(mod, "NAME", pplat), form, title, comp, score, band, "", "browser",
               datetime.now().isoformat(timespec="seconds")))
    c.commit()
    return form, comp, title, getattr(mod, "NAME", pplat)


def fill_other(a, c, me, row):
    import fillers
    from fillers import engine
    from playwright.sync_api import sync_playwright
    if a.url:
        key, url, comp, title, plat = None, a.url, "", "", a.platform or platform_of(a.url)
    else:
        key = a.job
        url, comp, title, plat = row or ensure_job(c, key)
    if plat == "Greenhouse":
        sys.exit(f"{key} has not been read yet: run  apply.py extract --job {key}")
    mod = fillers.get(plat)
    if not mod:
        sys.exit(f"No filler for platform {plat!r} yet. Fillers: Greenhouse, " + ", ".join(fillers.supported()))
    if key:
        state = c.execute("select state from jobs where key=?", (key,)).fetchone()
        if state and state[0] == "gone":
            print("Note: when this job was last read it had been taken down. Trying anyway.")
    print(f"Filling {comp or '(link)'} - {title or url} ({mod.NAME}){'  [TEST: fake applicant, nothing is sent]' if a.test else ''}\n{url}")
    with sync_playwright() as p:
        ctxb = connect_chrome(p, a.cdp).contexts[0]
        page = None
        if a.cont:
            from urllib.parse import urlparse
            host = urlparse(url).hostname
            for pg in reversed(ctxb.pages):
                if urlparse(pg.url).hostname == host or (host and host.split(".", 1)[-1] in (pg.url or "")):
                    page = pg
                    break
            if page is None:
                print("No open tab for this site: opening the form again.")
        if page is None:
            page = ctxb.new_page()
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            if resp is not None and resp.status >= 400:
                print(f"  !  the page answered HTTP {resp.status}")
                back = re.sub(r"/(applications/new|application|apply/?)$", "", url.split("?")[0])
                if back != url.split("?")[0]:
                    print(f"     trying the job page instead: {back}")
                    page.goto(back, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
        page.bring_to_front()
        page.set_default_timeout(8000)
        ctx = {"c": c, "me": me, "key": key or "", "comp": comp, "mod": mod, "opts": a, "test": a.test, "page": page,
               "platform": mod.NAME, "tenant": engine.tenant_of(url)}
        if not key:
            c = ctx["c"] = sqlite3.connect(":memory:")          # a bare link: questions are not recorded
            c.executescript("CREATE TABLE questions(key, pos, field, label, kind, required, options, word_limit, PRIMARY KEY(key, field));"
                            "CREATE TABLE jobs(key, read_at, state); CREATE TABLE answers(scope, qtext, answer, saved_at);")
            real = db()
            for r in real.execute("select scope, qtext, answer, saved_at from answers"):
                c.execute("insert into answers values(?,?,?,?)", r)
        if hasattr(mod, "start") and not a.cont:
            mod.start(page, ctx)
        page = ctx.get("page", page)
        result = engine.run(page, mod, ctx)
        print(result)
        print("NOT submitted: the form is open in the apply Chrome. Check every page and press Submit yourself.")
        if a.screenshot:
            page.screenshot(path=a.screenshot, full_page=True)
            print(f"Screenshot: {a.screenshot}")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--bands", nargs="+", default=["Strong", "Possible"])
    e.add_argument("--limit", type=int, default=0)
    e.add_argument("--job")
    e.add_argument("--delay", type=float, default=0.5)
    e.add_argument("--refresh", action="store_true", help="read again even if already read")
    e.add_argument("--platforms", nargs="+", help="only these platforms (e.g. Workday Ashby)")
    e.add_argument("--greenhouse-only", action="store_true", help="the old behaviour: Greenhouse jobs only")
    e.add_argument("--browser", action="store_true", help="read 'browser' public forms in the apply Chrome (page 1, types nothing)")
    e.add_argument("--cdp", default=CDP)
    for name in ("todo", "status"):
        s = sub.add_parser(name)
        s.add_argument("--test", action="store_true", help="use the fake applicant.test.json")
        s.add_argument("--verbose", "-v", action="store_true")
    i = sub.add_parser("import")
    i.add_argument("file", nargs="?")
    f = sub.add_parser("fill")
    f.add_argument("job", nargs="?")
    f.add_argument("--test", action="store_true", help="use the fake applicant.test.json; never signs in, never presses Next")
    f.add_argument("--screenshot")
    f.add_argument("--cdp", default=CDP, help="Chrome to fill in (default: the apply Chrome on port 9224)")
    f.add_argument("--continue", dest="cont", action="store_true", help="carry on in the tab already open for this site")
    f.add_argument("--create-account", action="store_true", help="allowed to create an account with your details (password -> Keychain)")
    f.add_argument("--wait", type=int, default=600, help="seconds to wait for you at a sign-in / email-code step (default 600)")
    f.add_argument("--max-pages", type=int, default=15)
    f.add_argument("--no-watch", dest="watch", action="store_false",
                   help="on a page whose only button is Submit-like, stop instead of waiting for you to press it")
    f.add_argument("--url", help="fill this form link instead of a stored job")
    f.add_argument("--platform", help="with --url: the platform name (default: guessed from the link)")
    f.add_argument("--me", help="another applicant file (e.g. a test copy)")
    a = ap.parse_args()
    {"extract": cmd_extract, "todo": cmd_todo, "import": cmd_import, "status": cmd_status, "fill": cmd_fill}[a.cmd](a)


if __name__ == "__main__":
    main()
