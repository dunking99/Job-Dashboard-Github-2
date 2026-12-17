# Form fillers: handover (25 Nov, paused because usage ran out)

## What exists
- `apply.py`: Greenhouse code is unchanged. I re-tested it after all the edits: a Qube form filled 12 boxes, and Submit was not pressed. For every other platform, `extract` and `fill` now hand the job to `fillers/<platform>.py`. The platform comes from `portals.sqlite` first, then from the job's own links.
  - `extract [--platforms ...] [--greenhouse-only]` uses the public readers. `extract --browser` reads page 1 of public forms in Chrome.
  - `fill KEY [--test] [--continue] [--create-account] [--wait S] [--no-watch] [--cdp URL] [--url LINK --platform P] [--me FILE]`.
  - `todo` now also lists jobs whose state is `browser`.
- `fillers/engine.py`: the shared engine. It does these things:
  - reads every question on the page (all frames, shadow DOM);
  - finds the answer (applicant.json, then saved answers, then extra profile keys);
  - fills the page and presses only Next / Continue / Save and continue;
  - **never presses Submit / Apply / Send**;
  - stops on Review;
  - on pages whose only button is Submit-like, waits for Alex to press it, then fills the next page;
  - waits for Alex at robot checks and email codes;
  - signs in only with a password taken from Keychain;
  - creates accounts only with `--create-account`;
  - in `--test` it never signs in and never presses Next;
  - records the questions it meets, so that `todo` lists them.
- `keychain.py`: macOS Keychain only. The service name is `job-apply-<platform>-<tenant>`, and passwords go in through stdin. The self-test passed, and the dummy item was deleted afterwards.
- `desk.py`: only the "Open form and fill" part was changed. `can_autofill` now accepts any platform that has a filler. Platforms other than Greenhouse run with `--wait 240 --no-watch`. The help text was also updated.
- Modules: workday, oleeo, oracle (Taleo too), smartrecruiters, icims, successfactors, ashby, workable, lever, pinpoint, teamtailor, milkround, civilservice, nhsjobs, trac, eploy, itrent, epso, inspira.

## Tested by me (test Chrome on port 9240, fake applicant.test.json + a fake PDF; nothing was sent)
| Platform | Real page | Result |
|---|---|---|
| Ashby | Lottie Financial Analyst | Name, email, LinkedIn, CV, both Yes/No questions filled; stopped at "Submit Application" |
| Lever | Anomaly placement | 6 of 9 filled (company, portfolio and other website were left for Alex) |
| SmartRecruiters | S&W Audit graduate | Page 1 filled (names, emails, CV, phone); found "Next", did not press it in test mode |
| Pinpoint | Dixon Wilson | Name, contact, address, university filled; dates and degree left; date of birth hook works |
| Oracle | JPMC | Apply Now, then email filled on the email step; stopped before Next (which sends a code) |
| iCIMS | Aon | Apply, then email page filled; stopped |
| Workday | BDO | Apply, then Apply Manually, then "Sign in with email"; stopped at sign-in |
| SuccessFactors | MHA | "Apply now »" pressed; stopped at sign-in |
| NHS Jobs | U0024-26-0025 (`--url`) | "Apply for this job" pressed; stopped at sign-in |
| Oleeo | RSM | Eligibility page read (4 questions); no saved answers yet; its button is "SUBMIT" (the filler waits for Alex) |

Public readers that were run for real (HTTP only) into apply.sqlite:
- Ashby: 50 read, 23 gone.
- Lever: 29 read.
- Workable: about 4 read, 9 gone; the rest is still running or was rate-limited (429).
- SmartRecruiters: 67 open, 46 gone.
- Workday: job JSON gives whether the job is open and its end date; some sites answer 403, and those jobs are now set to `browser`.

## Built but untested
- Every page after sign-in on Workday, Oleeo, Oracle, iCIMS, SuccessFactors, Civil Service Jobs, NHS Jobs, Trac, Eploy, iTrent, EPSO, UN Inspira. Reaching those pages needs Alex's accounts.
- `--create-account` on every site (on purpose: no real accounts were made).
- Workday has extra code for "My Experience" (it opens an Education entry) and for its prompt boxes (How did you hear, field of study). This code was written from Workday's known page labels and has never run.
- Milkround: my Chrome got "Access Denied" (Akamai or VPN). Civil Service Jobs: a robot check came first.
- Teamtailor: the job tested had a 404 form link. The fallback to the job page has been added but not re-run.
- jobs.workable.com "view" listings often point to other sites, so there is no form to fill.
- `extract --browser`: written; its test run was stopped by the pause.

## Next steps (in order)
1. Let the running `extract --platforms Workable Workday` finish (log: scratchpad `extract_w2.log`). If it was killed, re-run it; it skips jobs already read.
2. Run `extract --browser --cdp http://127.0.0.1:9240 --limit 3` once in a test Chrome to check it.
3. Write `apply/FILLERS.md` (this file holds the content) for Alex. It should include:
   - what Alex does once per site: `python keychain.py set workday <tenant>`, or `fill KEY --create-account`;
   - the optional new applicant.json keys: address_line1, address_line2, postcode, county, nationality, current_employer, current_title, date_of_birth, secondary_school, phone_type, gender, ethnicity.
4. Alex's first real Workday run, e.g. `fill targetjobs:7334e35b-...` (BDO), then fix the selectors from what it prints.
5. Re-test Teamtailor and Civil Service Jobs (pass the robot check by hand).
6. NEW_SOURCE_PLATFORMS.md was never written by the other helpers. I covered NHS Jobs (11,884 jobs), Trac, Eploy, iTrent, EPSO and UN Inspira from the new source DBs. Re-check once that file exists.

Backups: the original `apply.py`, `desk.py` and `apply.sqlite` are in this session's scratchpad (`apply.py.orig`, `desk.py.orig`, `apply.sqlite.bak`). My test Chrome is closed.
