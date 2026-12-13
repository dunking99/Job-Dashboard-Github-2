# TASK: BUILD 7 JOB-SITE CONNECTORS IN ONE GO (one Python file per site)

I am going out and will not be here to answer. **Do the whole job in this one reply, from start to finish. Do not ask me anything, do not wait for confirmation, do not stop after one site, do not say "tell me next". If you have a question or the information is missing, make the simplest safe choice, write it under that site's "Assumptions", and carry on to the next site.**

You are helping me (Alex, not a professional developer) build **connectors**: Python scripts that collect every job from ONE job website into a local database. Below this prompt are **7 RECON PACKS**, one per site, containing real data captured from the live sites by another tool: the access method, how paging works, real sample records, a field map, and **hand-written EXPECTED ANSWERS**. You cannot open the websites. **Build only from the packs. Never guess selectors, endpoints, field names or dates. If something is not in a pack, make the simplest safe choice, note it under Assumptions, and make the code fail loudly (clear message) at that point, not silently.**

The 7 sites, in the order to build them: **1. Workable (R01), 2. SmartRecruiters (R02), 3. myjobscotland (R03), 4. jobs.ac.uk (R04), 5. CharityJob (R05), 6. Jobs Go Public (R06), 7. W4MP (R07).** Produce all 7 files in this one reply, in that order.

## THE RULES (all mandatory)

