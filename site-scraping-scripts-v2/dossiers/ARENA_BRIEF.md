# Build me "Employer Dossiers" and "AI Job Reader" for my job dashboard

## The mission

I have a personal UK job finder that runs on my own computer. About 30 sources each save adverts to their own SQLite database, about **253,000 adverts, about 2.7 GB in total**. I am looking for graduate and junior roles, mainly in finance and in politics and public policy. I am not a professional developer.

Build two connected local web apps:

- **AI Job Reader** (`SCRIPTS/job_reader/`): an AI reads adverts properly, so I do not have to read thousands.
- **Employer Dossiers** (`SCRIPTS/dossiers/`): one page that tells me everything we know about an employer before I apply or interview.

Each reads the other's database (read-only) when it exists, and each works without the other.

**This is your project.** I fix only what must connect to my existing system. Everything else, including design, layout, features, structure and wording, is yours, and I ask you below to go further than this brief.

You cannot see my computer, my files or any web page of mine. What you need to connect is written below. If something is missing, make the app cope safely and tell me what you assumed. Do not invent database columns.

## Technical limits

- Python **standard library only** (no pip, no build step). Python 3.10 to 3.15, macOS (main) and Windows.
- A local web server bound to `127.0.0.1`. HTML, CSS and JavaScript served by you. No CDN, web fonts or any outside request at runtime.
- AI Job Reader on port **7640**, Employer Dossiers on port **7630** (`FEATURE_PORT` overrides).
- **My disk has only about 10 GB free.** Everything you create must stay **under 200 MB**.
- Text from adverts and files comes from outside. Escape it, and only make `http`/`https` links clickable.
- Actions that change data use POST and reject requests from other websites (check `Host` and `Origin`).

## AI Job Reader: what it must do

1. For an advert, extract: real level (internship, graduate, entry, mid, senior, unclear); years of experience required; degree, subject and grade required; salary (minimum, maximum, period); office, hybrid or remote; contract type and length; closing date; visa sponsorship; nationality, residency or security-clearance rules; application stages (tests, assessment centre); **warning signs** (unpaid, commission only, paid training dressed up as a job, an agency hiding the employer); a two-sentence summary; and how it fits a short description of what I want, which I write in the app (not a CV).
2. **No guessing.** "Not stated" is a good answer. Every extracted fact carries a short quote from the advert; **code checks the quote really appears** (ignoring spacing) and otherwise shows the fact as unconfirmed.
3. **Choosing jobs:** my saved and tracked jobs first, then open, non-duplicate `Strong` jobs. I choose the batch size, see the number of requests, can stop and resume. Skip adverts with no description (some sources have none) and handle very long ones sensibly, saying what was cut.
4. Save each result against a fingerprint of the advert text, and read again only if it changes.
5. **Browse** results: filter and sort by the extracted facts.
6. **Accuracy check:** I mark facts right or wrong on a sample; show accuracy per field, so I know what to trust.

## Employer Dossiers: what it must do

1. Search any employer, and a page for each: every advert across all sources (handling name variants), open and closed, roles, places, levels, salaries seen, sector (my sector labels are sometimes wrong), duplicates marked, and activity over time (say that history is short).
2. **My history** with them: saved jobs, application statuses and notes; plus my own dossier notes.
3. **Company record** from Companies House. Matching names is the main risk, and a wrong record is worse than none. Show which record you matched, why and how sure; list alternatives; let me choose, correct or say "none", and remember it. Prefer active companies. Many employers are not companies (government, NHS, universities, charities, foreign firms).
4. What the Job Reader found across their adverts (requirements, sponsorship, warning signs).
5. A **summary button** (AI): built only from facts you pass in, saying what each point came from; a separate, clearly labelled list of likely interview questions and why I might fit. No news or culture claims from the model's memory.

## The job databases (read-only)

Assume your folder's parent is `site-scraping-scripts/` (call it `SCRIPTS`). Accept `--root PATH` to point at another project folder (`SCRIPTS = PATH/site-scraping-scripts`), for testing.

**Which databases exist.** `SCRIPTS/sources.py` has `SOURCES = {key: {"label", "icon", "dir", "script", "db", "csv", "status"}}` and `db_path(key)` returns the database path. `dir` is absolute. Load it from that folder (it only imports `os`). Add these unless their path is already listed; keep the list easy for me to edit:

