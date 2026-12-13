Part 5b. Same repo and branch (`arena/31e892c0-job-dashboard-github`, from 6d26a38), folder `site-scraping-scripts-v2/`.

Goal: I press Auto-Fill on any job, carry on with something else, and later see which are ready for me to submit and which need me. Build in the four stages below, in order, with one commit per stage.

## Stage 1: four faults still in 6d26a38

1. **The "Female" → "Woman" drop-down is still blank.** `engine.record()` runs before filling and writes `p1:<field>` rows with empty options into `questions`; the Greenhouse hook's lookup (field OR label) finds that empty row. A real react-select has no option elements until it is opened, so your mock, which has them in the page from the start, hid this. Also, every Greenhouse fill now leaves a second copy of each question in `questions`. Fix both. Test with a drop-down that creates its options only on click, with and without a stored question row, including "Man" against Male / Female.
2. **A job advert with no form, only an "Apply now" button, returns `ready_to_submit`** with nothing filled (also with just a search box on the page). It should not.
3. **A failed CV build is not recorded.** The message is in the returned result but not in `fill_runs`, so the at-a-glance page never says it.
4. **After the Desk's 300s timeout** the fallback run row gets a new `run_at`, so the at-a-glance page shows none of the boxes filled before the kill. It must show them, and must never count boxes from an earlier run.

## Stage 2: background runs

- A worker runs fills one at a time, outside any web request, with no 300s web limit. The list of waiting and finished runs is saved in `desk.sqlite`, so a Desk restart loses nothing and a half-done run shows as needing me. (`desk.sqlite` already has a table called `queue`: that is the job list, not this.)
- **Watch** ticked: I am looking, so it waits for me at robot checks, email codes and sign-in. Unticked: it never waits; the job goes to "Needs you" with the reason and the worker moves on.
- Each job keeps its own tab open in the apply Chrome, so I can finish it and press Submit.
- Several jobs can be selected and run one after another. A stuck, failed or crashed job never holds up the rest.
- It must work for **any job in any source database**, not only jobs in the Desk's list (`row_from_source`), including a Greenhouse job whose questions have not been read yet (read them first). No filler for the site: say so and open the link. Closed job: nothing filled, it goes to Archive.
- Cover letters: needed → fill the whole form first, then write the letter and show it to me with Approve and Change. After either, the job is queued again and the new letter goes in. Optional → ask me yes or no per job; for a batch, ask all of them together before it starts.

## Stage 3: buttons and lists

- An **Auto-Fill** button and a **Watch** tick box on every job: the combined Jobs page (`finders/jobs/static/app.js`, replacing "Start applying"), the shared finder page (`finders/static/app.js`), the Bright Network, UniHub and eFinancialCareers pages, and the Desk. Keep "Open apply page" and the existing look of each page.
- The Desk gets four lists: **To apply**, **Needs you** (stuck jobs and unanswered questions together), **Applications** (date, employer, deadline, status) and **Archive** (closed and past). Nothing is ever deleted.
- An "I've submitted it" button moves a job to Applications and keeps a dated copy of what was filled, which later runs cannot change.
- Before a second application to the same employer, warn me and let me carry on or not.
- If the Desk is not running when a finder button is pressed, I should be told that, not given a browser error.
- The Desk must refuse POSTs from other websites (check Origin and Host), while still accepting the local dashboards on their own ports, under both `127.0.0.1` and `localhost`.

## Stage 4: learning from me

- **Remember this?** On a filled job, a button re-reads the open form, shows what I changed or typed myself, and asks for each whether to remember it. Store it through the existing answer store and fact links. Never offer passwords or declarations. Employer-specific answers are saved for that employer only.
- **"Why us?" button** for written questions: drafts with the same AI helper and the same no-invented-claims checks as the cover letter. I approve before it can go into a form.

## Limits

- **Do not build Auto-Send.** Nothing may click Submit, Apply or Send, or tick a declaration.
- No logging in to or submitting any real site. Made-up forms and a made-up person only. Don't commit generated files (your last patch included `apply/cv_out/gh_item*.html`).
- Tests must pass whether or not `apply/me/cv.json` exists (`test_item5_cv_uploaded_only_to_cv_or_resume` fails when it does).

## Proof

Tests that go through the real Desk routes and worker, not only helper functions. For stage 1, show each new test failing on 6d26a38. Show the real output of the whole test run, give me screenshots of the four lists and the buttons on a finder page, and list what you did not test.
