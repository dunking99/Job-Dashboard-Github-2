# Apply: full plan (10 Dec 2026)

## Context
Alex wants two buttons on every job, **Auto-Fill** (fills, stops at Submit) and **Auto-Send** (fills and submits), with a **Watch** tick box. Agreed behaviour is in `plans/apply_agreed.md`. Alex hasn't reviewed it, so it is used loosely here. Planning so far covered behaviour only, not how each link in the chain works. This plan covers the whole chain:

**job → real application link → portal → sign in → fill → CV and cover letter → review → send → record**

Labels: **Tested** = we ran it on 10 Dec. **Code** = read in the code, not run. **Guess** = inference.

---

## 1. What exists today

| Link in the chain | State | Evidence |
|---|---|---|
| Finding the real application link | Part done. `apply/resolve_portals.py` → `portals.sqlite` (3,164 rows, 25 Nov). Browser step never run (664 Bright Network, 91 Milkround waiting). Only scored Strong jobs; Prosple, NHS, Jobs Go Public, GradFind and Policy never reach it (scores last built 24 Nov) | Code + DB |
| Portal detection | Works from URLs (`apply.platform_of`, `resolve_portals.EXTRA`) | Code |
| Question lists in advance | 738 forms read (Greenhouse 617, Ashby 50, Workable 35, Lever 29). 9,500 questions | DB |
| Filling | Greenhouse: own code (`apply.py cmd_fill`). Others: shared `fillers/engine.py` + 22 modules. **No page after sign-in tested on any platform. `--create-account` never run** | `HANDOVER_fillers.md` |
| Answers | `answers` table: **0 rows**. Only `applicant.json` fills anything; many keys the engine asks for (address, nationality, date of birth, gender…) are not in it | DB |
| Answer matching | Faulty: "Female" picks "Male"; "Not sure" picks "No"; US and EU visa questions use the UK answer; "mobile app development" gets the phone number | Tested |
| CV | `cv_render.py` makes a tailored one-page PDF from `me/cv.json` (12 of 15 bullets have 2 wordings). **Never uploaded**: the filler uploads `applicant.json cv_file`, which is empty | Code |
| Cover letter | 15 written once by a Claude session (`drafts/batch_001.json`). **No writer in the app, no file made, never uploaded** | Code |
| AI | `ai/ai_client.py` works (cache, daily limit, JSON check). **OmniRoute not running today** (port 20128 refused) | Tested |
| Wait / stop | Waits at robot checks, email codes and sign-in; stops at review page; never clicks Submit | Code |
| Record of what was filled | **None.** Printed to screen only | Code |
| Apply Desk | Queue of 5,904; "Open form and fill" runs the filler **inside the web request** (5-min cap) | Code |
| Tracking | `desk.sqlite track` 0 rows, `events` 0. No application ever recorded | DB |
| Closed jobs | `lifecycle.sqlite` (last run 23 Nov; 61% "unknown") + Greenhouse "gone" | DB |

### Bugs found (not fixed)
1. `desk.py:382`: a fill that times out crashes the Desk page (`ex.stdout` is bytes).
2. A Greenhouse job whose questions weren't read shows "Open form and fill", then fails.
3. Browser-read file fields are saved as `p1:resume`, so CV upload lookups miss them.
4. `--continue` overwrites page 1's saved questions.
5. Keychain hint breaks for platform names with spaces ("Civil Service Jobs").
6. `todo` and `status` disagree on which profile questions are missing.
7. `fill` with no job crashes.
8. `cv_render` can return a 2-page CV without saying so.
9. Old wording in the Desk ("Greenhouse only", "no automatic filler yet").
10. `fillers/`, `keychain.py` and the handovers are **not committed**.

---

## 2. Getting the real application link (the missing piece)

**Tested 10 Dec.** Bright Network's Apply link is `brightnetwork.co.uk/interstitial?type=job_apply&job_id=…&client=…&user_id=…`. The employer link is **not** in the job page; it only appears after that redirect, and the redirect needs a signed-in Bright Network account. Ofcom landed on `brightnetwork.ambertrack.co.uk/…/createaccount.aspx` (AmberTrack: no filler). An earlier script (`brightnetwork/safari_trace_apply_links.py`) did this for 10 jobs and all 10 worked: 6 Workday, 3 Babcock's own site, 1 Siemens, 1 PA Consulting.

### Per source

