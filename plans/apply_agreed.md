# Apply: what we have agreed (started 10 Dec)

## When you click Apply
1. It opens the right form itself, even if the job board links elsewhere.
2. It checks first: a closed or already-applied job is said so, with no form filling. (Closed jobs marked closed: proposed, not confirmed.)
3. It fills every box it knows, including dropdowns, tick boxes and CV upload.
4. Everything it can't answer is shown together in one list.
5. Before you press Submit, an "at a glance" page: a copy of the questions and text it filled, plus what it guessed and left blank.

## Answers and your information
6. A new question answered once is remembered.
7. The same question worded differently is recognised. (Proposed method, not confirmed: ask "same as this one?" and remember; no AI at first; store facts, not Yes/No, because wordings can need opposite answers.)
8. Employer-specific answers ("Why us?") are never reused without you seeing them. Important: never send another company's answer.
9. One "About me" page to view and edit everything: details, gender, sexuality, parents' university history, and much more. The CV lab could live here later.
10. Never guesses on legal or sensitive questions: uses what you stored, or asks.

## During the filling
11. Two ways to run: watch it fill, or run in the background. Submitting is chosen by button (see 17), not a switch.
12. Signs in with saved passwords; asks before creating an account.
13. Pauses at robot checks and email codes; you do them. Reading codes from email: future project.
14. Restart without retyping (accepted without much view).
15. Fills what it can on unknown forms; you can link a new wording to a known one (e.g. ethnicity) so it knows next time.

## Faults found in today's code (10 Dec, tested with made-up inputs, not fixed)
- `apply.best_option`: "Female" picks "Male"; "Not sure" / "Not applicable" pick "No"; "No" can pick "No, but I will in future".
- `apply.profile_key`: UK, US and EU visa questions use one stored answer; US work authorisation uses the UK one; "mobile app development" gets the phone number.

## Decided 10 Dec
- Auto-submit IS in version 1, as its own button. Alex won't use it until satisfied with what the filler does. This replaces the "never press Submit" rule once built (not before).
16. The submitting button still stops and waits if anything is blank, guessed or a declaration.
17. Two buttons: one fills and stops at Submit (you press it); one fills and submits. No switch to leave on.
18. A box you correct is noticed, and it asks whether to remember it.
19. Why each answer was chosen: one short tag only (stored / past / guess). No paragraphs.
20. An exact dated copy of what was sent is kept.

## Button names (agreed 10 Dec)
- **Auto-Fill** (fills, stops at Submit), **Auto-Send** (fills and submits), tick box **Watch** (unticked = background; calls you when needed).

## Where it lives and after (agreed 10 Dec)
21. Both buttons on every job, in every list.
22. Several jobs can be selected and run one after another.
23/24. Applied jobs leave the to-apply list and move to an applications list (date, employer, deadline, status). Never removed from the dashboard.
25. Warns before a second application to the same employer.

## CVs, writing, batches (answered 10 Dec)
26. Standard CV attached; swappable per job.
27. AI in the dashboard drafts the cover letter, the filler pastes it in. Alex: a form's AI objections are not to affect drafting. (Rule 16 still holds: declarations are not ticked for him.)
28. Cover letter required: fill everything, stop before submit, show the letter with two buttons: approve (submit) or modify. After changes, go back to that page, replace it, refill any pages lost, submit.
29. A stuck job in a batch doesn't hold up the rest; stuck ones handled together after.
30. No concern about details being in the GitHub repo (Alex: it is private). Passwords stay in the Keychain regardless.

## Confirmed 10 Dec
- Closed jobs move to a hidden archive of closed/past jobs, still viewable in the dashboard.
- Reworded questions: asks "same as this one?" and remembers (no AI), AND manual linking stays as a failsafe.
- Cover letter first: asked "how would it know?"; answered, awaiting yes/no.
- Cover letter detection (Alex's addition): also read the job description, sorting the sentence into needed / optional / not wanted. No mention does not mean none is needed. Sources: form question list, description, the form itself.

## Cover letter: two-layer check (10 Dec)
Form required -> needed. Optional box + description asks -> needed. Optional box + description optional/silent/not wanted -> optional. No box -> none attached (say so if the description asked). Form not readable yet + description asks -> draft, confirm at the form.
- Still open: what to do when optional; whether a needed letter is shown before filling.
- Optional letter: ask Alex, yes or no, case by case. (Proposed, not confirmed: in a batch, ask them all together at the start.)
- DECIDED: needed letters are written AFTER the whole form is filled (full context), then shown for approve / modify (item 28). Replaces the "letter first" proposal. Accepted cost on multi-page forms: may need to go back and refill.