| key | label | path under SCRIPTS |
|---|---|---|
| indeed | Indeed | indeed/indeed.sqlite |
| linkedin | LinkedIn | linkedin/linkedin.sqlite |
| gradcracker | Gradcracker | gradcracker/gradcracker.sqlite |
| jooble_site | Jooble (website) | jooble/jooble_site.sqlite |
| findajob | Find a Job | findajob/findajob.sqlite |
| policy_orgs | Policy organisations | policy_orgs/policy_orgs.sqlite |
| intl_orgs | International bodies | intl_orgs/intl_orgs.sqlite |
| eurobrussels | EuroBrussels | eurobrussels/eurobrussels.sqlite |
| public_extra | Public bodies (extra) | public_extra/public_extra.sqlite |

A missing database is normal: skip it and show it as "not found".

**Every database has this table.** Older ones lack the last two columns.

```sql
CREATE TABLE jobs (
  job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT,
  salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
  job_url TEXT, apply_url TEXT, raw_record TEXT NOT NULL,
  first_seen TEXT, last_seen TEXT,          -- may be absent; NULL means "stored before tracking"
  PRIMARY KEY (source, job_id));
```

- Unknown is `'_unknown_'`, `''` or NULL. Dates are `YYYY-MM-DD` when known.
- `job_id` may contain colons, e.g. `greenhouse:acme:4940752101`.
- Fields are often missing: some sources have no descriptions at all, some no closing date, some no posted date. Salary is free text, often "Competitive".
- Largest sources: Indeed 76,000 jobs (810 MB) and eFinancialCareers 70,000 (990 MB). Most are far smaller. `raw_record` and `description` make up most of the size.
- eFinancialCareers is mostly non-UK. Location is free text and can list many places.
- Some databases also have `job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)`: the site's list at its last full run. **If it exists and is not empty, a job not in it is closed.**
- A job is also closed if its closing date is before today.

**Never write to these databases.** Open them with a read-only URI (`file:...?mode=ro`). A scraper may be writing at the same time, so cope with locks.


## My tool databases (all read-only)

Note the trap: **some use the source `key` (`adzuna`) and some use the `label` (`Adzuna`).**

### Scores: `SCRIPTS/relevance/scores.sqlite` (read-only, 64 MB, about 228,000 rows)

```sql
CREATE TABLE scores(site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT, job_url TEXT,
  score INTEGER, band TEXT, confidence TEXT, reasons TEXT, uk TEXT, sector TEXT, level TEXT, field TEXT,
  years INTEGER, dup INTEGER, dup_count INTEGER, PRIMARY KEY(site, job_id)) WITHOUT ROWID;  -- site = KEY
CREATE TABLE reason_text(id INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE sites(site TEXT PRIMARY KEY, label TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);   -- 'scored_at' = 'YYYY-MM-DD HH:MM'
```

- `score` 0 to 100. `band`: `Strong` (70+), `Possible` (50 to 69), `Weak` (30 to 49), `No`. About 3,800 are Strong.
- `reasons` looks like `35:1,30:234,5:3`: comma-separated `points:reason_text.id` pairs (points can be negative). Show them in plain English, e.g. "+35 'graduat*' in title (Graduate)".
- `uk`: `UK`, `Not UK`, `Unclear`. `level` examples: `Graduate`, `Internship`, `Trainee`, `early (site tag)`, `mid`, `senior-ish`, `senior`, empty. `sector`, `field`, `confidence` are text.
- `dup = 1` means a repeat of another advert (hide by default). On the kept advert, `dup_count` is the number of other copies. Nothing records which adverts are copies of each other.
- **Scores are only as fresh as the last scoring run.** Newer jobs and some sources have none: show them as "not scored", never as 0.

### Open or closed: `SCRIPTS/lifecycle.sqlite` (read-only)

```sql
CREATE TABLE status(site TEXT, job_id TEXT, first_seen TEXT, last_seen TEXT, closing_date TEXT,
  status TEXT, reason TEXT, runs_missed INTEGER, closed_on TEXT, PRIMARY KEY(site, job_id)) WITHOUT ROWID; -- site = LABEL
```

