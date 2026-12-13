# Part 5a: fixes (do these before any 5b work)

I reviewed commit a555267. Your 65 tests pass, but I ran `fill_job` against small local pages and found the faults below. None of your tests call `fill_job` or the Desk's fill route, which is where most of these hide.

Same rules as before: don't change the answer matching, `resolve_portals.py` or `cover_letter.py`; nothing presses Submit / Apply / Send / Finish; no typing into live forms; made-up data and temp databases.

## Serious

1. **The Desk's Greenhouse button loses the run.** `desk.run_fill` passes no flags for Greenhouse (watch on, wait 600) and kills the process after 300s. The engine now waits at the Submit button, so it gets killed, no `fill_runs` row is written and the summary page shows nothing. A filled form should return and be recorded at once, with the tab left open. A run killed or crashed at any other point must still show up, with the boxes done so far.

2. **False `ready_to_submit`.** Each of these returns it now:
   - one page, a required box with no answer, then "Submit application"
   - a page that is only "Something went wrong / Error 500"
   - "Next" that leads to such a page

   It should mean: I can see the review or final page, and no required box is blank. Otherwise `needs_you` or `stuck`, with the screenshot.

3. **Location questions.** The Greenhouse hook treats any label or field containing "location" as the city picker. "Are you open to relocation?" (a Yes/No drop-down) gets the city typed into `#candidate-location`, is recorded as filled, and stays unanswered. Only the real city picker is the city picker.

4. **Invented answer.** With no city in the profile, the hook types "London". Never invent a value: leave it blank and list it.

5. **Wrong file uploaded.** Every file box without "cover" in its label gets the CV, including "Academic transcript" and "Passport or visa copy". (The older shared engine did this too, but Greenhouse didn't.) Upload the CV only to a box that asks for a CV or resume; list the rest for me.

6. **Searchable drop-down regression.** Answer "Female", options "Man / Woman / Decline to self-identify". The old `gh_fill_one` selects "Woman"; the new code leaves it blank. Build the test drop-down the way the old code expects the real one to behave: after a choice, the text shows in a separate element and the input is empty. Run old and new on the same page.

## Also

7. **The record must match the page.** A box that throws the value away is recorded as filled with the intended value. A chosen drop-down is recorded as an empty string. Anything filled by a platform hook is tagged "stored", even when it was a guess or a past answer.
8. **Crashes.** If "Next" is covered by an overlay, `fill_job` raises. It should return `error` with a reason and screenshot, and record the run.
9. **"Apply now" gets clicked.** `greenhouse.start` clicks it on a form with no `#first_name`. If the page already has form boxes, click nothing. (The old code had this too.)
10. **Required cover letter box.** If the form marks it required, it counts as required even when `cover_need` says "none".
11. **CV problems are swallowed.** If the tailored CV can't be built, say so in the result.
12. **Remove the `/tmp/chromium --no-sandbox` fallback** from `fill_job`. That is for your sandbox, not for my machine.
13. From the original spec: show a test where a letter is approved or changed after its page has been passed, and a re-run puts the new one in.

## Proof

For each item, a test that goes through `fill_job` (and for item 1, the Desk route) and fails on a555267. Show the real output of the whole test run, and say what you could not test. If you think any item is wrong, say so with evidence instead of working around it.

Then stop. 5b comes after I've reviewed this.
