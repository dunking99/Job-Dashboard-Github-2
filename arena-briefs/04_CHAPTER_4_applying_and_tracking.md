# CHAPTER 4: APPLYING AND TRACKING (paste after the START HERE file)

> **THE ONE RULE, restated for this chapter: you are NOT building an application. You are building INDIVIDUAL, STAND-ALONE, LABELLED PIECES, one per reply, each one file that runs alone with `--demo` and `--selftest`. No main app, no navigation, no "auto-apply product", no framework, no shared base code, no tying pieces together. I connect them later with another tool.**

## 1. What Chapter 4 is

After I have shortlisted a job and approved a tailored CV and letter (Chapter 3), this chapter helps me **apply faster and keep track**:

1. **Pre-fill the application form** (the boring boxes) and **stop before Submit**. I review, solve anything that needs a human, and press Submit myself.
2. **Log every application** and **track its status** (applied, tests, interviews, offer, rejection), with deadlines and reminders.

**It is NOT a robot that applies for me.** The rules below are strict.

### THE APPLYING RULES (apply to every piece in this chapter)
1. **Never submit.** No piece clicks a final Submit / Send application / Apply now button. A piece may fill boxes and upload files, then it **stops and waits for me**.
2. **No evasion.** No CAPTCHA solving, no bot-detection evasion, no disguised browser, no proxies, no changed fingerprints, no hidden or headless tricks to avoid being noticed. The browser is **visible** and behaves like an ordinary browser being used by one person on one page. If a CAPTCHA, a verification page, a login, a one-time code or an access-denied page appears, the piece **stops and tells me**; I deal with it.
3. **No passwords.** Never type, store or ask for a password or a one-time code. If a login is needed, I log in myself in the open window.
4. **No guessing.** A field the piece cannot map to my profile **with high confidence** is left **empty and reported**; it is never filled with a plausible guess.
5. **Sensitive answers are mine.** Right to work, visa/sponsorship, criminal convictions, disability or health, diversity monitoring (gender, ethnicity, sexuality, religion, age, background), nationality, salary expectation, declarations and consent boxes ("I confirm that...", "I agree to the privacy policy") are **never filled automatically unless I have explicitly stored that exact answer and marked it `auto`**; the default for all of them is `ask`.
6. **One page at a time.** One URL per run, one job at a time, normal human-scale speed. **No loops over many jobs. No bulk applying.**
7. **Be honest about the website's rules.** Some sites forbid automation in their terms. Each prefill run prints a one-line reminder, and the piece refuses sites on a list I keep (`do_not_automate.txt`).
8. **Everything it did is reported:** what it filled, what it skipped and why, what needs me.

If you cannot satisfy these rules for a piece, say so and stop. Do not "make it work" by loosening them.

### Ground rules for every Chapter 4 piece
- Each piece **works alone on fake demo data** (`Alex Example`, `alex@example.invalid`). **Never use or ask for my real details.** Real details are loaded at runtime from a file I point to.
- A piece **must not import another piece**; duplicated small helpers are fine and noted in a comment. (THE ONE RULE again: no shared base code.) Interface pages use clearly marked **stand-in** functions where they would need other pieces.
- `playwright` is the only extra library, **only in piece 4.4**; give the install lines (`pip install playwright`, `playwright install chromium`). Tests that need a browser must say `SKIPPED (browser not installed)` clearly and **never print SELFTEST PASSED for skipped tests**.
- **No live job websites in tests or demos.** Demos use **local fake HTML forms** served from a local folder or a local server.

### Pieces in this chapter

| ID | File | One-line job |
|---|---|---|
| 4.1 | `apply_profile.py` | My form-filling answers, each marked auto / ask / never |
| 4.2 | `scan_form_html.py` | Read an application form's HTML and list its fields |
| 4.3 | `field_mapper.py` | Match form fields to my profile, only when sure |
| 4.4 | `prefill_runner.py` | Open one form in a visible browser, fill it, stop before Submit |
| 4.5 | `readiness_check.py` | Check I am ready to apply to a job |
| 4.6 | `applications_store.py` | Log applications and their status history |
| 4.7 | `page_pipeline.py` | Page showing my applications by stage |
| 4.8 | `page_deadlines.py` | Page showing deadlines and next steps |
| 4.9 | `make_ics.py` | Make a calendar file from deadlines and next steps |
| 4.10 | `follow_up_drafts.py` | Draft chase and thank-you emails (never sent) |
| 4.11 | `page_stats.py` | Page showing how my applications are going |

