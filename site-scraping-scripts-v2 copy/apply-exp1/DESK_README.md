# Apply Desk

One page to work through the good jobs and apply. Nothing on it ever presses Submit.

**Start:** double-click `Apply Desk.command` (in this folder). It opens http://127.0.0.1:7513. Close the Terminal window to stop it.
Or: `venv-mac/bin/python site-scraping-scripts/apply/desk.py`

| Page | What it does |
| --- | --- |
| Queue (`/`) | Open, non-duplicate Strong jobs (tick "include Possible" for more). Soonest deadline first, unknown deadlines last, then score. Filters: status, platform, drafted, search. 50 per page. Passed deadlines hidden unless ticked. |
| Job (`/job?key=site:job_id`) | Advert, why it scored, tailored CV (preview + Download PDF), cover letter, form questions with answers, status + notes, "Open form and fill". |
| Tracker (`/tracker`) | Counts per status, applied this week / in total, upcoming deadlines (to do + ready), applied list. |

**Buttons**
- *Refresh job list*: re-reads scores, lifecycle and every source database (about 30 seconds, runs in the background; also done on every start).
- *Reload drafts*: reads `drafts/*.json` again. A draft you have edited here is never overwritten.
- *Open form and fill*: Greenhouse jobs whose questions have been read run `apply.py fill` (needs the apply Chrome: double-click `open_chrome_apply.command`). Other jobs: the link opens in that same Chrome and you fill it yourself.
- *Save answers*: written answers are saved for this company only. Choice answers too, unless you tick "use for all companies". They go into `apply.sqlite`, so `apply.py fill` uses them.
- *Download PDF*: one-page CV made from `me/cv.json` by rules only (no new text): the best-matching wording for each bullet, the summary drafted for the job (or your best-matching summary), Projects re-ordered only where cv.json says `"reorder": true`. Font shrinks to fit one page; if still too long, the least relevant bullets are dropped. PDFs go to `cv_out/`.

**Files**
- `desk.py` the server. `cv_render.py` the CV maker (also: `cv_render.py SITE:JOB_ID` from the command line).
- `desk.sqlite` your statuses, notes and drafts (Claude's and your edits). The job list in it is rebuilt; your data is not.
- `cv_out/` CV HTML + PDF per job (small, safe to delete).

Not done: the tailored CV and cover letter are not uploaded by `apply.py fill` (it uploads the files named in `applicant.json`). Upload the PDF yourself, or point `cv_file` at it.
