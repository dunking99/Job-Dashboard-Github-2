# Graduate Scheme Radar

A small, offline web app that watches the employers you care about, tells you
early when their graduate schemes open and close, and shows your year at a
glance.

It runs entirely on your own machine with the Python standard library. No
internet connection, no outside requests, no build step, no AI.

---

## Start it

**Double-click `launch.command`** (macOS) or **`launch.bat`** (Windows), or run:

```
python server.py
```

Then open **http://127.0.0.1:8620/** — the address is printed at startup.

* Port comes from the `FEATURE_PORT` environment variable, otherwise
  `feature.json` (8620).
* `--root PATH` points it at a different project folder
  (`PATH/site-scraping-scripts`), which is how the tests run against fake data.
* It also works from Mission Control on `http://127.0.0.1:8600`: your home
  screen gets `/api/health` and `/api/summary`, and the "Add to radar" /
  "Watch this employer" links open this app with the form already filled in.
  Those links are ordinary page visits — opening them changes nothing.

---

## What's on screen

| View | What it does |
|---|---|
| **Year at a glance** | A dark instrument band: every recorded scheme drawn across January–December, coloured by stage, with today marked. Below it, the **next 60 days**, everything that **needs your attention**, the event log, and **deadline clashes**. |
| **Watchlist** | Employers and their schemes. Add by hand, edit dates, stage, certainty, source link and notes. Each scheme has an **application-readiness checklist** (some items fill themselves in, some you tick). Export or import CSV. |
| **Matches to confirm** | Adverts from your databases that look like graduate schemes from a watched employer. Confirm or reject; the answer is remembered for good. Duplicate adverts are hidden by default. |
| **Seed list** | Well-known UK graduate schemes in finance and in politics & public policy. Accept or remove them. **Every date is blank on purpose.** |
| **Missed & returns** | Schemes whose closing date passed, with *when it might return* — or an honest "not enough evidence". Plus what each employer has taught you so far. |

---

## Daily check

```
python radar.py check              # scan every job database, print what's new
python radar.py check --json       # machine readable
python radar.py check --notify     # macOS notification (off by default)
python radar.py status             # short JSON summary
python radar.py export-csv         # watchlist to stdout
python radar.py export-ics         # calendar to stdout
python radar.py seeds              # load the built-in seed list
```

Schedule it daily (macOS `cron`/`launchd`, Windows Task Scheduler), for example
every morning at 07:00:

```
0 7 * * * cd /path/to/site-scraping-scripts/radar && ../../venv-mac/bin/python radar.py check --notify
```

**Notifications are off by default.** Turn on the switch at the bottom of the
left rail, or set it in the database yourself. The text is passed to
`osascript` as an argument, never pasted into the script, so odd characters in
an advert title can't do anything.

**Speed:** every check remembers which `(site, job_id)` pairs it has already
reported, so later checks only report what is new. The first run reads the
whole corpus; later runs do the same scan but skip everything already seen —
typically a few seconds.

---

## What it reads (never writes)

| Database | Used for |
|---|---|
| every `SOURCES` entry in `sources.py`, plus the nine in `radar.py`'s `EXTRA_SOURCES` list | adverts |
| `relevance/scores.sqlite` | score, band, level `Graduate`, plain-English reasons, `dup` |
| `shortlist.sqlite` | the "on your shortlist" tag (it stores the **label**, not the key) |
| `apply/desk.sqlite` | applied status (key is `<KEY>:<job_id>`, split at the *first* colon) |

All of them open with a read-only URI (`file:...?mode=ro`), a scraper's lock is
retried and then reported as "locked", and a missing database simply shows
**not found**. Radar writes only inside its own folder:

```
radar/radar.sqlite     watchlist, matches, seen pairs, events, seeds, settings
```

Nothing is ever read from `apply/me/`, `apply/applicant*.json`,
`apply/apply.sqlite` or any `.env`. Nothing leaves the machine.

---

## The truth about dates

Your data has little history, so:

* **A date is only ever shown if you recorded it.** Blank stays blank.
  "Unknown" never renders as open or closed.
* **Anything predicted is labelled ESTIMATE** and always shows its evidence:
  which cycle years, on which dates, how many cycles.
* **One cycle is never a pattern.** With fewer than two recorded cycles it says
  *"Not enough evidence: 1 cycle recorded. One cycle is not a pattern."*
* The seed list ships with **no dates at all**. Fill them in from the
  employer's own careers page and set *How sure* to "confirmed by me" or
  "from an advert".