Build in this order, one per reply.

---

## 2. THE PIECES IN DETAIL

### PIECE 4.1 - `apply_profile.py` (requirement: my stored answers for forms)

**Streamlit page plus pure functions. Stand-alone.** Reads/writes `apply_profile.json` (`--demo` uses fake data and `apply_profile_demo.json`).

**Format:** every entry is `{"key": "email", "label": "Email", "value": "alex@example.invalid", "policy": "auto"|"ask"|"never", "note": ""}`.

**Keys to include (and groups on the page):**
- **Identity and contact:** `first_name`, `last_name`, `full_name`, `preferred_name`, `email`, `phone`, `phone_country_code`, `town_city`, `postcode`, `country`, `linkedin_url`, `personal_website`, `github_url` (all default `auto` when filled, `ask` when empty).
- **Education:** `university`, `degree`, `degree_subject`, `grade_expected`, `graduation_month_year`, `a_levels_summary` (default `ask`: free text), `ucas_points`.
- **Work and availability:** `earliest_start_date` (`ask` by default), `notice_period` (`ask`), `willing_to_relocate`, `preferred_locations`.
- **Documents:** `cv_path`, `cover_letter_path` (set per application, not stored here: the page shows them as "chosen per job").
- **Common answers:** `how_did_you_hear` (default text "Job board" with policy `ask`), `current_employer`, `current_job_title`.
- **Sensitive group (default policy `ask`, never silently `auto`):** `right_to_work_uk`, `requires_sponsorship`, `criminal_convictions`, `disability`, `gender`, `ethnicity`, `sexual_orientation`, `religion`, `age_or_dob`, `nationality`, `salary_expectation`. For each, the page shows a warning: "Setting this to auto means the tool will tick/answer this for you. You are legally responsible for the answer." To set `auto` the page requires ticking a confirmation box per field.
- **Consent group:** policy is fixed to `never` (the page does not allow `auto`): privacy policy agreement, marketing consent, terms and conditions, "I confirm the above is true".

**Rules:** the file is **never** written anywhere except next to the script; validation (email shape, phone digits, postcode shape, month-year); an expander "What auto / ask / never mean"; Download/Upload; **never display passwords or ask for them** (there is no password field).

**Pure functions:** `load_apply_profile`, `validate_apply_profile(d) -> list[str]`, `save_apply_profile` (atomic), `lookup(d, key) -> (value, policy)`.

**Selftest:** at least 12 asserts: validation, consent keys cannot be `auto`, sensitive keys default to `ask`, atomic save, lookup of a missing key returns `ask`.

---

### PIECE 4.2 - `scan_form_html.py` (requirement: list the fields of an application form)

**Purpose.** `scan_form(html: str) -> list[dict]`. **Pure parsing of HTML text, no browser, no network.** Each field descriptor: `{"id", "name", "type" ("text","email","tel","textarea","select","radio","checkbox","file","date","number","hidden","password"), "label", "placeholder", "aria_label", "required": bool, "options": [text, ...], "group_label" (for radios/checkboxes: the question text), "section", "autocomplete", "position": int}`.