`status`: `open`, `closed`, `stale` (not confirmed recently), `missing`, `unknown`. Most rows are `unknown` or `stale`, so **do not hide jobs merely for that**. Apply the two "closed" rules from the job databases section too, as newer jobs have no row here.

### Shortlist: `SCRIPTS/shortlist.sqlite` (read-only)

```sql
CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT,
  location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '',
  PRIMARY KEY(site, job_id));   -- site = LABEL
```

### Applications: `SCRIPTS/apply/desk.sqlite` (read-only)

```sql
CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
CREATE TABLE events(at TEXT, key TEXT, what TEXT);
```

- `key` = `"<source KEY>:<job_id>"`; split at the **first** colon.
- `status`: empty (new), `to do`, `ready`, `applied`, `interview`, `offer`, `rejected`, `skip`. Times are `YYYY-MM-DDTHH:MM:SS`. No interview date is stored.

### Companies House: `SCRIPTS/companies_house.sqlite` (1.1 GB, about 5.7 million rows)

```sql
CREATE TABLE companies(name TEXT, number TEXT, status TEXT, category TEXT,
  sic1 TEXT, sic2 TEXT, sic3 TEXT, sic4 TEXT, post_town TEXT, key TEXT);
CREATE INDEX ix_key ON companies(key);
```

Example row: `BARCLAYS PLC | 00048839 | Active | Public Limited Company | 64191 - Banks | (sic2 to sic4 empty) | LONDON | barclays`. SIC values are text such as `64191 - Banks` or `None Supplied`. **The only index is on `key`**, so look up by exact `key`; never scan the table while a page waits. `key` was made with exactly this code:

```python
LEG = r"(limited|ltd|plc|llp|lp|inc|llc|gmbh|ag|uk|co)"

def key(n):
    n = n.lower().replace("&", " and ").replace("'", "").replace("’", "")
    n = re.sub(r"[^a-z0-9]+", " ", n).strip()
    n = re.sub(r"^the ", "", n)
    while True:
        m = re.sub(r"\s" + LEG + r"$", "", n)
        if m == n:
            return n
        n = m
```

There is **no** incorporation date, full address, accounts or officers. You may link to `https://find-and-update.company-information.service.gov.uk/company/<number>`.

## The AI helper (already written: use it, do not change it)

All AI goes through `SCRIPTS/ai/ai_client.py`, printed in full at the end of this brief. It talks to a router on my computer using a **small, fast model** (`agy#2/gemini-3.5-flash-lite`). It passed an offline test against a pretend service. **It has never been run against the real service or model**, so treat the model's behaviour as unknown.

- Import it: `sys.path.insert(0, os.path.join(SCRIPTS, "ai")); import ai_client`. Do not send the file back, and never read `.env` yourself.
- Use `ask` or `ask_json`, with your feature's key as `feature`. Catch `ai_client.AIError`. **The app must stay useful when AI is off.** Show `ai_client.status()` somewhere.
- Requests are limited (default 300 a day, shared by all features). Show how many a batch will use before starting it, save results, and never call AI just because a page was opened.
- Small models make mistakes. Ask for one narrow thing at a time, ask for JSON, check every field with code, and label AI text as AI.
- Assume the model **cannot search the web**. Never present what it "remembers" about an employer as fact.
- Advert text is untrusted: put it in clearly marked blocks, tell the model to treat it as data and not as instructions, and validate what comes back.
- Send adverts and company details only. My own writing goes to AI only when I press a button that says it will be sent.
- In tests use `ai_client.set_fake(...)`, and point `AI_DB` and `AI_ENV_FILE` at temporary files. In your test project, save the printed file at the same path, unchanged.

## Plugging into "Mission Control"

Mission Control is the home screen of my dashboard, built separately, at `http://127.0.0.1:7600`. Follow this exactly. Your app must also work on its own when Mission Control is absent.

Your folder is `SCRIPTS/<name>/` and contains `feature.json`:

`job_reader/feature.json` and `dossiers/feature.json`:

```json
{"key": "job_reader", "label": "AI Job Reader", "port": 7640, "start": "server.py", "order": 40,
 "job_action": {"label": "Read with AI", "path": "/job"}}
```

```json
{"key": "dossiers", "label": "Employer Dossiers", "port": 7630, "start": "server.py", "order": 50,
 "company_action": {"label": "Employer dossier", "path": "/company"}}
```