Stages are: `not open`, `open`, `closing soon` (7 days), `closed`, `applied`.
You can force any of them by setting the stage by hand; otherwise they come
from the dates. A job is also treated as closed if it is missing from a
source's `job_order` list or its closing date has passed.

---

## Calendar

`Export .ics` (or `/export/ics`) writes a calendar file with **stable IDs**
(`radar.scheme.<id>.<cycle>.open@radar.local`), so importing it again next
month updates events instead of duplicating them. Opening events remind you
7 and 1 day ahead; closing events 14, 7 and 1 day ahead. Estimate events are
prefixed `[estimate]`.

---

## Matching, in plain words

Company names vary between sources, so Radar compares *distinctive* words:

* `"Deloitte"` catches `Deloitte LLP`, `Deloitte Touche Tohmatsu`,
  `Deloitte Consulting Limited`.
* `"Sage Group"` does **not** catch `Sage Academy`.
* `"Bank of England"` catches `Bank of England plc`, not
  `England Sports Trust`.
* `"KPMG"` does *not* catch `KPMG Consulting` — that's deliberate. Add
  `KPMG Consulting` to **Other spellings** if you want it.
* `_unknown_`, empty and null companies never match anything.

Titles count as a scheme if they contain graduate / trainee / scheme /
programme / program / apprentice / placement / year in industry, **or** the
relevance score's `level` is `Graduate`.

---

## Proving it works

```
python make_fake_data.py /tmp/radar-fake     # builds a fake project
python server.py --selftest --root /tmp/radar-fake
python server.py --selftest                  # builds its own temp project
```

The selftest uses only temporary data and no network. It checks employer
matching (including look-alikes that must **not** match), that confirmed and
rejected matches stay that way, that a second check reports nothing old, date
handling (unknown, passed, estimates never shown as fact), the `.ics` file
(stable unique IDs, alarms, escaping), the Host/Origin guard, and that **every
database it only read is byte-for-byte unchanged**. Expected values are typed
by hand in `selftest.py`.

> **I could not run any of this.** The environment I built it in has no way to
> execute Python, so nothing here has been executed by me. If a test fails,
> the selftest keeps its temporary project and prints the path.

---

## Files

| File | What it is |
|---|---|
| `server.py` | the local web server + `--selftest` |
| `radar.py` | all the logic + the `check` command |
| `index.html` | the whole interface (one file, no external assets) |
| `selftest.py` | offline test suite |
| `make_fake_data.py` | builds a fake project to test against |
| `feature.json` | how Mission Control starts and links to this |
| `launch.command`, `launch.bat` | double-click launchers |
| `radar.sqlite` | created on first run, inside this folder |

To edit which job databases are scanned, change `EXTRA_SOURCES` at the top of
`radar.py`. Anything `sources.py` declares is scanned too.

---

## Extras

Everything below was added on top of the brief; remove any of it and the
must-haves still work.

1. **Application-readiness checklist per scheme** — partly auto (dates known,
   link recorded, other spellings recorded, application tracked as applied),
   partly yours to tick; a `n of m` score shows on the scheme.
2. **Deadline clashes** — two closing dates within three days are flagged on
   the front page.
3. **"What did I miss and when does it return"** — closed schemes with a
   return estimate, or an explicit refusal to guess.
4. **Employer pattern panel** — cycles recorded per employer+scheme, and what
   that does or doesn't prove yet.
5. **Next 60 days strip** — pins for opens, closes and estimates with day
   counts.
6. **Event log** — every match, alert and decision with a timestamp.
7. **Check history** — adverts scanned, new matches, milliseconds per run.
8. **Duplicate-advert hiding** — `dup = 1` rows are hidden behind a toggle
   (nothing records which adverts are copies, so it only hides, never merges).
9. **Shortlist and desk integration** — "on your shortlist" tag and
   `desk: applied` status; a confirmed applied advert marks the employer's
   schemes as applied.
10. **CSV import** (as well as export) with blank dates preserved.
11. **macOS notifications**, off by default, text passed as an argument.
12. **`.ics` with alarms and estimate events**, stable UIDs.
13. **Seed list as editable Python data** in `radar.py` — accept, remove or
    reset from the UI, and edit the source list in a text editor.
14. **CSP + nosniff headers** and a Host/Origin guard on every data-changing
    POST; advert text is escaped before it is ever inserted into the page.