**Rules:**
- Find labels in this order: `<label for=id>`, a wrapping `<label>`, `aria-labelledby`, `aria-label`, `placeholder`, the nearest preceding text element in the same container (limit to 120 characters), otherwise `_unknown_`.
- For radio and checkbox groups (same `name`), return **one descriptor per group** with `options`, and the group's question text as `group_label`.
- `required`: the `required` attribute, `aria-required="true"`, or an asterisk in the label.
- **Ignore:** `hidden` inputs (but list them in a separate `ignored` count), buttons, honeypot fields (inputs hidden by `display:none`, `aria-hidden`, positioned off-screen via inline style, or with names like `website_url2`, `bot_field`, `honeypot`) and **never** report them as fillable; add them to `honeypots`.
- Identify password inputs and one-time-code inputs and mark `type: "password"` or `"otp"`: they are **never** filled.
- Detect **blockers** on the page: text or elements that look like a CAPTCHA (`g-recaptcha`, `h-captcha`, `cf-turnstile`, `captcha` in an id/class/iframe src), a login form, or a verification page. Return them in `blockers` (list of strings). `scan_form` returns a dict `{"fields": [...], "blockers": [...], "honeypots": N, "ignored": N, "platform_hint": "greenhouse"|"lever"|"ashby"|"unknown"}`; the hint is guessed from markers (Greenhouse: `id="application_form"`, `greenhouse` in script/link; Lever: `lever-application`/`application-form` with `postings`; Ashby: `ashby` in script/data attributes), **and is only a hint**.
- Allowed library: `beautifulsoup4`.

**Demo:** four fake local HTML forms (Greenhouse-like, Lever-like, Ashby-like, a messy generic one with a honeypot and a CAPTCHA div). **Selftest:** at least 16 asserts: every label method, radio groups, required detection, honeypot ignored, CAPTCHA detected, password not fillable, option lists, platform hints.

---

### PIECE 4.3 - `field_mapper.py` (requirement: map form fields to my profile, only when sure)

**Purpose.** `map_fields(fields, profile, min_confidence=0.85) -> list[dict]` producing a **plan** (no browser): for each field `{"field": descriptor, "profile_key", "value", "confidence", "action": "fill"|"ask"|"skip", "reason"}`.

**Rules:**
- Matching works on the **normalised label text** (lowercase, punctuation removed, plus `name`, `id`, `autocomplete`, `placeholder`) using a **synonym table at the top of the file**: for example `first_name` = `first name`, `given name`, `forename`; `email` = `email`, `e-mail`, `email address`; `phone` = `phone`, `mobile`, `telephone`, `contact number`; `linkedin_url` = `linkedin`, `linkedin profile`; and so on for every key in 4.1. A field with `autocomplete="given-name"`, `"family-name"`, `"email"`, `"tel"` is a **strong** signal (confidence 0.95).
- **Confidence:** exact synonym match on the label 0.95; synonym inside a longer label 0.85; only a weak signal (name/id) 0.7; two keys equally plausible: 0.5 and `ask`. `full_name` vs `first_name`: choose by the label exactly; if the form has both, never use `full_name`.
- **Actions:** `fill` only if the confidence is at least `min_confidence` **and** the profile policy is `auto` **and** the value is non-empty. Policy `ask` or `never`, an empty value, a low confidence, a password/otp/file-without-a-path field: `ask` or `skip` with a plain reason.
- **Selects, radios, checkboxes:** the profile value must match **exactly one option** after normalising (case, punctuation, common equivalents such as `Yes`/`Y`/`True`, `United Kingdom`/`UK`/`Great Britain`); zero or several matches -> `ask` and list the options in the reason. **Never** pick the nearest option.
- **Dates:** the plan includes the date format needed (read from the placeholder or type); if unsure -> `ask`.
- **File inputs:** map `cv_path` for fields labelled CV, resume, curriculum vitae; `cover_letter_path` for cover letter / covering letter; anything else (`transcript`, `portfolio`) -> `ask`.
- **Free text questions** (textareas whose label is a question) are **always `ask`** here: they belong to Chapter 3's answer drafts.
- **Consent and declaration checkboxes: always `ask`, never `fill`.**
- **Sensitive keys** (right to work, diversity, etc.): `fill` only when the profile marks them `auto`; otherwise `ask`.
- Output also includes a summary: counts of `fill`, `ask`, `skip`, and a list of required fields that remain unfilled.

**Selftest:** at least 24 asserts, including **false-positive tests** (a field labelled "Referral name" must not be mapped to `full_name`; "Current employer's phone" must not be `phone`) and the option-matching rules.

---

