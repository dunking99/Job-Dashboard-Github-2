# Project vision: what "100% done" means (draft, 11 Nov 2026)

Built from Alex's answers to rounds 1-5 of the brainstorm. Draft: rounds 6+ will add to it.

## Finds
- Graduate schemes, internships / placements, junior / entry-level roles.
- Fields: finance, consulting / professional services, politics / public policy.
- Location: **Greater London only** (boroughs and London postcodes; commuter towns out). Remote jobs are included but marked "Remote".
- Politics / policy sources are built **after** the finance side works (data is almost empty there today).

## Stays current
- Refresh about **twice a week**, not daily (daily would surface few new jobs per site and risk getting blocked).
- **Per-site control:** each site is Auto / Manual (button) / Off, with its **own schedule**.
- Runs on Alex's own laptop/PC only. It can't run while the machine is off, so on opening it catches up on anything overdue.
- Tracks open / closed jobs and deadlines. Closed jobs are not shown by default.

## Shows
- Local web page on his own machine (like the finder page).
- Alerts **and** an app view with "new since last visit".
- Fit score 0-100 driven by: field match, CV vs requirements, deadline urgency (not employer reputation).
- Trade-off: balanced. Fewer misses early on, tighter filtering later.

## Acts
- **Tailoring:** a script writes a tailored CV and cover letter. At first Alex gives feedback to refine it; long term it is automatic.
- **Applying:** pre-fills forms. Alex presses Submit at first; auto-submit only for simple forms once trusted.
- Never touches passwords.

## Tracks
- Status pipeline: saved, applied, interview, offer / reject.
- Deadline calendar (.ics), follow-up reminders and draft emails, stats.

## Users
- Just Alex.

## Build order
1. Filter + shortlist + score (first).
2. Then finish finding and the twice-weekly refresh with per-site control.
3. Politics / policy sources.
4. Tailoring and applying.

## Sources (round 6)
- **Keep all current sites, filter later** (nothing dropped, including eFinancialCareers, LinkedIn, Indeed).
- Core of the list: **graduate boards** (TARGETjobs, Bright Network, Prospects, Milkround).
- Add **many more sources (20+)** over time.
- A job stays visible **until it closes** (no fixed age cut-off).

## Scoring detail (round 7)
- Only automatic NO: **unpaid** jobs. (Experience required, agencies and a salary minimum are not dealbreakers.)
- Salary: **show it, don't score on it** (only ~34% of jobs list one).
- CV fit: **hard checks + skills match** (degree class, subject, right to work, plus job text vs his skills).
- Every score shows **short reasons** (e.g. "Finance, graduate, closes in 5 days").

## "Done" tests and scale (round 8)
- It works when **all three** hold: the top 20 all look relevant; alerts arrive on time; the tailored CV needs few edits.
- Shortlist length: **100+** at a time.
- Volume: **15+ applications per week** (so tailoring and form pre-fill need to be fast).
- Timing: **no deadline**; build it right.

## Screens (round 10)
- Pages: Jobs list + detail, Shortlist, Pipeline, Sites control (per-site Auto / Manual / Off, last run, health), Profile / CV, Calendar, Stats, New since last visit (its own page).
- Jobs list layout: **switchable** between compact rows and cards.
- Acting on a job: **one-click buttons and keyboard shortcuts** (shortlist / hide).

## Screen detail (round 11)
- Home: **dashboard summary** (counts, deadlines this week, pipeline).
- Jobs list filters: field / sector, level / type, site, deadline / closing soon.
- Filters: the app **remembers the last ones** (no named views).
- Job detail: score + reasons at the top, full readable description, apply / tailor buttons, other listings of the same job (duplicates across sites).

## CV and profile (round 13)
- One **master CV**, tailored per job (no separate per-field bases).
- Master profile holds: education + grades, experience + achievements, skills + interests, reusable answers.
- Output: Word (.docx) **and** PDF.

## Truth rule and writing (round 14)
- **Allowed stretch:** reword real experience for the job; reorder / trim; use the job's own keywords where they truthfully apply. Every stretch is **highlighted in the draft** for Alex to clear.
- **Not built (Claude's limit, 11 Nov):** the tool never claims a skill or qualification that is not in the profile. Alex asked for it twice; Claude declined (false statements to employers; they verify). Instead:
  - Job wants a skill not in the profile: ask "Do you have this?". One click adds it to the profile (then it is a true claim everywhere).
  - If not: flagged as a **gap**, with the closest real experience suggested.
- Cover letter tone: a mix. Learn from Alex's writing samples, formal and standard by default, tone set per field (finance formal, policy more discursive).
- Application-form questions: draft from the reusable-answers bank, adapted to the firm.

## Build plan (short version; the detailed one is `BUILD_PLAN.md`)
Each step is small and shown to Alex before the next. Nothing starts without his go-ahead.

**Phase 0: tidy (small)**
- Move the Apify token to `.env` and regenerate it.
- Commit the work so far (when Alex says).
- Trim CLAUDE.md and fix its contradictions.

**Phase 1: filter, shortlist, score (first)**
1. One master jobs table: unique jobs + duplicate-group id + UK/London flag + level labels + first/last seen.
2. Finder page reads that table (today it only shows Bright Network). Pick one row design.
3. Job-level field tag (finance / politics / consulting) from title and description, not company sector.
4. Score 0-100 with short reasons: field match + level + deadline first; CV fit is added once the profile exists. Unpaid = auto NO.
5. Shortlist (save / hide) with buttons and keys; remembers last filters.
6. Check against the "done" tests: top 20 look relevant; compare with a manual search on 3 sites.

**Phase 2: stay current**
- Sites control page: Auto / Manual / Off and a schedule per site; catch-up on opening.
- Open / closed tracking and "new since last visit".
- Email alerts.
- Fetch missing descriptions (needed for the detail page and skills match).

**Phase 3: profile and tailoring**
- Master profile (education, experience, skills, reusable answers).
- Gap-flagger ("Do you have this?"), CV and cover letter to Word + PDF, form-answer bank, highlighted stretches.

**Phase 4: applying and tracking**
- Pipeline, calendar (.ics), follow-up drafts, stats, form pre-fill (Alex presses Submit at first).

**Phase 5: more sources**
- Politics / policy sources first, then the rest of the 20+ new sites.

## Open (round 16+)
- "Done" tests that would convince Alex it works.
