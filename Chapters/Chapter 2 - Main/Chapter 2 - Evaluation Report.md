# Chapter 2 - Evaluation Report (Filtering and shortlisting)

Living document. One section is added each time a piece is evaluated. Newest findings go in the piece's own section; the progress table and the leaderboard at the top are kept up to date.

**How pieces are judged.** Not only "does it work now" but also potential: a broken piece with clearly better content can rank first, because once fixed it would be the strongest base. Evidence used: running `--selftest`/`--demo`, reading the code against the brief, and running the same probe inputs through every candidate. Streamlit pages are read, not run in a browser, unless stated.

**Reminder.** A model's own selftest passing only shows the code agrees with its own tests. It is not proof the logic is right.

## Progress

| Piece | File | Candidates | Status | Current #1 |
|---|---|---|---|---|
| 2.1 | salary_parser.py | GLM, Grok, gemma, hunyuan, hunyuan (2.1 only) | first impression | Grok (hunyuan close) |
| 2.2 | criteria_profile.py | GLM, Grok, hunyuan | **evaluated** | Grok |
| 2.3 | classify_job.py | GLM, Grok, hunyuan | **evaluated** | Grok |
| 2.4 | score_job.py | GLM, Grok, hunyuan | **evaluated** | Grok |
| 2.5 | compute_scores.py | GLM, Grok, hunyuan | **evaluated** | Grok |
| 2.6 | shortlist_store.py | GLM, Grok, hunyuan | first impression | tie: Grok / hunyuan |
| 2.7 | page_browse_jobs.py | GLM, Grok, hunyuan | first impression | Grok (page not seen by eye) |
| 2.8 | page_shortlist.py | GLM, Grok, hunyuan | first impression | tie: Grok / hunyuan (page not seen by eye) |
| 2.9 | page_new_since_visit.py | GLM, Grok, hunyuan | first impression | **hunyuan** (only one whose page loads) |
| 2.10 | full_description_queue.py | GLM, Grok, hunyuan | first impression | Grok (GLM close) |
| 2.11 | export_jobs.py | GLM, Grok, hunyuan | first impression | tie: Grok / hunyuan |

---

## Piece 2.2 - criteria_profile.py (page to set my criteria; saves profile.json)

**Ranking: 1. Grok  |  2. hunyuan  |  3. GLM**

### What was checked
- Read all three files in full (Grok 711 lines, GLM 471, hunyuan 365).
- Ran `--selftest` on each: all three pass (Grok 15 asserts, GLM 13, hunyuan 14-17).
- Ran the same 15 test profiles through each `validate_profile`, plus hash and save behaviour.
- Streamlit page not run in a browser.

### Common to all three
- Fixed sector, level and company-type lists, sample profile, the four required functions (`load_profile`, `validate_profile`, `save_profile`, `profile_hash`), atomic save, Download / Upload / Load sample buttons, "What each setting does" expander, banner.
- None uses the deprecated `use_container_width` or `st.components.v1.html`.
- All accept `min_annual_salary = 0` and an empty `target_sectors`.
- **Suspected shared bug (not verified):** after an accepted upload, each calls `st.rerun()` while the uploaded file is still held by the uploader, which may cause a rerun loop. Needs checking in a browser and fixing in whichever file is taken forward.

### Comparison