### PIECE 4.4 - `prefill_runner.py` (requirement: open one form, fill it, stop before Submit)

**This is the only piece that drives a browser. Read THE APPLYING RULES again before writing it.**

**Command:** `python prefill_runner.py --url <application page> --job-id <label> --cv <path> [--cover <path>]` and `python prefill_runner.py --demo`.

**Behaviour:**
1. Print the reminder: "Some websites forbid automation in their terms. You are responsible for using this on pages where it is allowed. Nothing will be submitted." Refuse if the site's host is in `do_not_automate.txt` (a plain text file of hosts, one per line, created empty if missing).
2. Launch Chromium with Playwright **visible** (`headless=False`), a normal window, default settings. **No stealth plugins, no user-agent changes, no extra flags to hide automation.**
3. Open the URL. Wait for the page. If the page has blockers (use a **copy** of the scanning logic from 4.2 and of the mapping logic from 4.3, noted in comments): print them, **do nothing else**, leave the browser open and tell me to handle it myself.
4. Scan the form (including embedded **iframes**, because some forms are embedded), map fields, then fill: text and textarea values only with `fill` actions; selects by the exact option; radios/checkboxes only where the plan says `fill`; file uploads from the given paths (check that the files exist first; a missing file is reported and nothing is uploaded).
5. Move at a normal human-scale pace: a short wait (0.2 to 0.6 seconds) after each field so the page can react. This is not evasion; it is so dynamic forms can validate.
6. **After filling, highlight** (with an injected CSS style, no layout changes): filled fields in light green, required fields still empty in light red, fields needing me in light amber. Scroll to the first red/amber field.
7. **Never click** any button whose text, value or type matches submit, apply, send, finish, confirm, complete, next-if-final, or anything that submits. **Never click "Next"** on multi-step forms either: stop at the first step and say so.
8. Print and save a **report** to `prefill_reports/<job-id>_<timestamp>.json`: the URL, the platform hint, a list of `{label, action, reason}` (for sensitive and personal fields, **do not save the values, only the keys**), counts, and "NOT SUBMITTED".
9. Keep the browser open until I press Enter in the terminal (or close the window). Then exit. **Never close or submit on my behalf.**

**Demo (no internet needed):** serves three fake local forms with a tiny local HTTP server, opens each in turn when I press Enter, and prints the report. **Selftest:** pure parts always run (report writing, do-not-automate check, button-text blocklist `is_submit_like(text)` with at least 15 asserts including tricky ones such as "Save and continue", "Submit application", "Apply with LinkedIn", "Attach CV", "Add another"). The **browser tests** (fill a fake form, confirm no submit event fired, confirm password fields untouched, honeypot untouched, CAPTCHA page stops everything) run only if Playwright and Chromium are installed; otherwise print `SKIPPED (browser not installed)` for them and **do not print SELFTEST PASSED**: print `PURE TESTS PASSED, BROWSER TESTS SKIPPED`.

**Not allowed:** multiple URLs, loops, cookies/session import from my real browser, login automation, anything that waits for and clicks through CAPTCHAs, screenshots of the form containing my data saved anywhere (the report holds keys only).

---

### PIECE 4.5 - `readiness_check.py` (requirement: am I ready to apply?)

**Purpose.** `check_ready(job, shortlist_row, documents, answers, today) -> list[dict]` where each item is `{"item", "status": "ok"|"warn"|"block", "detail"}`. **Pure function.**

**Checks:** deadline known and not passed (block if passed, warn if within 2 days, warn if unknown); job not marked closed (block); an **approved** CV exists for this job and is **not stale** (block if none; warn if stale); an approved cover letter exists if the job asks for one (warn if none); application questions: any `answer_yourself` question still unanswered (warn, listed); the full job description is present (warn if snippet only: tailoring would not have been possible); the apply link is a direct employer link rather than an aggregator redirect (warn); I have not already applied to this job (block with the date) **or to a duplicate of it through another source** (warn; uses `merged_id` and `merged_sources`); the profile has `right_to_work_uk` set (warn if empty: "you will be asked"); the CV/letter files exist on disk.