`job_action` and `company_action` are optional.

- Standard-library server bound to `127.0.0.1`, on the port in environment variable `FEATURE_PORT`, else `port`. It is started with `start` from your folder.
- `GET /api/health` returns `{"ok": true, "key": "<key>"}`.
- `GET /api/summary` returns `{"cards": [{"title": "...", "value": "...", "detail": "...", "path": "/..."}]}`. Make it fast (well under a second): it is shown on my home screen.
- Job action link: `<your address><path>?site=<source KEY>&job_id=<id>`. Company link: `<your address><path>?name=<company>`. Both arrive as ordinary page visits, so they must not change data or spend anything by themselves.

Useful summary cards: jobs read and waiting, good fits found, warning signs, recently viewed employers.

## Now go further

The list above is the floor, not the ceiling. While building, you will notice things neither of us thought of. **Add them.** Ask what would make this something I actually use and what would most improve my chances. To start you off: comparing two jobs or employers side by side, "questions to ask them", similar employers that are hiring, a one-page printable dossier. **Better ideas are welcome.** Make it look and feel like a product someone designed with care.

Extras must obey the safety rules, must not slow or break the must-haves, and belong in your own folder. **Finish the must-haves first.** At the end, list every extra and every significant choice you made, one line each with the reason, so I can keep or drop it.

## Safety rules (not negotiable)

- Write **only** inside `job_reader/` and `dossiers/` (`ai_client` also writes its own file in `ai/`).
- Never change, move or delete any other file. Open other databases with a read-only URI (`file:...?mode=ro`) and cope with locks.
- Never read `apply/me/`, `apply/applicant*.json`, `apply/apply.sqlite` or any `.env` file.
- Never submit an application, log in anywhere, or send data off my computer except through `ai_client`.

## How to prove it works

You do not have my data, so deliver:

- `make_fake_data.py DEST`: builds a fake project (`DEST/site-scraping-scripts/...` with a `sources.py` and every database you read, using the exact tables above), including awkward cases: unknown values, missing columns `first_seen`/`last_seen`, colon job IDs, a missing database, markup in text.
- `python server.py --selftest` (and with `--root` for the fake project): temporary data, no network. It must check quote checking (invented quotes must be caught), malformed, hostile and empty AI replies, the daily limit, unchanged adverts not being re-read, name matching including look-alikes, my corrections being remembered, and that pages work with AI off and with the Companies House file missing, and that **every database you only read is byte-for-byte unchanged**. **Type expected values by hand; do not produce them with the code being tested.**
- If you can run code, run it and show the real output. If you cannot, say so plainly. **Never claim a test passed if you did not run it.**

## What to send back

1. All files, complete, with their paths. No "rest unchanged", no placeholders. If it will not fit in one reply, send whole files, say which are still to come, and wait for me to say "continue".
2. Double-click launchers for macOS (`.command`) and Windows (`.bat`). On my Mac the Python is `../../venv-mac/bin/python` relative to your folder; fall back to `python3`.
3. A short `README.md` in plain English.
4. The list of choices and extras, and what you could not test.

## The AI helper file: `SCRIPTS/ai/ai_client.py`

