# Form fillers: what each one does (25 Nov)

**The rule for every filler:** it fills the form, then stops. It **never presses Submit / Apply / Send**. You check the form and press that button yourself.

## How to use it
- Read the questions:
  - `apply.py extract` uses each site's public question list where one exists.
  - `apply.py extract --browser` reads page 1 of public forms in the apply Chrome. It types nothing.
- Write your answers:
  - `apply.py todo` lists the questions, `apply.py import` saves your answers. This works the same as for Greenhouse.
  - Questions on sites that need an account are recorded during your first fill. Run `todo` again after that.
- Fill a form:
  - `apply.py fill SITE:JOB_ID`, or the "Open form and fill" button in the Apply Desk.
  - The apply Chrome must be open first (`open_chrome_apply.command`).
  - The filler prints lines like Greenhouse does: `ok` = filled, `-` = left for you, `?` = check this choice, `!` = could not fill it.
- Pages whose only button is Submit or Send (Oleeo uses "SUBMIT" on every page): the filler waits. Press the button yourself, and it fills the next page.
- Robot checks ("I'm not a robot") and email codes: the filler waits up to 10 minutes while you do them in the apply Chrome.
- If it stopped on a page with a required question it could not answer: answer it, press Next yourself, then run `fill ... --continue`.
- `--test` uses the fake person in applicant.test.json. It never signs in and never presses Next.

## Accounts (what you do once per employer site)
Passwords live only in the macOS Keychain (search "job-apply" in the Keychain Access app). They are never written to a file or a log.
- **If you already have an account:** run `python keychain.py set workday barclays`. Use the platform and the tenant name the filler printed. You type the password and it is hidden.
- **If you have no account:** run `apply.py fill KEY --create-account` once. The filler does this:
  - makes a strong password and saves it in the Keychain first;
  - fills your email and the password boxes;
  - ticks the "I agree" box needed to create the account;
  - presses Create Account.

  If the site emails a code or a link, enter it in the apply Chrome; the filler waits.
- **Without either:** the filler stops at the sign-in page and waits for you to sign in by hand.
- `python keychain.py list` shows which sites have a saved password. It shows names only, never the passwords.

## Optional new keys in applicant.json
These are used when a form asks for them; otherwise the box is left for you:
`address_line1, address_line2, postcode, county, nationality, current_employer, current_title, date_of_birth, secondary_school, phone_type, gender, ethnicity, disability`.

## Per platform
| Platform | Questions read from | Tested by Claude (fake person, nothing sent) | Untested / what you do once |
|---|---|---|---|
| Greenhouse | public API | yes (QRT, Qube) | nothing |
| Ashby | public API | yes, Lottie: name, email, LinkedIn, CV, Yes/No buttons; stopped at "Submit Application" | nothing |
| Lever | apply page | yes, Anomaly: 6 of 9 filled | the location suggestion may need a click |
| Workable | public API (apply.workable.com links) | reader yes (35 read); filler not run | jobs.workable.com "view" listings often send you to another site: use the employer's link |
| SmartRecruiters | job open or closed via API; questions in the browser | yes, page 1 (names, emails, CV, phone); found "Next" | page 2 (screening questions) untested |
| Pinpoint | browser | yes, Dixon Wilson: contact, address, university | dates of birth / dates attended come from applicant.json only |
| Teamtailor | browser | see FILLERS test notes in HANDOVER_fillers.md | |
| Workday | job open or closed + end date via API; questions while filling | Apply, then Apply Manually, then Sign in with email, then stopped (BDO) | **account per employer.** Everything after sign-in is untested: first real run will show what to fix |
| Oracle / Taleo | browser | JPMC: Apply Now, then email filled, then stopped | after Next, Oracle emails a code: type it, the filler waits |
| iCIMS | browser | Aon: Apply, then email page filled | account / profile |
| SuccessFactors | browser | MHA: "Apply now »", then stopped at sign-in | account per employer |
| Oleeo (tal.net) | browser | RSM: eligibility page read | account per employer; press its "SUBMIT" on each page yourself |
| Civil Service Jobs | browser | robot check came first | account; tick the robot check yourself |
| NHS Jobs | browser | Apply for this job, then stopped at sign-in | NHS Jobs account |
| Milkround easy apply | browser | "Access Denied" in a fresh Chrome | Milkround account; needs a UK connection |
| JobTrain (NHS Scotland), Jobs Go Public, Eightfold (British Council), Trac, Eploy, iTrent, EPSO, UN Inspira | browser | see HANDOVER_fillers.md | account on each |