| Source | How we get the link | Effort |
|---|---|---|
| Employer ATS, SmartRecruiters, Public bodies, Policy orgs | Already the portal | none |
| Indeed (62k), TARGETjobs (5.5k), Prosple (3.8k), UniHub (947) | Already stored | Prosple: just needs scoring. TARGETjobs: 257 ad-wrapped links decode offline, 216 need one request. UniHub: 117 are only the employer homepage |
| Workable | Use `raw.linkoutUrl` when present (76) | small |
| Prospects | `prospects.ac.uk/redirect/job/apply/<id>`: one request following redirects | small |
| Adzuna, GradFind (289 point to Adzuna/Reed) | `/jobs/land/` redirect request; resolver exists but 100 refused last time | small, may need browser |
| Gradcracker | Read `/out/` link from the job page, then redirect | small |
| Charityjob, jobs.ac.uk, W4MP, Jobs Go Public | Fetch job page, read its Apply link, follow it (W4MP often email-only) | medium |
| NHS Jobs | Already has `--details` (reads Apply link) | run it |
| **Bright Network** | Signed-in browser follows the interstitial link (the old tracer, moved to the apply Chrome) | medium |
| **Milkround** (1,274 non-easy-apply), **eFinancialCareers** (WAF), **Totaljobs**, **StudentJob**, **LinkedIn** | Browser click on Apply | medium |
| Civil Service, NHS Scotland, Give a Grad a Go, Milkround easy apply, CV-Library, Reed | The board **is** the application system | filler per board |

### Design
1. **One resolver function** `resolve(job) -> (url, platform, how)`, used two ways:
   - **In advance**, in bulk, for the queue (so the dashboard knows the portal and cover letter need before you click).
   - **At click time**, if not known yet or older than N days.
2. Order: stored link → offline decode → plain request → browser.
3. Browser step runs in the **apply Chrome (9224)**, where Alex signs in to Bright Network, Milkround, eFinancialCareers once. It presses Apply, follows new tabs and second Apply buttons on employer pages, waits for the URL to leave the board, then classifies.
4. If it gets lost: "Click through to the form, then press Continue." It reads your tab and saves that link for next time.
5. Every result goes into `portals.sqlite` with `how` and date; the queue shows the portal.
6. Re-score (`relevance/score.py`) so all sources reach the resolver.

**Edge cases:** link dead (404) → archive; employer page with a list of jobs (not the form) → ask Alex; email-only ("send CV to…") → show the address, mark "email application", no filler; same job on several boards → resolve once, use the employer link; board easy apply vs external both offered → prefer employer.

---

## 3. Portals: which to make work first

Counts are top-rated jobs with a known portal (25 Nov, **881 of 3,164**; ranking may shift once the rest are resolved):

| Order | Portal | Jobs | Today |
|---|---|---|---|
| 1 | Greenhouse | 134 (+617 read) | Proven on page 1. Single page |
| 2 | Workday | 303 | Reached sign-in only. One account **per employer** (vendor docs) |
| 3 | Oleeo (tal.net) | 106 | Read 4 questions; past sign-in untested |
| 4 | Ashby, Lever, Workable, SmartRecruiters | ~110 | Question lists read; page 1 filled in tests |
| later | Oracle, iCIMS, SuccessFactors, Pinpoint, AmberTrack, Civil Service Jobs, board easy-apply | | |

Before choosing, **measure** (Phase 1 does this): after resolving every top-rated job, count portals again.

For each portal, "done" means: on 3 real employer forms, with Alex's real account, it gets from the job page to the review page; every box filled or listed as unanswered; nothing sent.

---

## 4. Filling

