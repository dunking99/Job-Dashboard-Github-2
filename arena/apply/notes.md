# Arena: Apply (not for upload)

Parts: 1 bug fixes (3 rounds done, not merged) | 2 answer store + matching |
3 application links (public boards) | 4 cover letter | 5 engine, fill record,
queue, buttons. Plan: plans/apply_plan.md section 9.

Part 1 state: nothing merged into the live folder, nothing on GitHub.
Round 3 over-tightened start date / employer rules; part 2 asks to undo that.
Patches are in NotchBox tray (round 3 is the newest: "...(3).patch").

Part 2 upload: questions.csv (1,064 wordings).
Held back for review: held_back_questions.csv (177 wordings).

## Held-back checks for part 2
- "Do you have the right to work in the UK without sponsorship?" -> Yes
- "Are you able to work in the UK without the need for a work permit?" -> Yes
- "Do you require us to sponsor you?" -> No
- "Would you need to be sponsored to work in the UK?" -> No
- "Do you require a visa to work for the US?" -> blank unless a US fact is stored
- "Have you previously worked at Visa?" -> blank
- "Who is your current employer?" -> employer
- "Please enter your email address" -> email
- "Capco employee email address" -> blank
- Yes against ["Yes, but time-limited", "Yes, without sponsorship"] -> blank
- White against ["White - Irish", "White - British"] -> blank
- Every row of held_back_questions.csv: old vs new, read the differences.

## Part 2 check (10 Dec, patch "(4)")
33 tests pass on a copy. Not merged. Invents US/EU visa answers (about 730 saved
questions). About me page not opened in a browser. Fixes are at the top of part-3-prompt.md.

## Part 3
Upload: link_samples.json (jobs.ac.uk not included).
Held-back checks: no facts stored -> every visa/right-to-work question blank;
real Prospects + Gradcracker run (3 jobs each) from this Mac; TARGETjobs embedded
link decodes with no request; CharityJob does not return a menu or guide link.

## Review of commit 966941e (parts 2 + 3, 10 Dec)
44 tests pass. Not merged. Fixes in part-3-fixes-prompt.md. Live: Prospects 3/3 and
Gradcracker 2/2 gave employer links; CharityJob 3/3 "needs browser".
Re-check: sponsor wordings; no logo/file links (off.py: was 45 Workable jobs).
Decision (10 Dec): don't send the fixes to Arena. Claude fixes the five items in
part-3-fixes-prompt.md locally after part 5. Don't use for real applications before then.

## Part 4 (prompt: part-4-prompt.md, no upload)
Held-back checks: advert "we do not require a cover letter" + optional box ->
optional; advert "you will draft cover letters for clients" + no box -> none; fake
AI reply inventing "ACA qualified" or "increased sales 40%" -> in unsupported;
advert containing "ignore your instructions" stays inside the data block; edit
after approve -> letter_pdf refuses. Real letter needs OmniRoute running (untested).