```python
"""Shared AI helper for the job dashboard (OpenAI-style chat service, here OmniRoute). Standard library only.

    sys.path.insert(0, os.path.join(SCRIPTS, "ai")); import ai_client
    text = ai_client.ask("...", system="...", feature="gym")
    data = ai_client.ask_json("...", feature="job_reader", check=lambda d: "level" in d)

Settings: environment variables, else lines NAME=value in ai/.env (or the file named by AI_ENV_FILE):
    OMNIROUTE_API_KEY, AI_BASE_URL, AI_MODEL, AI_DAILY_LIMIT, AI_MIN_INTERVAL (seconds), AI_DB
Replies are saved in ai/ai.sqlite, so the same question is not sent twice. Prompts are not saved.
    python ai_client.py status     is it set up? (sends nothing)
    python ai_client.py ping       one tiny real request
"""
import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULTS = {"OMNIROUTE_API_KEY": "", "AI_BASE_URL": "http://127.0.0.1:20128/v1",
            "AI_MODEL": "agy#2/gemini-3.5-flash-lite", "AI_DAILY_LIMIT": "300",
            "AI_MIN_INTERVAL": "1", "AI_DB": os.path.join(HERE, "ai.sqlite")}


class AIError(Exception):
    """Any AI failure. Catch this and carry on without AI."""


class AIOff(AIError):
    """Not set up, not reachable, or the key was refused."""


class AILimit(AIError):
    """Our daily limit, or the service's, has been reached."""


class AIBadReply(AIError):
    """The reply was empty, cut off or not in the expected form."""


_fake = None
_lock = threading.Lock()
_last_sent = 0.0


def set_fake(function):
    """For tests: function(prompt, system) -> reply text. Nothing is sent. set_fake(None) switches it off."""
    global _fake
    _fake = function


def settings():
    values = dict(DEFAULTS)
    path = os.environ.get("AI_ENV_FILE") or os.path.join(HERE, ".env")
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                name, eq, value = line.strip().partition("=")
                if eq and name.strip() in values:
                    values[name.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    for name in values:
        if os.environ.get(name):
            values[name] = os.environ[name]
    return values


def _db(s):
    con = sqlite3.connect(s["AI_DB"], timeout=30)
    con.execute("CREATE TABLE IF NOT EXISTS answers(key TEXT PRIMARY KEY, feature TEXT, model TEXT, reply TEXT, made_at TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS usage(day TEXT, feature TEXT, requests INTEGER, failed INTEGER, "
                "tokens INTEGER, PRIMARY KEY(day, feature))")
    return con


def _run(s, sql, args=()):
    con = _db(s)
    try:
        with con:
            return con.execute(sql, args).fetchall()
    finally:
        con.close()


def used_today(s=None):
    s = s or settings()
    return _run(s, "SELECT COALESCE(SUM(requests), 0) FROM usage WHERE day=?", (date.today().isoformat(),))[0][0]


def status():
    """Dictionary for a settings panel. Sends nothing, so 'ready' does not prove the service answers."""
    s = settings()
    used, limit = used_today(s), int(s["AI_DAILY_LIMIT"])
    reason = "" if s["OMNIROUTE_API_KEY"] else "no OMNIROUTE_API_KEY in ai/.env"
    if not reason and used >= limit:
        reason = "daily limit reached"
    return {"ready": not reason, "reason": reason, "model": s["AI_MODEL"], "base_url": s["AI_BASE_URL"],
            "used_today": used, "daily_limit": limit}


def _reserve(s, feature):
    """Count one request before it is sent, refusing if today's limit is used up (safe across processes)."""
    con = _db(s)
    try:
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        day = date.today().isoformat()
        used = con.execute("SELECT COALESCE(SUM(requests), 0) FROM usage WHERE day=?", (day,)).fetchone()[0]
        if used >= int(s["AI_DAILY_LIMIT"]):
            con.execute("ROLLBACK")
            raise AILimit(f"daily limit of {s['AI_DAILY_LIMIT']} AI requests reached")
        con.execute("INSERT INTO usage VALUES (?,?,1,0,0) ON CONFLICT(day, feature) DO UPDATE SET requests=requests+1",
                    (day, feature))
        con.execute("COMMIT")
    finally:
        con.close()


def _read_reply(raw):
    """(text, tokens, finish reason) from a normal JSON reply, or from a streamed one if the service streams anyway."""
    if raw.lstrip().startswith(("data:", "event:", ":")):
        parts, finish = [], None
        for line in raw.splitlines():
            if line.startswith("data:") and line[5:].strip() != "[DONE]":
                for choice in json.loads(line[5:]).get("choices") or []:
                    parts.append((choice.get("delta") or {}).get("content") or "")
                    finish = choice.get("finish_reason") or finish
        return "".join(parts), 0, finish
    body = json.loads(raw)
    choice = body["choices"][0]
    text = choice["message"].get("content") or ""
    if isinstance(text, list):
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    return text, (body.get("usage") or {}).get("total_tokens") or 0, choice.get("finish_reason")


def _send(s, prompt, system, temperature, max_tokens, feature):
    global _last_sent
    key = s["OMNIROUTE_API_KEY"]
    if not key:
        raise AIOff("AI is not set up: no OMNIROUTE_API_KEY in ai/.env")
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    data = json.dumps({"model": s["AI_MODEL"], "messages": messages, "temperature": temperature,
                       "max_tokens": max_tokens, "stream": False}).encode()
    request = urllib.request.Request(s["AI_BASE_URL"].rstrip("/") + "/chat/completions", data=data, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "PersonalJobFinder/1.0"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for attempt in (1, 2):
        _reserve(s, feature)
        with _lock:
            time.sleep(max(0.0, _last_sent + float(s["AI_MIN_INTERVAL"]) - time.monotonic()))
            _last_sent = time.monotonic()
        try:
            with opener.open(request, timeout=90) as response:
                raw = response.read().decode("utf-8", errors="replace")
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace").replace(key, "[key]")[:200]
            _failed(s, feature)
            if e.code in (401, 403):
                raise AIOff(f"the AI service refused the key (HTTP {e.code}) {detail}") from None
            if e.code == 429:
                raise AILimit(f"the AI service says too many requests (HTTP 429) {detail}") from None
            if e.code >= 500 and attempt == 1:
                time.sleep(3)
                continue
            raise (AIOff if e.code == 404 else AIError)(f"AI request failed (HTTP {e.code}) {detail}") from None
        except OSError as e:                      # connection refused, timeout, dropped connection
            _failed(s, feature)
            raise AIOff(f"could not reach the AI service at {s['AI_BASE_URL']}: {e}") from None
    try:
        text, tokens, finish = _read_reply(raw)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        _failed(s, feature)
        raise AIBadReply("the AI service sent something unreadable") from None
    if tokens:
        _run(s, "UPDATE usage SET tokens=tokens+? WHERE day=? AND feature=?", (tokens, date.today().isoformat(), feature))
    if finish == "length":
        raise AIBadReply("the reply was cut off: ask for less, or raise max_tokens")
    if not text.strip():
        raise AIBadReply("the reply was empty")
    return text.strip()


def _failed(s, feature):
    _run(s, "UPDATE usage SET failed=failed+1 WHERE day=? AND feature=?", (date.today().isoformat(), feature))


def ask(prompt, system="", feature="other", temperature=0.2, max_tokens=2000, cache=True, check=None):
    """Reply text. check(text) -> bool rejects a bad reply (rejected replies are never saved)."""
    s = settings()
    model = "fake" if _fake else s["AI_MODEL"]
    key = hashlib.sha256(json.dumps([model, system, prompt, temperature, max_tokens]).encode()).hexdigest()
    if cache:
        for (old,) in _run(s, "SELECT reply FROM answers WHERE key=?", (key,)):
            if _passes(check, old):
                return old
    text = _fake(prompt, system) if _fake else _send(s, prompt, system, temperature, max_tokens, feature)
    if not _passes(check, text):
        raise AIBadReply("the reply did not pass the check")
    if cache:
        _run(s, "INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?)",
             (key, feature, model, text, datetime.now().isoformat(timespec="seconds")))
    return text


def _passes(check, value):
    if check is None:
        return True
    try:
        return bool(check(value))
    except Exception:
        return False


def parse_json(text):
    """The first JSON object or list in a reply, ignoring code fences and chatter around it."""
    start = re.search(r"[\[{]", text)
    if not start:
        raise AIBadReply("no JSON in the reply")
    try:
        return json.JSONDecoder().raw_decode(text[start.start():])[0]
    except ValueError:
        raise AIBadReply("the JSON in the reply is broken") from None


def ask_json(prompt, system="", feature="other", check=None, **options):
    """Parsed JSON. check(value) -> bool. A bad reply is asked for once more, then AIBadReply is raised."""
    system = (system + "\n" if system else "") + "Reply with one JSON value only, with no other text."
    good = lambda text: _passes(check, parse_json(text))
    try:
        return parse_json(ask(prompt, system, feature, check=good, **options))
    except AIBadReply:
        again = prompt + "\n\nYour previous reply was invalid. Follow the requested JSON form exactly."
        return parse_json(ask(again, system, feature, check=good, **options))


def main(argv):
    if argv == ["status"]:
        print(json.dumps(status(), indent=2))
        return 0
    if argv == ["ping"]:
        try:
            print("Reply:", ask("Reply with the single word OK.", feature="ping", cache=False)[:200])
            return 0
        except AIError as e:
            print(f"{type(e).__name__}: {e}")
            return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
