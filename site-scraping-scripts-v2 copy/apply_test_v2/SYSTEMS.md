# Systems page (`/systems`) and the fillers added with it

Open Apply Desk, press **Systems** (between Archive and About me). Logic: `systems.py`. `desk.py` only has the nav item, the two route hooks, the import and `systems.install(...)` in `main()`.

## What each part tells you
- **Where to start**: systems whose page 1 is not yet proven, ordered by queued jobs a fix would unlock, with one named "test next".
- **Table**: one row per system (aliases merged: Oracle+Taleo, the two Milkround names). Queue jobs, questions read, the six-rung ladder, last real run, what you must do.
- **Ladder rules**: *Ran* = a row in a database (`questions`, `fill_runs`, `fills`, or a test on a real address in `system_tests`). *Noted* = a quote from FILLERS.md / HANDOVER_fillers.md (25 Nov), re-checked against the file on every load; if the quote is gone the rung falls back to *Never tried*. *Never tried* = neither. A rung is never shown as working without Ran or Noted. Old `--test` rows (they hold `test.person@example.com`) and tests on local fake pages never count.
- **Detail** (`/systems?s=workday`): ladder with sources, what needs you, recent real runs, test runs (kept apart), blank boxes with `why_blank`, screenshot, fix report, jobs with `/job?key=` links.
- **Test one**: runs `apply.py fill ... --test` in the background (fake person from `applicant.test.json` with a fake PDF kept outside the repo). Live output, 180 s limit (`SYSTEMS_TEST_LIMIT`), Stop button. One Chrome user at a time: a test refuses to start while Auto-Fill or "Open form and fill" is running, and Auto-Fill/"Open form and fill" wait or refuse while a test runs (`systems.ChromeLock`, wired in `install`).
- **Copy fix report**: system, module file, page address (query string removed), step, status, reason, blank boxes with `why_blank`, end of log, re-run command. Typed values, emails, phone numbers, applicant.json values and "signing in as" lines are removed (`systems.scrub`). Real runs have no log saved anywhere, so their report says so.

## Changes outside the page
- **`--test` no longer writes to apply.sqlite.** Before: with a job key it wrote `fill_runs` (status "running" then the result), `fills` (the fake person's values), `questions` and `jobs.read_at/state`, and built the real person's tailored CV and cover letter. Now a test works on an in-memory copy and skips CV/letter building. (`--url` runs already did.) New option `fill --result-json FILE` (question wording and reasons only, no values).
- **Tests protect the real databases**: `tests/conftest.py` points `APPLY_DB`, `DESK_DB` at a temp copy.
- `apply.PLATFORMS` knows 28 more systems; `resolve_portals.py reclassify` re-reads stored links offline with them (on a copy: 16 of 1587 jobs got a system; the rest are boards that only a browser can follow).

## Coverage (portals.sqlite, jobs per platform name -> filler)
Already had a filler: Workday 303, Milkround 219, Greenhouse 134, Oleeo 106, Oracle 65, SmartRecruiters 63, iCIMS 46, SuccessFactors 42, Pinpoint 26, Workable 24, Civil Service 21, Ashby 16, Teamtailor 10, Eploy 4, Lever 2, iTrent 2, Eightfold 2.
**New, written from public pages / known behaviour, never tried on a real form:** BambooHR 4, Recruitee 3, TalentLink 2, Zoho Recruit 1, PageUp 1, HiBob 1, Cornerstone 1, Cezanne 1, BrassRing 1, and, for links found by the new patterns: Kallidus, TARGETconnect, ContactHR, People HR, JOIN. Also modules for Avature, Jobvite, Tribepad, JazzHR, Breezy, Personio, Dayforce, UKG, Phenom, HireHive, Rippling, Webrecruit, HireRoad (none seen in the data yet).
**No system known (1936 jobs):** "Unknown (needs browser)" 1219 (Bright Network 664, eFinancialCareers 464, Milkround 91), Employer site 186, blank 182, Adzuna link refused 100, board links not looked up 117, "On the board" 127, Reed without link 5. New module `fillers/employer.py` ("Boards & unknown links"): presses the board's Apply button, looks at the address it lands on, hands over to that system's filler, or fills a plain form with the shared engine. It is the least proven filler.
Not a system: "Gone (page removed)" 128.

## Bugs found on the way
1. **Old tests wrote to the real database** (fixed): `tests/test_phase0_bugs.py` sets `APPLY_DB=:memory:` after other test files had imported `apply`; a full run left a `dummy:123` row ("Fill timed out after 300s") in the tracked `apply.sqlite` and created `desk.sqlite`. `conftest.py` fixes it.
2. **`--test` with a key recorded as a real run** (fixed, above).
3. **Old tests leave `cv_out/gh_*.html` files** (reported): untracked files appear after a full run.
4. **POST without Origin and Referer is accepted** (reported, not changed): `desk.do_POST` checks `if origin and not is_origin_allowed(origin)`; `curl -X POST` with no headers to `/systems/stop` returned 303. Browsers always send Origin on POST, so this is not reachable from a web page, but any local program can post. A cross-site Origin returned 403.
5. **Job list cannot be built if `relevance/scores.sqlite` has no `scores` table** (reported): `build_queue` raised `no such table: scores` in this checkout, so the queue stayed empty (I seeded a copy for the screenshots).
6. From reading the code only (not run): `apply.fill_job` calls `ensure_job` before test mode switches to the in-memory copy, so a test on a key missing from `jobs` could still add a `jobs` row.
7. `is_origin_allowed` accepts `0.0.0.0` as a local host (harmless, noted).

## Honest limits
- Nothing was tried on a real employer form, nothing was signed in, no account made. Fillers were proved only on local fake forms (`tests/fake_forms/`): plain employer form, BambooHR-style, Recruitee-style, board link handing over to BambooHR. The other ~25 new modules are tiny (press Apply, then the shared engine) and have only been imported, not run against a page.
- Keychain check needs macOS (`security`); here the page says "can't check". Building the tailored CV needs Google Chrome in /Applications (Mac).
- The "Open form and fill" and Auto-Fill paths were only exercised through the lock; a real fill needs the apply Chrome (`open_chrome_apply.command`).