**Output also:** an overall `ready` boolean (no blocks) and a one-line plain-English summary.

**Selftest:** at least 16 asserts covering every check at its boundaries.

---

### PIECE 4.6 - `applications_store.py` (requirement: log applications and statuses)

**Library file with `--demo`/`--selftest`, in `applications.sqlite`.**

**Tables:** `applications(app_id INTEGER PRIMARY KEY, merged_id TEXT, company TEXT, title TEXT, location TEXT, apply_url TEXT, deadline TEXT, status TEXT, applied_on TEXT, cv_path TEXT, letter_path TEXT, next_step TEXT, next_step_date TEXT, recruiter_note TEXT, notes TEXT, created_on TEXT, updated_on TEXT)`, `status_history(app_id, status, changed_on, note)`, `prefill_events(app_id, ran_on, url, report_path, filled_count, ask_count)`.

**Statuses:** `preparing`, `applied`, `acknowledged`, `online_test`, `video_interview`, `assessment_centre`, `interview`, `offer`, `accepted`, `rejected`, `withdrawn`. **`applied` can only be set by a human action** (`mark_applied(app_id, applied_on)` requires a date I give); **no function sets `applied` automatically** (not even after a prefill): add a comment and a test for this.

**Functions:** `create_from_job(...)` (snapshot of the job so the record survives list rebuilds), `set_status(app_id, status, note, date)` (appends history; refuses invalid transitions such as `offer` straight from `preparing` unless `force=True`), `set_next_step(app_id, text, date)`, `by_status()`, `list_active()`, `stale(days=14)` (applied or acknowledged with no update for N days; **suggests**, never changes anything), `already_applied(conn, merged_id)`, `log_prefill(...)`.

**Selftest:** at least 14 asserts: transitions, history order, `applied` only with a date, stale detection, duplicates, snapshot persistence.

---

### PIECE 4.7 - `page_pipeline.py` (requirement: see my applications by stage)

**Streamlit page. Stand-alone. One page, one requirement. NOT an app: no navigation.**

**Reads and writes** `applications.sqlite` (fake in `--demo`). **Layout:** columns for the groups `Preparing`, `Applied / Acknowledged`, `Tests and interviews`, `Offer`, `Closed (rejected / withdrawn / accepted)`, each a stack of cards (company, title, deadline or next-step date with a days-left badge, last update, a **stale** badge for 14+ days with no update). Each card has a status dropdown and a note box with a Save button; changing status appends history; "Mark applied" asks for the date (default today, editable) and a confirm checkbox. A summary line (counts per column), a text filter, and a toggle to hide closed. Selecting a card shows its history, notes and files.

**Selftest:** the grouping and badge functions (`group_for(status)`, `days_left`, `is_stale`) with at least 10 asserts.

---

### PIECE 4.8 - `page_deadlines.py` (requirement: never miss a deadline or next step)

**Streamlit page. Stand-alone.** Reads `shortlist.sqlite` (jobs I want to apply to) and `applications.sqlite`.

**Behaviour:** one list sorted by date: **application deadlines** for shortlisted jobs I have not applied to (with the `readiness` summary if present), and **next steps** for applications (test dates, interview dates). Sections: Overdue (red), Today, This week, This month, Later, No date. Each row: type icon, company, title, date, days left, what to do next. A column **"Apply by"** showing the day I should aim to start (deadline minus a lead time I set, default 3 days). A top banner when something is due within 48 hours. Filters by type. **Rolling-deadline** jobs (`closing_date` empty) show in "No date" with the note "may close early; apply soon" if first seen more than 14 days ago.

**Selftest:** `bucket(date, today)` and `apply_by(deadline, lead)` with at least 12 asserts (today, tomorrow, leap day, past, empty).

---

### PIECE 4.9 - `make_ics.py` (requirement: put deadlines in my calendar)

**Purpose.** `build_ics(events) -> str` and a command line that writes `deadlines.ics` from `applications.sqlite` and `shortlist.sqlite`.