1. **One engine for every portal**, Greenhouse included (it's currently separate and skips recording, closed checks and waits).
2. **Save a fill record** (new table `fills`): job, date, page, label, value, source tag (stored / past / guess / blank). This is the "at a glance" page and the dated copy of what was sent.
3. **Answer store** replaces today's single `answers` table:
   - **About me** facts (name, address, nationality, date of birth, gender, ethnicity, sexuality, disability, parents' university, right to work UK/US/EU separately, visa need per country…). Sensitive answers never guessed.
   - **Question links**: wording → fact. New wording: offers the closest known one ("same as this?"). Manual linking page too. No AI.
   - **Employer answers** ("Why us?"): scoped to one employer, never reused without Alex seeing it.
   - Option choosing: exact match, then a synonym list (Female = Woman, Man = Male; "Prefer not to say"), never a partial match on Yes/No. Not sure → blank and listed.
4. **Notice corrections**: when the review page shows a value different from what it typed, ask "remember this?".
5. Declarations and signatures are never ticked for Alex.

### When to wait and when to stop

| Situation | Watch on | Watch off (background) |
|---|---|---|
| Robot check / CAPTCHA | Waits for you | Pauses the job, notifies, moves to next |
| Email or SMS code | Waits for you | Same |
| Sign-in, password in Keychain | Signs in | Signs in |
| No account | Asks; creates only if you say yes | Pauses, asks later |
| Required question unknown | Fills the rest, lists it, stops before Next | Same, then next job |
| Page doesn't change after Next | Stops: "stuck on page N" | Same |
| Closed job | Archive, nothing filled | Same |
| Review page | Auto-Fill stops. Auto-Send continues **only** if no blank, guess or declaration | Same |
| Unknown page for over N minutes | Stops, screenshot saved | Same |

---

## 5. CV and cover letter

**CV**
1. Per job: `cv_render.py` makes the PDF, the filler uploads **that file** (default: standard CV; "swap" picks another).
2. Flag if it runs to 2 pages.
3. Adding CV material (the "CV Builder" topic) is planned separately.

**Cover letter**
1. **Is one needed?** Form question list (known for 738 forms; 13 required, 230 optional) + job description sentence (needed / optional / not wanted) + the form itself. Optional: ask Alex.
2. **Written after the form is filled** (agreed), from: the advert, the form's questions, Alex's CV facts, Alex's own reasons. Through `ai_client.ask` (needs OmniRoute running). Never claims anything not in Alex's profile; gaps marked `[ALEX: …]`.
3. Turned into a PDF (same Chrome method as the CV) or pasted into a text box.
4. Approve / modify. On modify, the filler goes back to that page and replaces it.
5. Employer "Why us?" written answers: same writer, same approval.

---

## 6. Buttons and lists
1. **Auto-Fill**, **Auto-Send**, **Watch** on every job (Jobs page, every finder, Desk).
2. Runs go into a **job queue run by a background worker**, not the web page (fixes the 5-minute crash). Several jobs can run one after another; a stuck one waits while the rest go on.
3. Lists: **To apply**, **Needs you** (stuck jobs and questions together), **Applications** (date, employer, deadline, status), **Archive** (closed and past).
4. Warning before a second application to the same employer.
5. **Auto-Send** is built last. The project rule "never press Submit" changes only when it is built. I never submit a real application in testing; Alex's first real sends are his.

---

## 7. Phases

| Phase | What | Done when |
|---|---|---|
| 0 | Fix bugs 1-9, commit the apply folder (when Alex says) | Desk survives a timeout; tests pass |
| 1 | Resolver for every source + re-score; Bright Network in apply Chrome | Every top-rated job has a portal or a reason; portal table recounted |
| 2 | About me page + answer store + matching fixes | Made-up test cases (gender, visa, Yes/No) all right |
| 3 | One engine, fill record, at-a-glance page | Greenhouse on 3 real forms with Alex's details, nothing sent |
| 4 | Workday, then Oleeo, then the next by count | 3 real forms each reach review |
| 5 | CV upload + cover letter writer + approve/modify | Letter written after fill, replaced on modify |
| 6 | Buttons, background worker, lists, batch | 5 jobs in one batch, one stuck, others finish |
| 7 | Auto-Send with its checks | Alex sends his first ones by hand first |

Recommended first real milestone: **one complete Greenhouse application** (Phases 0, 2, 3, with Alex pressing Submit).

---

## 8. Verification
- Unit tests (new `apply/tests/`) for matching, option choosing, cover letter need detection, resolver per source: made-up inputs, run with `venv-mac/bin/python -m pytest`.
- Live: test Chrome (9240) with `applicant.test.json` for page 1; Alex's apply Chrome for real accounts; never press Submit; screenshots per page.
- Resolver: run on 20 jobs per source, compare by eye with clicking Apply.
- `verify/verify_site.py`-style checklist per portal.

---

## 9. What Arena could do (outline only; briefs later)
Arena can read the GitHub repo, so it can work on the real code, not just samples.

**Before any Arena stage: commit and push.** GitHub's copy is from 25 Nov (`1166af5`). Since then 1,125 files have changed and none are pushed, including all of `apply/fillers/`, `keychain.py`, the handovers and `finders/`. Not on GitHub, and staying off it: every `.sqlite` (gitignored), `apply/me/` (gitignored), `.env`, Chrome profiles. Arena therefore gets the code plus small sample data in a zip, cut from the real databases.

Arena can't use Alex's accounts, Keychain, his browsers, or forms behind his sign-ins.

| Stage | Arena piece (works in the repo) | Stays local |
|---|---|---|
| A | **Phase 0 bug fixes + tests** for `apply.py`, `engine.py`, `desk.py` (list in section 1) | Running against real DBs |
| B | **Answer store + matcher**: About-me facts, question links, option choosing with synonyms; tests from sample questions taken from `apply.sqlite` | Alex's real answers |
| C | **Resolver** for public boards (Prospects, Gradcracker, Adzuna, TARGETjobs ad links, Workable `linkoutUrl`, Jobs Go Public, Charityjob, jobs.ac.uk), tested on public pages | Bright Network, Milkround, eFinancialCareers (signed-in browser) |
| D | **Cover letter need detector** (description + form) and **writer prompt + checker** (no claims outside the profile), on a made-up person | Alex's CV and letters |
| E | **One engine** (Greenhouse moved in), fill record table, background worker, at-a-glance page, lists and buttons | First live runs on real forms |

Not for Arena: portal fillers past sign-in (need real accounts), Keychain, Bright Network/Milkround browser steps, Auto-Send.