| | Grok | hunyuan | GLM |
|---|---|---|---|
| Live weights total, Save blocked until 100 | yes | yes | **no** (inside `st.form`, total only updates on submit; breaks the brief's "running total") |
| `save_profile` refuses an invalid profile | yes | yes | **no** (wrote the invalid file) |
| Type strictness | strictest | strict | looser (accepts a number inside a keyword list; accepts empty-string year) |
| Weights 33.4 + 33.3 + 33.3 (= 100) | accepted | rejected (float rounding) | rejected (float rounding) |
| Extra unknown weight key | accepted (lenient) | rejected | rejected |
| Hash includes `graduation_year` | yes | yes | no |
| Hash length | 64 hex | 16 | 16 |
| Where `--demo` writes | next to the script | next to the script | current working folder |
| "What each setting does" text | detailed | short | detailed (best of the three) |
| Selftest | passes | passes | passes |

### Per-candidate notes
- **Grok.** Most careful page. A `nonce` key trick makes loaded/uploaded values appear correctly in the form. Most specific error messages (for example "Location 2 needs a place name"). Tolerates a UTF-8 BOM, flushes to disk before replacing the file, tests that a failed save leaves no temp file. Weaknesses: about twice the size of hunyuan; validator lets an unknown extra weight key through (page never creates one, low risk); `ensure_ascii=True` makes saved JSON less readable.
- **hunyuan.** Smallest and closest to "small and boring". Live total, Save disabled while invalid, shows the draft JSON, validates inside `save_profile`. Weaknesses: thin help text; a malformed location line is silently dropped; float-sum false rejection.
- **GLM.** Weakest. `st.form` defeats the live total; `save_profile` does no validation; loosest validator; hash ignores graduation year (debatable). Best help text. Demo and selftest write files in the current folder rather than next to the script.

### Potential
Grok is better now and the stronger base. hunyuan is nearer to the brief's "keep it small" spirit and would need only small tightening. GLM has little to offer beyond its help text.

### Suggestions
1. Take **Grok** as the working copy.
2. Check the upload flow in a browser for the suspected rerun loop (all three).
3. Optional: borrow hunyuan's compactness if a smaller file is wanted, and GLM's longer "what each setting does" text.
4. If hunyuan is chosen instead: add a small tolerance to the weights sum, longer help text, and report bad location lines instead of dropping them.
5. Decide whether `graduation_year` should be in the hash (Grok and hunyuan say yes, GLM no). The brief says "scoring-relevant fields"; 2.4 as specified does not use graduation year for scoring, so including it may cause needless re-scoring when it changes.

### Open questions
- Does the uploader rerun loop really occur? (Browser test.)
- Should the hash include `graduation_year`?

---

## Scoring chain (2.3, 2.4, 2.5) - read this first

These three pieces form one chain: 2.3 classifies, 2.4 scores using 2.3's output, 2.5 runs both over every job and **contains its own copies** of 2.1, 2.3 and 2.4. So:
- **Pick the same model for all three.** Their data shapes agree within a model but not across models. GLM's 2.3 returns `level` as a nested dict (`{"level", "evidence", "where"}`); Grok and hunyuan return `level` as a plain string plus `level_evidence`. GLM's 2.4 expects the dict, the others expect the string.
- **Any fix to 2.3 or 2.4 has to be copied into 2.5 by hand**, otherwise the batch scores drift from the standalone scorers (see 2.5 below, hunyuan).
- Test method for all three: a set of our own probe inputs written from the brief (not from any candidate's code), run identically through every candidate. The probe scripts are not kept in this folder; the expected answers are listed in each section below.

---

## Piece 2.3 - classify_job.py (sector and level, with evidence)

**Ranking: 1. Grok  |  2. hunyuan  |  3. GLM**

### What was checked
- Read all three in full (Grok 572 lines, GLM 488, hunyuan 344).
- Own selftests: Grok passes, hunyuan passes (29 checks), **GLM fails its own** (2 failures: the "MP not inside simple" check and the snippet-cap check).
- 58 probe jobs in 10 groups, run identically through each. Score: **Grok 52/58, hunyuan 43/58, GLM 41/58.**
- Speed: 12,000 classify calls took Grok 2.0 s, hunyuan 5.6 s, GLM 8.0 s (Grok pre-compiles its patterns).

### Results by group (passed / total)

| Group | Grok | hunyuan | GLM |
|---|---|---|---|
| A. A single weak title word must not create a sector ("Data Analyst", "Research Assistant", ...) | **4/4** | 1/4 | 0/4 |
| B. Genuine finance/policy jobs get the right sector | 6/6 | 6/6 | 6/6 |
| C. Years required ("100+ years of history", "2 to 3 years" scheme, "3-5 years", "minimum 2", ...) | 8/9 | 7/9 | 7/9 |
| D. Level (title vs body, "Graduate Software Engineer", "Senior Analyst", programme managers, ...) | 14/18 | 11/18 | 11/18 |
| E. Word boundaries (simple/brisk/taxi/Empire) | 4/4 | 4/4 | 4/4 |
| F. Missing input (`_unknown_`, None, no title) | 4/4 | 4/4 | 3/4 |
| G. Snippet-only descriptions are capped | 3/3 | 3/3 | 3/3 |
| H. "privacy policy" / "returns policy" boilerplate must not trigger Public policy | **2/2** | 0/2 | 0/2 |
| I. Company type from the name | 5/6 | 5/6 | 5/6 |
| J. Output shape (name/points/evidence/where, max 3 sectors) | 2/2 | 2/2 | 2/2 |

### The four bugs found in the earlier Arena review, checked in each candidate

| Earlier bug | Grok | hunyuan | GLM |
|---|---|---|---|
| 1. One weak title word passes the threshold | **fixed** (threshold 4) | present | present |
| 2. "100+ years of history" read as 100 years required | present | present | present |
| 2b. "2 to 3 years" scheme length read as years required | fixed | present | present |
| 3. Level judged from the whole description (senior words in the body win) | present | different flaw: entry words beat senior words anywhere, so "Senior Analyst" comes out `analyst` and "Director ... graduate degree preferred" comes out `graduate scheme` | present |
| 4. Plain "Graduate" in the title is not a level signal | present ("Graduate Software Engineer" = unclear) | **fixed** | present |
| Extra: "policy" in privacy/returns policy boilerplate | **fixed** | present | present |

### Years-required phrasings (extra probe)
Inputs: "3 to 5 years experience", "2-3 years' experience", "3-5 years (en dash)", "three years experience", "at least 3 years in a similar role", "minimum 2 ... preferably 4 years experience", "1 year of experience", "10+ years experience; 3 year scheme".
- GLM: 8/8 as expected (best parser; takes the lower number as the brief says).
- Grok: gets 4 of 8: it takes the **higher** number ("3 to 5" -> 5, "minimum 2 ... 4 years" -> 4), and does not recognise an en dash. The brief says to take the lower number. Higher numbers cause **more wrongful exclusions** in 2.4.
- hunyuan: misses the en dash and "1 year".

### Per-candidate notes
- **Grok.** Best structure: points and threshold are named constants at the top, patterns pre-compiled, small separate functions, a documented rule that a single weak title word cannot reach the threshold. Weaknesses: level logic is "any senior word anywhere wins", plain "Graduate" ignored, years take the max, en dash not handled, "100+ years of history" not guarded.
- **hunyuan.** Smallest. Handles plain "Graduate" and has a short exception list for programme managers (these return `graduate scheme` and `internship` for "Graduate Programme Manager" and "Intern Programme Lead"; my probe expected `experienced` for someone who runs the programme, but the brief is ambiguous, see open questions). Weaknesses: threshold lets one weak title word through; no boilerplate protection; slower than Grok.
- **GLM.** Fails its own selftest. Company type is not worked out when there is no title and no description. `level` is a nested dict (shape differs from the others). Has the best years parser, which is worth borrowing.

### Potential
Grok is the base to build on: it already passes the hardest sector tests and is the fastest. Its remaining level and years problems are small, localised edits.

### Suggestions
1. Take **Grok** as the working copy.
2. Fix in Grok: judge level from the **title first** (senior words count only in the title; the description may add entry-level evidence or years); count plain "Graduate" in the title as a level signal; require the word "experience" near any "N+ years" pattern (kills "100+ years of history"); take the **lower** number, as the brief says; accept en dash and "to" ranges.
3. Borrow GLM's years parsing and hunyuan's plain-"Graduate" idea.
4. Decide what "Graduate Programme Manager" and "Intern Programme Lead" should be (brief's wording is ambiguous; the probe assumed `experienced`).
5. After fixing 2.3, copy the fixed version into 2.5.

### Open questions
- Expected level for programme-manager titles (see above).
- My probe assumed "Capital Radio Group" should give company type `unknown`; all three said `bank` or similar. Low priority; the brief lists "capital" as a company-name hint.

---

## Piece 2.4 - score_job.py (relevance score 0-100 with reasons)

**Ranking: 1. Grok  |  2. hunyuan  |  3. GLM** (Grok and hunyuan are close on the count; Grok wins on robustness and on the salary reader)

### What was checked
- Read all three in full (Grok 933 lines, GLM 655, hunyuan 499).
- Own selftests: Grok passes, hunyuan passes (36 checks), **GLM fails its own** ("outside UK excludes").
- 80 probe cases in 10 groups (every exclusion rule, each scored part at its boundaries, salary formats and source flags, weights, penalties, robustness). Score: **Grok 78/80, hunyuan 78/80, GLM 71/80.**
- Speed: 2,000 `score_job` calls took Grok 0.27 s, hunyuan 0.12 s, GLM 0.12 s. All are fast enough.

### Results by group (passed / total)

| Group | Grok | hunyuan | GLM |
|---|---|---|---|
| Hard exclusions (26) | **26** | 25 | 23 |
| Sector scoring (5) | 5 | 5 | 5 |
| Level scoring (3) | 3 | 3 | 3 |
| Location scoring (7) | 7 | 7 | 7 |
| Salary scoring (14) | 13 | 13 | 12 |
| Company scoring (4) | 4 | 4 | 4 |
| Freshness scoring, boundaries at 7/8/30/31 days (7) | 7 | 7 | 7 |
| Weights (3) | 3 | 3 | 2 |
| Penalties (4) | 3 | 4 | 3 |
| Robustness (7) | **7** | 7 | 5 |

### What failed
- **GLM (the serious problems)**
  - Its copy of the salary reader reads "£30,000 - £35,000" as period `unknown`, with no annual figure. That is the **first example format in the brief**, so every ordinary stated salary is treated as unknown and gets half salary points. A "perfect" job scores 95, not 100.
  - "New York, NY, United States" is judged **UK**, because "york" is in its UK word list. A US-only job is not excluded. (This is the failing selftest.)
  - `score_job(None, None, None, today)` crashes (AttributeError). Passing `today` as an ISO string crashes (TypeError).
  - Avoid keywords are matched as plain substrings ("sales" would exclude "Salesforce Developer").
- **hunyuan**
  - Avoid keywords are plain substrings too ("sales" excludes "Salesforce Developer").
  - A salary marked "(estimated)" by the source is treated as a true annual figure (the brief says it is not to be trusted as annual).
  - Sector points are two-step (full if the 2.3 points are 9 or more, otherwise half) rather than scaled, so it is coarse.
  - Blocked-employer match is an exact name only ("Blocked Example Ltd" would not match "Blocked Example").
- **Grok**
  - For a salary range it compares the **higher** end with the minimum, so "£20,000 - £30,000" against a £25,000 minimum gets full salary points (generous).
  - It penalises three more flags than the brief names (`possible_repost`, `no_company`, `snippet_only`). The brief says "flags such as", so this is allowed, but it is a judgement call to confirm.
  - Blocked/favourite employer matching is "name appears inside company" on normalised text, so a very short blocked name could match unrelated companies.
  - It is the largest file by far.

### Potential
Grok is the strongest base: its salary reader is a full copy of 2.1 with trust levels, it accepts flags as a JSON string or a list, it accepts `today` as a date or a string, it never crashed on any input, and it uses whole-word matching for avoid keywords. hunyuan is a tighter, simpler alternative that would match Grok once its keyword matching and estimated-salary handling are fixed.

### Suggestions
1. Take **Grok** as the working copy.
2. Change Grok to use the **lower** end of a salary range (or the figure the brief specifies), and decide whether to keep its three extra penalty flags.
3. If a smaller file is preferred, hunyuan is the second choice: fix whole-word avoid keywords and the "(estimated)" handling.
4. Do not use GLM's 2.4 unless its salary reader and UK check are rewritten.

### Open questions
- Which flags should carry a penalty, and how many points each?
- Should a salary range be judged on its lower end (cautious) or its higher end (generous)? The brief says "use the annual figure from the parser".

---

## Piece 2.5 - compute_scores.py (score every job in a batch)

**Ranking: 1. Grok  |  2. hunyuan  |  3. GLM**

### What was checked
- Read the batch code of all three (Grok 908 lines, GLM 755, hunyuan 416).
- Own selftests: Grok passes, hunyuan passes (13 checks), **GLM crashes** (`tuple indices must be integers or slices, not str`).
- Our own test run on a built-for-the-purpose `merged.sqlite` using the brief's table definition: first run, re-run, changed job text, changed profile weight, changed profile `version` only, `--force`, a job closing after being scored, closed jobs in the first load, whether `merged.sqlite` is untouched, and 30,000 rows.
- Consistency check: for 68 jobs, compare the batch's score with running that same candidate's standalone 2.3 and then 2.4.

### Results

| Check | Grok | hunyuan | GLM |
|---|---|---|---|
| First run scores rows; scores within 0-100 | yes | yes | yes |
| `merged.sqlite` untouched (opened read-only) | yes | yes | yes |
| `job_scores` has exactly the brief's 9 columns | no (adds `content_hash`) | **yes** (keeps state in a second table) | yes (hides the job hash inside the `breakdown` JSON) |
| Re-run is idempotent (nothing recomputed) | yes | yes | **crashes on every re-run** |
| Changed job text: only that row recomputed | yes | yes | not reachable (crash) |
| Changed profile weight: all recomputed | yes | yes | not reachable |
| Changed profile `version` only: nothing recomputed | yes | yes | not reachable |
| `--force` recomputes all | yes | yes | not reachable |
| Job closes after being scored: old score does not survive | yes | **no** (the old non-zero score stays in the table) | not reachable |
| Closed jobs in the first load: absent or excluded | yes | yes | yes |
| 30,000 rows, first run | 12.7 s | **7.3 s** | 28.8 s |
| 30,000 rows, re-run (all skipped) | 0.3 s | 0.5 s | crash |
| Scores agree with the same model's standalone 2.3+2.4 | 65 of 68 | **46 of 68** | 66 of 68 |

### Key findings
- **GLM cannot be used.** It works once, then crashes every time it meets existing rows, because the `scores.sqlite` connection has no row factory. An "only recompute stale rows" piece that fails on the second run does not do its main job.
- **hunyuan's 2.5 is not really a copy of 2.3/2.4.** It contains a drastically reduced classifier and scorer, so 22 of 68 jobs get a different score or exclusion than the standalone pieces would give (mean gap about 25 points; four jobs differ on exclusion). The brief asked for copies. Using it would mean the page scores and the standalone scores disagree. It also leaves a stale high score on a job that has since closed.
- **Grok** matches its standalone pieces on 65 of 68. The three differences are not small (mean score gap about 26 points, though no job differs on the excluded flag), so its reduced classifier inside 2.5 is also not an exact copy; I did not inspect which jobs they were. Still far closer than hunyuan. Its only deviations from the brief are an extra `content_hash` column (documented in the file) and writing closed jobs as excluded rows.
- hunyuan is the **fastest** and the only one that keeps the table exactly as specified.

### Potential
Grok is the best base. If its 2.3 and 2.4 are fixed (see above), the same fixes have to be copied into its 2.5.

### Suggestions
1. Take **Grok** as the working copy, and use Grok for 2.3 and 2.4 too so the three agree.
2. Decide if the extra `content_hash` column is acceptable. If the table must stay exactly as specified, move the hash to a second table, as hunyuan does.
3. If hunyuan is ever preferred (for speed or the exact schema), first replace its reduced classifier and scorer with full copies of its 2.3 and 2.4, and make closed jobs update their stored score.
4. Do not use GLM's 2.5 unless the row-factory bug is fixed and rechecked.

### Open questions
- Should closed jobs be written to `job_scores` as excluded rows (Grok), or skipped (the brief says score "open or unknown" jobs)?
- Is 12.7 s for 30,000 rows acceptable (target was under 60 s)? Yes by the brief.

---

# First-impression pass: 2.1, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11

**Light pass only.** Own selftests, a few quick probes, a static check against the brief's rules, and for the Streamlit pages a headless load with Streamlit's own test runner (no clicking, nothing seen by eye). Treat these rankings as provisional. Question being tested: is Grok always best?

**Answer: no.** Grok is best or tied-best on most, but hunyuan is clearly best on 2.9 and ties on several. Also note Grok is the **largest file on nearly every piece** (about 6,600 lines across Chapter 2 against about 4,100 for hunyuan), so "most thorough" and "biggest" go together, while the brief asks for small and boring.

## Summary table

| Piece | Own selftest (GLM / Grok / hunyuan) | Quick probe / page load | First pick |
|---|---|---|---|
| 2.1 salary_parser | fails 4 / pass / pass (gemma crashes, hunyuan 2.1-only passes) | 33-string probe: Grok 33, both hunyuan 33, gemma 32, GLM 28 | **Grok**, hunyuan close |
| 2.6 shortlist_store | crashes (test-setup bug) / pass / pass | all three work in a mini probe (state change, history, invalid state, bulk lookup) | **tie** Grok / hunyuan |
| 2.7 page_browse_jobs | pass / pass / pass | page load: GLM **errors** (no demo data built), Grok loads, hunyuan loads | **Grok** (more controls on first render) |
| 2.8 page_shortlist | pass / pass / pass | page load: GLM **NameError**, Grok loads, hunyuan loads | **tie** Grok / hunyuan |
| 2.9 page_new_since_visit | pass / pass / pass | page load: GLM **errors**, Grok **errors** (demo shortlist insert has 8 values for 9 columns), hunyuan loads | **hunyuan** |
| 2.10 full_description_queue | pass / pass / crashes at the end on Windows (file lock) | all three have the required functions and no web code | **Grok**, GLM close |
| 2.11 export_jobs | fails 3 / pass / pass | GLM's CSV bytes are actually correct (BOM, quoting, ISO date kept) | **tie** Grok / hunyuan |

## 2.1 salary_parser (5 candidates)
- 33-string probe from the brief's formats (ranges, per-day/hour/month/week, "up to", "from", "+", "plus bonus", competitive/DOE/unknown, source flags, 9,999 vs 10,000, euro/dollar, reversed range):
  - Grok 33/33, hunyuan 33/33, hunyuan (2.1 only) 33/33, gemma 32/33 (misses "from £30,000"; its selftest crashes on a bug in its own assert), GLM 28/33 (does not recognise "£30,000 - £35,000" as a yearly range; its own selftest fails the same way).
- A second round of harder strings separated the three leaders a little:
  - "£25,000 + bonus": Grok keeps max empty (correct); both hunyuan versions set max = 25,000.
  - "£12.50ph": Grok reads 12.5; hunyuan (all-in-one version) reads 12.
  - "20,000 - 25,000 euros": hunyuan (2.1-only version) treats it as a GBP yearly figure; Grok and the other hunyuan say unknown.
  - "(unreliable)" range: Grok still fills the annual figure with trust "unreliable"; hunyuan blanks it (safer).
  - "A £500 signing bonus; salary £26,000": all read min 500; Grok also files it as an annual figure, which is the worst of the three.
- Sizes: Grok 537 lines, hunyuan (all-in-one) 260, hunyuan (2.1 only) 450, gemma 345, GLM 358.
- **First pick: Grok**, narrowly. If a small file matters, hunyuan (the 260-line one) is a credible alternative with two small fixes (the "+ bonus" and decimal-rate cases).

## 2.6 shortlist_store
- Grok and hunyuan pass their own selftests (hunyuan 20 checks, includes a relink report with "no entry was deleted"). GLM's selftest crashes in its own test setup (a wrong-column-count INSERT into a fake merged list), not in the store: in a mini probe all three store a state, change it, reject a bad state, and look up in bulk. GLM also exposes a `history()` function the others do not.
- Sizes: Grok 492, GLM 348, hunyuan 293.
- **First pick: tie Grok / hunyuan.** Not enough tested to separate them (relink behaviour is the thing to test next).

## 2.7 page_browse_jobs, 2.8 page_shortlist, 2.9 page_new_since_visit (Streamlit pages)
- All nine pass their own selftests, none uses `use_container_width` or `st.components.v1.html` or a sidebar menu, and the 2.7 pages all page in SQL with `LIMIT/OFFSET`, `COUNT`, a read-only open and `on_select`.
- **Loading each page headless on its demo data**:
  - GLM: 2.7 errors (no such table `jobs_merged`: it does not build demo data when no database exists, which the brief requires), 2.8 NameError (`c` is not defined), 2.9 errors (no such table `job_scores`). **All three GLM pages fail to load.**
  - Grok: 2.7 loads, 2.8 loads, **2.9 fails** (its demo data builder inserts 8 values into a 9-column table).
  - hunyuan: all three load.
- No clicking was done, and none of the pages was looked at in a browser, so layout and usability are unknown. The 2.7 Grok page shows more controls on first render (6 buttons, 2 select boxes, a table) than hunyuan's (2 buttons, 1 select box, a table), which may mean a fuller filter row or just a different layout.
- **First picks: 2.7 Grok (provisional), 2.8 tie, 2.9 hunyuan.** These three are the ones where a look at the real page matters most.

## 2.10 full_description_queue
- GLM (19 checks) and Grok pass. hunyuan's checks all run, but its cleanup crashes on Windows ("file in use": an SQLite connection is not closed before the folder is deleted), so it never prints SELFTEST PASSED. All three have the required functions, make no web requests and treat "blocked" as never auto-retried (by text; not exercised).
- Sizes: Grok 374, GLM 288, hunyuan 214.
- **First pick: Grok**, with GLM close. hunyuan's bug is small and easy to fix.

## 2.11 export_jobs
- Grok passes; hunyuan passes (14 checks). GLM's selftest reports 3 failures, but the actual CSV it writes is right (UTF-8 BOM, correct quoting of a field with quotes and commas, ISO date untouched, `\r\n` line ends): the failing checks look like wrong test expectations rather than wrong output.
- Sizes: Grok 357, GLM 267, hunyuan 236.
- **First pick: tie Grok / hunyuan.**

## What this pass suggests overall
- Chapter 2 is **not** simply "take Grok everywhere". Provisional best-of-set: Grok for 2.1 to 2.8 (with hunyuan as a smaller alternative on 2.1, 2.4, 2.6, 2.8, 2.11), hunyuan for 2.9, Grok for 2.10.
- **GLM is last or close to last in nearly every piece** (crashes or fails in 2.3 to 2.5, all three pages fail to load, 2.6 and 2.11 selftests broken), though its outputs are better than its selftests suggest in 2.6 and 2.11.
- Cross-piece caution from the scoring chain: 2.3, 2.4 and 2.5 should come from the same model (see above). The other pieces are largely independent, so mixing models is fine.

## Suggested next steps
1. Open the top picks for 2.7, 2.8 and 2.9 in a browser and judge them by eye.
2. Test the tie-break area for 2.6 (relink) and 2.11 (CLI options `--state`, `--min-score`, `--since`, overwrite protection).
3. Fix the small bugs in the leaders: Grok 2.9 demo insert (8 vs 9 values); hunyuan 2.10 connection close; Grok 2.3/2.4 issues listed above.