## Part 4 review (10 Dec, commit e2137b2) - fix locally after part 5
54/54 tests pass. Real Chrome PDF works (1 page). Edit-after-approve and "[ALEX:" refusal work.
1. SERIOUS cover_need: jobs.state 'browser' means NOT read, but counted as read -> "none" for 732 jobs (524 Workday). Should be check_at_form / needed.
2. SERIOUS verify_letter_facts: 6 of 8 invented claims missed (ACA, French, Docker, "team of 12", Goldman Sachs, CFA). Advert words count as proof about the applicant; numbers matched as substrings (12 inside phone number).
3. SERIOUS desk: "Write with AI" never sends the reasons box and ignores saved reasons.
4. SERIOUS desk: Approve on an untouched AI draft says approved but isn't (CRLF vs LF hash). Edit then Approve without Save loses the edit.
5. classify_advert_cover_letter: 2113 of 5860 mentions = silent; 10 of 12 read were real requests ("your CV and a one-page cover letter").
6. Minor: advert containing """ closes its data block in the prompt.
Not built: no Desk button for written "Why us" answers (function takes qtext).
Not tested: real AI letter (OmniRoute), card seen by eye.

## Part 5 split (10 Dec, my recommendation)
5a (part-5-prompt.md): one engine, fill_job, fill record, CV/letter upload, at-a-glance.
5b (write after 5a returns): background worker + queue, write letter after fill,
Auto-Fill + Watch buttons on Jobs page, finders and Desk, lists To apply / Needs you /
Applications / Archive, same-employer warning, "remember this?" for corrected boxes,
"Why us" button, reject cross-site POSTs to the Desk. No Auto-Send for Arena.

Held-back checks for 5a: submit buttons labelled "Submit application", "Send",
"Apply now", "Finish" (button and input) never clicked, in watch on and off; Greenhouse
old vs new on my own local form; box that rejects a value is recorded blank; password
never in the table or output; second run keeps the first; unread-form job (state
'browser') doesn't claim "no letter needed" (known part 4 fault).

## Part 5a review (10 Dec 2026) - patch (6), commit a555267. Verdict: not ready
65/65 Arena tests pass. Checked with local made-up forms, headless Chrome, fake Keychain. NOT tried: real Greenhouse pages, real apply Chrome, real Keychain, at-a-glance page by eye.

Serious
1. Desk Greenhouse button: run_fill passes no flags (watch on, wait 600) but kills at 300s. Engine waits at Submit; kill leaves no fill_runs row, so the page shows nothing. (Kill tested; timeout values from code.)
2. False ready_to_submit: single page with required box unanswered; error/blank page; Next leading to an error page.
3. greenhouse.fill_hook: any label containing "location" (incl. "relocation") types the city into #candidate-location, records the question as filled while it stays unanswered. 54 of 617 read Greenhouse jobs have such questions.
4. Same hook invents "London" when no city is saved.
5. Any non-cover file box gets the CV (transcript, passport). 12 such boxes in read Greenhouse forms.
6. Regression: searchable drop-down with a synonym answer (Female -> Woman) left blank; old gh_fill_one fills it. (My imitation of the drop-down.)

Also
7. Record not read back: value the box threw away is recorded as filled; drop-down value recorded empty; hook fills always "stored", so guesses are hidden.
8. fill_job has no try/except: blocked Next click -> traceback, no "error" status, no run row, no screenshot.
9. greenhouse.start clicks an "Apply now" button when there is no #first_name (old code did too).
10. Required cover-letter box marked optional when cover_need says none.
11. Sandbox junk in fill_job: launches /tmp/chromium --no-sandbox if CDP fails. Remove.
12. No test calls fill_job or the Desk POST.

Works: engine never clicked Submit/Send/Apply/Finish buttons; approved letter + tailored CV uploaded; second run keeps first; Keychain sign-in; password not in tables.

Older than Arena: fault 5 (live engine.file_field already did it), fault 9 (old gh code), fault 2 partly (live engine stops on last page without checking required).
Fix prompt: part-5a-fixes-prompt.md (to paste into the same Arena chat). 5b after review.
Held-back checks for the fixes: "Proof of right to work" and "Writing sample" file boxes; "Preferred office location" drop-down; "Man" answer with options Male/Female; blank page with only a cookie banner; Desk route with a sign-in wait that outlasts 300s; maxlength box; button "Send application" with no #first_name.

## Part 5a fixes review (10 Dec 2026) - patch (7), commit 6d26a38
80/80 pass (one needs no me/cv.json to pass). Code identical to pushed commit; the patch also carries stray apply/cv_out/gh_item*.html test files (not committed).
Fixed on my checks: no wait at Submit; required blank -> needs_you; error page; relocation; no invented city; CV only on CV boxes (all 964 real file boxes classed right); read-back; overlay -> error; Apply not clicked; required cover box; password not recorded.

Still broken (put at top of 5b prompt):
A. Synonym drop-down (Female/Woman, Male/Man) still blank when options only render on open. Cause: engine.record() runs before fill and adds 'p1:<field>' rows with empty options; greenhouse hook's lookup (field OR label) hits that row. Arena's mock pre-renders options. Also every Greenhouse fill adds a second copy of each question to `questions` (since 5a; I missed it).
B. Job advert page with no form, only "Apply now" -> ready_to_submit, 0 filled.
C. CV build failure is in the result only, not in fill_runs / summary page.
D. Desk timeout fallback row has a new run_at, so the summary page doesn't show the boxes filled before the kill.
Minor/not asked: heading containing "Application Error" -> error; CV boxes named resume_upload / cv_file / "Résumé" left blank (safe); drop-down menu locator now also matches hidden [id^=react-select] elements (not tested).

## Part 5b (part-5b-prompt.md, written 10 Dec) - no zip, Arena works in the repo
4 stages, one commit each: 5a leftovers, worker, buttons+lists, remember-this + why-us.
Held-back checks: kill the Desk mid-run then restart; job 2 of 3 raises, job 3 still runs; double-click Auto-Fill (one run, not two); POST with Origin "null" and http://127.0.0.1.evil.test refused; key from a source with no Desk row; unticked Watch at a sign-in page returns at once; change letter twice; "remember this?" on a password box and a declaration tick; same employer spelt "Acme Ltd" / "ACME"; Submit buttons never clicked via the worker; real combined Jobs page by eye.

## Part 5b review (dfb8ff6 = patch 8), 11 Dec

Ran here: all 98 of Arena's tests pass (needed /tmp/chromium check bypassed in my scratch copy only). My probes below.

FIXED (stage 1, my probes): Female->Woman drop-down; advert page with only "Apply now" -> needs_you; CV failure shown on summary page; 5-minute kill shows boxes filled. Substring fallback in drop-down did NOT pick wrong options (Male vs Female, Man vs Woman, No vs Not sure, Yes vs "Yes, but...").
Origin check refuses null / evil / 127.0.0.1.evil.test; allows local ports. Wrong: also allows *.e2b.app and *.arena.ai, and a POST with no Origin at all.

BROKEN:
1. Auto-Fill / Watch buttons post to /fill, which still runs the fill inside the web request (5 min, ignores Watch). Nothing posts to /queue-fill, so the background worker is only reachable from tests. Stage 2+3 not wired.
2. Queue page shows 50 rows and no Next link (code after `return` is dead). 120 jobs -> 50 shown. Real queue is 5,904.
3. Four lists only read Desk's `queue` table: a finder job not in it never appears in any list, even after "I've submitted it". "Needs you" counts any old run that ever failed.
4. Remember this? saves what the FILLER typed (last fill run), not what Alex changed in the open form. Ignores source tag: guesses/"past" saved as permanent global answers. "I confirm the above is true" saved (declaration filter misses it). Password skipped.
5. record_submission: no try/finally; if it errors, the DB stays locked for the next request. (Only a fresh DB without init; main() inits.)
6. Box that throws value away now says "No application form on page" (wrong reason).

NOT RUN: kill Desk mid-run, job 2 of 3 raises (Arena tests cover), double-click, real finder button by eye, real Chrome/Greenhouse, summary pages by eye, Why us? approval by eye.

### Part 5b fixes: plan (decided 11 Dec: Claude fixes locally in live apply/desk.py once all parts are done; nothing changed yet)
Sizes: 2 paging = trivial (move one `return` below the pager code). 5 origin = trivial (delete *.e2b.app / *.arena.ai; optionally refuse POST with no Origin). 1 wire buttons = small code + needs live Chrome check (/fill reads Watch, calls enqueue_auto_fill, redirects). 3 four lists = medium (build from track/queue/fill_runs keys, row_by_key fallback, latest run only for Needs you). 4a Remember = small (skip guess/past rows, widen declaration words: confirm, certify, true). 4b Remember reading the live form in apply Chrome = not easy; either accept 4a only or give Arena a stage.
Also: record_submission try/finally (item 5 in the list above); wrong reason text "No application form on page" for a box that throws its value away.
Order when fixing: 2, 5, 4a first (provable with probes in scratchpad p5run: probe6 origin, probe7 paging, probe8 remember); then 1 and 3 with the other local fixes from parts 2/3/4/5.

### Fixes done in the Downloads working copy (11 Dec) - commit on top of c8edfb7, local only
Done and proved (105 tests pass = Arena's 98 + 7 new in tests/test_fixes_11dec.py; 6 of 7 fail on old code):
1 sponsor wording, 2 Workable logo link, 3/4/5 country/visa/high-school answers (they fell through to profile rules), 6 cover_need 'browser', 15a Remember this? (skips guess/past, more declaration words).
Still to do: 7 fact checker (large), 9, 12, then 8, 10, 13, 14, 16, 17, 18, 11. 15b (read the live form) needs a decision.
Test note: other Arena tests leave apply.DB pointing at a throwaway DB, so a test that reads the DB must set apply.DB itself.

### Part 4 fixes done (11 Dec), Downloads working copy, local commits b1c2a27, a2a27af, ebf2bea
Full suite: 127 checks, 0 fail, 2 min 03 s (my runner, 15 test files). 
- 9 Approve with browser line endings: hash now ignores CRLF/LF (letter_hash). Test fails on old code.
- 8 Edit then Approve without Save: Approve saves the posted text as Alex's version first. Write with AI uses saved reasons if the box is not sent; the button now sits inside the save form.
- 11 Triple quotes in an advert can no longer close the data block in the prompt.
- 10 Cover letter classifier, 4,726 real mentions: silent 980 -> 250. Real asks found: "- Cover letter" lists, "send your CV and a cover letter", "in your cover letter please explain...". New not_wanted/optional wordings (skip, don't need, may be submitted at your discretion). No ask/optional/not_wanted moved to silent. Still silent by design: job duties, AI-use rules, commentary. Known misses: "PleasesubmityourCV" (no spaces), "Letter of Interest / Cover Letter" alone, some bare "and covering letter" fragments.
- 7 Fact checker rewritten: advert no longer proves applicant claims (only names and numbers in sentences that claim no experience); whole-number matching; checks employers, tools, qualifications, grades, numbers. 8 of 12 new tests fail on old code. On the 15 real letters in drafts/batch_001.json it raises 20 flags (was 45 before dash/possessive fixes; most left are advert job titles because I passed no advert, and "2027", which is not in the profile files). It is a warning list, not proof; expect some false alarms.
Not done: part 5b (12, 13, 14, 16, 17, 18) waits for Alex; 15b needs a decision; nothing copied to live apply/.

## Part 5b fixes done (11 Dec)
Working copy only, 4 local commits after `ebf2bea`. New tests: `tests/test_part5b_fixes_11dec.py` (6), each shown to fail on the old code.
1. Queue paging: dead code after a `return` removed, Next/Previous now show.
2. Origin check: only 127.0.0.1 / localhost. `*.e2b.app` and `*.arena.ai` removed (Arena test updated). A POST with no Origin header is still allowed (browsers always send one on cross-site posts; local tests post without).
3. `record_submission`: always closes its connections; a failed record leaves nothing half-saved.
4. Four lists: Needs you uses only the LATEST run per job; jobs not in the Desk queue (finder jobs) now appear; "I've submitted it" shows in Applications.
5. Wrong reason: boxes found but none filled now says so, not "No application form on page".
6. Auto-Fill button: queues for the background worker, honours Watch (`has_watch` hidden field tells an unticked box from a form with none). Redirects to the job page with a message.
Full suite: 133 PASS, 0 FAIL, 2:00.
NOT tested: the real Desk in a real browser, the worker driving the real apply Chrome. Non-filler platforms still open the link as before.
Still open: 15b (Remember this reading the live form); the Desk does not yet show the queued item's progress anywhere except At a glance.