**Rules:** valid iCalendar (RFC 5545): `BEGIN:VCALENDAR`, `VERSION:2.0`, a `PRODID`, `CALSCALE:GREGORIAN`; each event with a stable `UID` (so re-importing does not duplicate: `<app or merged id>-<type>@jobfinder.invalid`), `DTSTAMP`, `SUMMARY`, `DESCRIPTION` (company, title, link, note), all-day events for deadlines (`DTSTART;VALUE=DATE`), timed events when a time is given (floating local time, noted), a `VALARM` reminder 2 days before for deadlines and 1 hour before for timed events; **lines folded at 75 octets**; commas, semicolons, backslashes and newlines escaped. Never overwrite an existing file unless `--overwrite`.

**Selftest:** at least 12 asserts: escaping, folding (a long line), UID stability, all-day vs timed, alarm present, empty list produces a valid empty calendar.

---

### PIECE 4.10 - `follow_up_drafts.py` (requirement: draft chase and thank-you messages, never send them)

**Purpose.** `draft_message(kind, application, personal, today, generate=None) -> dict` with `kind` in `chase_application`, `thank_you_interview`, `chase_after_interview`, `accept_offer`, `decline_offer`, `withdraw`, `ask_for_feedback`, `request_adjustment` (a short factual message asking for an adjustment, with a placeholder for what I need: **never states any health information**).

**Rules:** built from **templates written in the file** (plain, polite, British, short); the model (`generate`) is optional and only used to lightly reword a template, never to add facts; a draft only mentions what is in the application record (company, role, date applied, interview date); placeholders in square brackets for anything unknown (`[interviewer name]`), **never invented names**; timing rules: a chase is only offered 10 or more working days after `applied_on` (state how the working days are counted) and a thank-you within 2 days of the interview date; the output carries the label `DRAFT: never sent automatically` and a list of placeholders still to fill. **No email or messaging code of any kind**: no SMTP, no API, no clipboard automation.

**Selftest:** at least 12 asserts: working-day counting across a weekend, UK bank holidays given in a list at the top of the file, placeholders when unknown, no invented names, the label present.

---

### PIECE 4.11 - `page_stats.py` (requirement: see how it is going)

**Streamlit page. Stand-alone. Reads `applications.sqlite`.**

**Shows:** the funnel (applied -> acknowledged -> test -> interview -> offer) as counts and percentages; **response rate** (any status beyond `applied`) by month applied; **average days to first response**; applications by **source** (the board or ATS the job came from, if stored; else `unknown`) and by sector tag (if stored); applications per week; a list of applications **with no response for 21+ days**; a plain-English summary box with only facts computed from the data ("12 applications, 5 responses, 3 interviews"). **No predictions, no advice, no invented numbers.** With fewer than 5 applications, a note says the percentages are not meaningful.

**Selftest:** the calculations as pure functions with at least 12 asserts (empty data, one application, ties, division by zero).

---

## 3. FINISHING CHECKLIST FOR EVERY CHAPTER 4 REPLY (read before sending each reply)

- [ ] **One piece only**, in one file (two at most), with the header block naming the piece ID and requirement?
- [ ] Runs alone with `--demo` and `--selftest`, on fake data and **local fake forms only**?
- [ ] No app: no menu, no navigation, no framework, **no imports of other pieces**, no shared base code, no "auto-apply product", no tying together?
- [ ] **Never submits, never clicks Next/Submit/Apply, never solves or evades a CAPTCHA, never touches passwords, never fills sensitive or consent fields unless I explicitly stored them as `auto` (consent never)?**
- [ ] No guessing: unmapped or ambiguous fields left empty and reported?
- [ ] Browser tests that were skipped are reported as skipped, not passed?
- [ ] Unknown values `_unknown_`, dates ISO, no secrets, no real personal data?
- [ ] "What I should see", "Assumptions", "Suggestions (not built)", "Integration notes" present?
- [ ] Stopped at the end and waited for "next"?

**One more time: INDIVIDUAL PIECES, ONE FILE THAT RUNS ALONE, LABELLED WITH ITS REQUIREMENT. NOT AN APP. NO TYING TOGETHER.**

Start with **Piece 4.1** when I say "start".