1. **ONE site = ONE file.** Never one file for several sites. No shared framework, base class, package or config system. Each file is stand-alone, named `<site>.py` (`workable.py`, `smartrecruiters.py`, `myjobscotland.py`, `jobsac.py`, `charityjob.py`, `jobsgopublic.py`, `w4mp.py`). Small duplicated helpers inside each file are fine and wanted. **Do not import one connector from another.**
2. **Complete code only.** No "...", no "implement this yourself", no "rest is similar to the previous file". Every file must be written out in full.
3. **Python 3.10, Windows 11.** Allowed: standard library, `requests`, `beautifulsoup4`. Nothing else. Use `os.path` or `pathlib`; print plain text (no emojis).
4. **Never evade protection.** No CAPTCHA solving, no fake browser headers, no proxies, no fingerprint tricks. Every request uses this honest header: `User-Agent: PersonalJobFinder/1.0 (personal use)`. If a page returns 403/429/503, or looks like a verification or "Just a moment" page, **stop that run, print a clear message, exit with code 2, and do not retry or work around it.** Obey the delays and robots rules written in each pack (a crawl-delay in a pack is the minimum wait, and the `--delay` option may never go below it).
5. **Do not invent data.** Unknown text = `_unknown_`. Unknown dates = `""`. Never fill a gap with a plausible guess.
6. **No secrets in code.**
7. **Say what you assumed** (per site, at the end of that site's section).

## WHAT EACH CONNECTOR MUST PRODUCE (the contract)

My project has a shared helper file `common.py` in the folder above each connector. **Import it, do not rewrite it.** Put this at the top of every connector:

```python
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common   # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS
```

What `common.py` gives you (already written and tested):
- `common.UNK` = `"_unknown_"`
- `common.init_db(path) -> sqlite3 connection` creates the `jobs` table (and `api_calls`) if missing.
- `common.save_job(conn, job_dict)` inserts or updates one job (upsert on `(source, job_id)`) and commits.
- `common.is_known(conn, source, job_id) -> bool`
- `common.clean(html_text) -> str` strips tags and decodes entities (you may add paragraph-aware stripping for descriptions; keep paragraph and list breaks as line breaks).
- `common.money(lo, hi, symbol="£") -> str` returns `"£30,000 - £35,000"`, `"£30,000"` or `""` (store `_unknown_` when it returns `""`).
- `common.export_csv(conn, source, csv_path) -> int` writes the CSV.

**Your `job` dict must contain exactly these 12 keys:**

| key | meaning |
|---|---|
| `job_id` | unique within the source, formatted exactly as the pack says (example `myjobscotland:494353`) |
| `source` | lowercase constant from the pack |
| `title`, `company`, `location`, `salary` | text, `_unknown_` if unknown. `location` with several places = places joined by `"; "` |
| `description` | plain text (HTML stripped), `_unknown_` if not fetched |
| `posted_date`, `closing_date` | ISO `YYYY-MM-DD`, or `""` if unknown |
| `job_url`, `apply_url` | text |
| `raw_record` | the source record as a JSON string (never empty) |

**Files:** `DB_FILE = <site>.sqlite`, `CSV_FILE = <site>_jobs.csv`, both in the connector's own folder (`os.path.dirname(os.path.abspath(__file__))`). Running twice must not duplicate rows. **Never overwrite a stored description with `_unknown_`**: if a re-run only reads the list, keep the old description.

**Command line (every connector, exact flags):** `python <site>.py` runs the full job. `--limit N` stops after N jobs. `--pages N` stops after N list pages (where it applies). `--delay S` seconds between requests (never below the pack's minimum). `--demo` and `--selftest` as described below. Extra flags only where a pack asks for them (Jobs Go Public: `--list` / `--details` / `--ids-file`; jobs.ac.uk: `--keyword`; Workable and SmartRecruiters: `--slug` / `--company` and a `--companies-file`).

**What the dashboard expects:**
- Progress lines, flushed immediately: `[n/N] short text` (for example `[3/84] page 3: 25 jobs, 25 new`). Use `print(..., flush=True)`.
- A final summary line: jobs collected, how many new, how many have descriptions, and (where a pack gives a stated total) `collected X of Y`. **If X and Y differ, print a clear WARNING.**
- Exit code `0` on success, `1` on a real error, `2` if it stopped for a quota or a block.
- Write the CSV at the end and also after any early stop.

## HOW TO USE EACH RECON PACK

Build each connector in this order:
1. **Pure parser functions** that take text in (HTML or JSON as a string) and return job dicts. No network inside. Example: `parse_list_page(html) -> list[dict]`, `parse_job_page(html, base_job) -> dict`.
2. **A thin network wrapper** `fetch(url)` that applies the honest User-Agent, the delay, a 30-second timeout and the stop rules from Rule 4. The only code that touches the internet.
3. **A paging loop** that follows the pack's paging rule exactly, stops where the pack says, and checks the count against the stated total where one is given.
4. **`main()`** that ties them together with the flags above.

## THE EVALUATION FRAMEWORK (build it into every file, and RUN it)

Every connector contains a `--selftest` that you **actually run in your sandbox, for every one of the 7 files, and show the real output of in your reply**. You cannot reach the websites, so the selftest uses only the samples pasted in that site's pack, stored as string constants inside the file. Layers:

1. **Fixture tests.** Run the parser on every sample in the pack (list card, job page, messy sample) and `assert` the pack's EXPECTED ANSWERS field by field, copied exactly. **Never** compute expected values by running your own parser and pasting its output: that proves nothing.
2. **Contract tests.** For every row: all 12 keys present, none `None`; `source` correct; `job_id` has the pack's prefix; dates are ISO or `""`; `raw_record` is valid JSON; empty text became `_unknown_`; locations joined by `"; "`.
3. **Edge-case tests.** At least one for each "messy" point the pack lists (empty salary, duplicate locations, escaped HTML, a date with no year, a missing field).
4. **Paging tests.** Use a **fake fetch function** returning canned pages. Check it visits every page, stops at the right place, prints the count warning when collected and stated totals differ, and that a 403 or verification page stops the run with exit code 2 and no retry.
5. **Database tests.** Use a temporary SQLite file: saving the same job twice leaves one row; a re-run does not wipe an existing description with `_unknown_`; the CSV has the right columns and row count.
6. **Honesty test.** The code sends the honest User-Agent and does not retry after a block.

The selftest prints one line per check and ends with `SELFTEST PASSED (N checks)` or the first failure. **If a check fails, fix the code and run it again until it passes, for every file, before moving to the next site.** Never print `SELFTEST PASSED` if a check was skipped. If your sandbox cannot run something, say exactly what and why. `--demo` runs the pipeline against the fake fetch function and sample data (no internet) and prints the rows it would save.

## HOW YOUR REPLY MUST LOOK

One single reply containing, in this order:

1. A short intro (3 lines): you are building 7 connectors, one file each, from the packs, no framework.
2. **For each of the 7 sites, in the order given:**
```
## CONNECTOR <n>: <site name>   (pack <id>)
Summary (2-3 lines): what it collects, how many requests a full run needs, rough time with the delay.
### File: <site>.py
<complete code in one block>
### Selftest output (real, from running it)
<pasted output>
### Assumptions
<list; include anything the pack did not tell you>
```
3. At the very end, one **final table**: site | file | selftest result (passed N checks / failed) | anything I must check on the real site.
4. Then one short **"How I test on the real site"** list: for each file `python <file> --selftest`, `python <file> --limit 5` (expect 5 jobs), and the full run with the count line the pack says to expect.

**If your reply is running out of space:** write the files compactly (short comments, selftests that are thorough but terse) rather than dropping a site or abbreviating code. Every one of the 7 files must be complete. If you truly run out of room, finish the file you are on in full, then list the unfinished sites in a final line `NOT FINISHED: <sites>` so I can see it. Never silently skip a site.

## REMINDERS (repeated on purpose)

- **All 7 sites, one file each, in this one reply. Do not stop, do not wait, do not ask.**
- **Build only from the packs.** No guessing. Simple safe choice plus a note under Assumptions when something is missing.
- **Run every selftest and show the real output.** Expected answers come from the packs, not from your own parser.
- **No evasion.** Honest User-Agent, polite delays, stop on a block.
- **Reuse `common.py`.** Same 12 keys, `_unknown_`, ISO dates.

Begin now with Connector 1. The packs follow.

---
