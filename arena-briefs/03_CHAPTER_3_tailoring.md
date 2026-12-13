# CHAPTER 3: TAILORING (paste after the START HERE file)

> **THE ONE RULE, restated for this chapter: you are NOT building an application. You are building INDIVIDUAL, STAND-ALONE, LABELLED PIECES, one per reply, each one file that runs alone with `--demo` and `--selftest`. No main app, no navigation, no "CV generator product", no framework, no shared base code, no tying pieces together. I connect them later with another tool.**

## 1. What Chapter 3 is

For a job I have shortlisted, produce a **tailored CV and cover letter** (and drafts of free-text application answers) **from my master profile**, quickly, **without ever inventing anything about me**.

This is the chapter where mistakes are most costly: a wrong or invented claim on an application is my problem. So this chapter has **a truth rule that overrides everything else**:

### THE TRUTH RULE (applies to every piece in this chapter)
1. **Everything said about me must come from a fact in my master profile.** Each fact has an id. Every sentence or bullet in any generated document carries the ids of the facts it comes from (`fact_ids`).
2. **Rewording is allowed. Inventing is not.** A rewrite may change wording, order, emphasis and length. It must **not** add a number, employer, institution, job title, qualification, grade, tool, skill, date or achievement that is not in the facts it cites.
3. **Gaps stay gaps.** If a job asks for something I have no fact for, the system says "no evidence in your profile for: X" and leaves it out. It never fills the gap, never hints at a skill I do not have, never says "familiar with".
4. **Statements about the employer** (in a cover letter) may only use text that appears in the job description I supply, quoted or closely paraphrased. No invented knowledge of the company's recent news, values or deals.
5. **A person approves everything.** Every output is labelled DRAFT. Nothing is sent anywhere. Truth-check failures **block approval** until fixed.

If you cannot satisfy the truth rule in a piece, say so and stop. Do not "make it work" by loosening it.

### Ground rules for every Chapter 3 piece
- Each piece **works alone on fake demo data** ("Alex Example", `alex@example.invalid`, "Example University"). **Never use or ask for my real CV or details.** The real master profile is loaded at runtime from a file I point to, and stays on my machine.
- A piece **must not import another piece**. Where two pieces need the same small helper, **each file includes its own copy** and says so in a comment. (This is THE ONE RULE again: no shared base code.) The page piece (3.11) uses simple stand-ins for the generation steps and says so.
- Language-model calls go **only through the adapter pattern in piece 3.2**. Every other piece that needs a model **takes a function argument** `generate(prompt: str, system: str = "") -> str` and, in `--demo` and `--selftest`, is given a **fake** generator that returns canned text. **No piece contains an API key, a provider name or a model name** (apart from 3.2's environment-variable names).
- Language is **British English**. UK CV conventions (see 3.5).

### Pieces in this chapter

| ID | File | One-line job |
|---|---|---|
| 3.1 | `master_profile.py` | The master profile format and an editor page |
| 3.2 | `llm_adapter.py` | One function that talks to a language model, with call counting |
| 3.3 | `extract_requirements.py` | Pull structured requirements out of a job description, with proof quotes |
| 3.4 | `match_facts.py` | Choose which of my facts answer which requirements, and list the gaps |
| 3.5 | `build_cv.py` | Arrange chosen facts into a one-to-two page CV structure |
| 3.6 | `truth_check.py` | Check any generated text against my facts; block invented claims |
| 3.7 | `build_cover_letter.py` | Draft a cover letter from facts and the job description only |
| 3.8 | `draft_answers.py` | Draft answers to free-text application questions (not the personal ones) |
| 3.9 | `export_docs.py` | Write the CV and cover letter to Word (.docx) and plain text |
| 3.10 | `document_versions.py` | Keep every version, and say when a version is out of date |
| 3.11 | `page_tailor.py` | The page where I pick a job, see the draft, compare, edit and approve |

Build in this order, one per reply.

---

## 2. THE PIECES IN DETAIL

### PIECE 3.1 - `master_profile.py` (requirement: my facts, in one checkable format)

**Streamlit page plus pure functions. Stand-alone.** Reads and writes `master_profile.json` next to the script (`--demo` uses `master_profile_demo.json` with fake data).

**Format (design it like this and show it in an expander):**
```json
{
  "version": 1,
  "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "", "location": "London", "links": [{"label": "LinkedIn", "url": ""}]},
  "education": [{"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics", "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06", "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.", "tags": ["monetary policy", "research"]}]}],
  "experience": [{"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank", "start": "2025-06", "end": "2025-08", "facts": [{"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.", "tags": ["policy", "writing"], "numbers": ["3", "12"]}]}],
  "projects": [], "awards": [], "extracurricular": [],
  "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""}],
  "languages": [{"language": "French", "level": "B2"}],
  "writing_style": {"tone": "plain, direct, no clichés", "avoid_phrases": ["passionate", "hard-working team player"], "sentence_length": "short"},
  "never_claim": ["CFA", "Bloomberg certification"],
  "protected_fields": ["personal"]
}
```
**Rules for the format:**
- A **fact** is one short, single, checkable statement with a stable id (`exp1.f1`). **Numbers in a fact go in its `numbers` list** (as text) so the truth checker can compare. Dates are `YYYY-MM`.
- `skills` must point to the facts that **prove** them (`evidence_fact_ids`). A skill with no evidence is shown as a warning in the editor ("claimed without proof: will not be used in documents").
- `never_claim` is a list of things I do **not** have; no generated text may contain them.
- `writing_style` guides rewording (tone, phrases to avoid).

**Page rules:** edit every section (add/remove/reorder entries and facts; ids are generated automatically and never reused); validation list in plain English; a "facts that mention numbers but have an empty `numbers` list" warning; Save is atomic; Download/Upload; a "Load sample" button; an expander "Why facts, and why ids" explaining the truth rule in 5 lines.

**Pure functions:** `load_master(path)`, `validate_master(d) -> list[str]`, `all_facts(d) -> dict[id, fact_with_context]` (context = which entry and section it belongs to), `profile_hash(d)`.

**Selftest:** at least 12 asserts: valid sample passes; duplicate ids fail; a skill without evidence warns; a fact with a digit in its text but no `numbers` entry warns; `all_facts` returns every fact; hash changes when a fact changes.

---

### PIECE 3.2 - `llm_adapter.py` (requirement: one place that talks to a model)

**Purpose.** A small file with one function `generate(prompt: str, system: str = "", max_tokens: int = 1200) -> str`, plus call counting and a limit. **Nothing else.**

**Rules:**
- Reads settings **only** from environment variables or a `.env` file next to the file: `LLM_PROVIDER` (`fake` or `openai_compatible`), `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_DAILY_CALL_LIMIT` (default 100). **No provider, URL, model or key is written in the code.** If a needed setting is missing, raise a clear error saying which one and where to put it.
- `openai_compatible` means a standard "chat completions" style HTTP API, called with `requests`. Include a timeout (60 s), up to 2 retries on 429/5xx with waiting, and **never print the key**.
- `fake` returns a canned reply (it echoes a short marker plus the first 80 characters of the prompt), so every other piece can be demoed without a model.
- **Call counting:** a table `llm_calls(day TEXT, calls INTEGER)` in `llm_usage.sqlite`; refuse (raise `QuotaReached`) when today's count reaches the limit; print remaining calls.
- Log (to a text file, no secrets) the date, the number of characters in and out, and whether it succeeded: never the prompt text (it may contain my personal details).
- A helper `generate_json(prompt, system, schema_keys) -> dict` that asks for JSON, extracts the first JSON object from the reply, checks that the listed keys exist, and **retries once** with a "your last reply was not valid JSON" prompt; raises `BadModelReply` after that.

**Demo:** runs against `fake` and prints the call count. **Selftest (no network):** at least 8 asserts using a fake HTTP layer: missing setting error, quota stop, JSON extraction from messy text, retry once, key never appears in logs.

---

### PIECE 3.3 - `extract_requirements.py` (requirement: what does the job actually ask for?)

**Purpose.** `extract_requirements(description, generate=None) -> dict`.

**Output:**
```
{"must_have": [{"text": ..., "quote": ...}], "nice_to_have": [...], "skills": [{"name":..., "quote":...}],
 "qualifications": [{"text":..., "quote":...}],   # e.g. "2:1 degree", "a degree in any discipline"
 "competencies": [...],                           # e.g. "teamwork", "analytical thinking"
 "deadline": "" or ISO date, "stages": ["online test", "video interview", "assessment centre", ...],
 "application_questions": [...], "right_to_work_mentioned": bool, "notes": [...]}
```
**The proof rule:** every requirement carries a `quote` that is **an exact substring of the description**. After any step (rules or model), **the code removes every item whose quote is not found in the description** (compare after collapsing whitespace) and counts how many it removed in `notes`. This is the guard against a model inventing requirements.

**Two modes:**
1. **Rule-based (default, `generate=None`):** split into lines/sentences; find sections by headings (`Requirements`, `What we're looking for`, `Essential`, `Desirable`, `About you`, `Qualifications`, `Skills`); classify bullet lines; extract known skills from a skills list at the top of the file (Excel, Python, SQL, financial modelling, Bloomberg, VBA, R, Stata, research, writing, policy analysis, stakeholder management...) as whole words; qualification patterns (`2:1`, `2.1`, `first class`, `degree in`, `A-levels`, `UCAS points`); deadline patterns (`closing date`, `apply by`, `deadline`, `applications close`, with dates in UK formats `3 December 2026`, `03/12/2026`, `3rd Dec`, assumed year only if absent **and** stated in a note); stages (`online test`, `psychometric`, `video interview`, `HireVue`, `assessment centre`, `case study`, `group exercise`).
2. **Model mode (`generate` given):** the prompt asks for the JSON above using **only** quotes from the text, then the proof rule is applied. The model result is merged with the rule-based result (union), never trusted alone.

**Never:** invent a requirement; infer "implied" skills; guess a deadline year silently.

**Demo:** three fake job descriptions (a bank graduate scheme, a policy internship, a vague one). **Selftest:** at least 15 asserts: every extraction type, the proof rule removing a fake model item, deadline formats, a description with no requirements returning empty lists (not an error), whitespace and bullet characters handled.

---

### PIECE 3.4 - `match_facts.py` (requirement: which of my facts answer which requirements, and where are the gaps?)

**Purpose.** `match(requirements, master) -> dict` returning an **evidence plan**. **Pure rules, no model.**

**Output:** for every requirement (must-have, nice-to-have, skill, competency, qualification) a list of matching facts ranked by a score with a **reason**; a `gaps` list of requirements with no matching fact; an `overall` ordered list of the best facts to include (top N, default 12, at most 5 from one entry), and `unused_strong_facts` (my facts that match nothing in the job but carry many tags, so I can consider them).

**Matching rules (explainable, no hidden magic):**
- Normalise text (lowercase, singular/plural, remove stop words).
- A fact matches a requirement through (a) shared tags, (b) shared skill names, (c) a synonym table at the top of the file (for example `modelling` = `modeling` = `financial modelling`; `write` = `writing` = `drafting`; `lead` = `led` = `captain` = `president`), (d) word overlap above a threshold. The score is shown as the sum of these with the matched words listed.
- Qualifications are matched **only** against `education` entries by exact structured comparison (`2:1` requirement vs grade `2:1 (predicted)`): the result is `meets`, `predicted`, `below` or `unknown`; **never** report `meets` for a predicted grade.
- Skills are matched only if the skill has `evidence_fact_ids`; unproven skills are listed in `unproven_skills_not_used`.
- Anything in `never_claim` that appears in a requirement is a **gap flagged "you do not have this; do not claim it"**.

**Selftest:** at least 15 asserts: tag match, synonym match, predicted-vs-actual grade, gaps listed, `never_claim` flagged, per-entry cap, unproven skill excluded, deterministic order.

---

### PIECE 3.5 - `build_cv.py` (requirement: arrange my facts into a CV)

**Purpose.** `build_cv(master, evidence_plan, job, generate=None, mode="verbatim") -> dict` returning a **CV structure** (JSON, no file format yet): header, sections in order, each bullet `{"text":..., "fact_ids":[...]}`.

**UK CV conventions to follow (document them in the file):** reverse-chronological; **no photo, no date of birth, no marital status, no full address** (town only); one page for students/graduates, two at most; sections in this default order: Profile (omit unless asked), Education, Experience, Projects, Skills, Awards and activities, Languages; a Profile is **optional** and, if built, may only restate facts.

**Rules:**
- **Selection:** use the evidence plan's best facts; always include all education entries; trim from the bottom of lower-ranked entries to fit a **line budget** (default 48 lines for one page; estimate characters per line at 95; document the estimate).
- **Order within a section** follows the date, **but** within an entry the most relevant bullets come first.
- **Modes:** `verbatim` (bullet text = the fact text, unchanged; no model); `reword` (a model rewrites each bullet to put the job's key words first, **one bullet per call, with the prompt including the fact, the allowed numbers, the writing style, the avoid-phrases and the instruction to add nothing**; the result is then checked by a copy of the truth check, and **a bullet that fails is replaced by the verbatim fact** and reported).
- Each bullet starts with a strong verb and has no first-person pronouns when reworded; British spelling.
- Output also includes `omitted`: facts left out and why (line budget, low relevance) so I can see what was dropped.
- Never include a skill that has no evidence; never include anything in `never_claim`.

**Selftest (with a fake generator):** at least 14 asserts: line budget trimming keeps education, order, verbatim mode unchanged, reword mode falls back to verbatim when the fake model adds a number, no photo/DOB fields present, unproven skills dropped.

---

### PIECE 3.6 - `truth_check.py` (requirement: block invented claims)

**Purpose.** `check_text(text, fact_ids, master, job_text="") -> dict` returning `{"ok": bool, "violations": [{"type", "text", "why", "severity"}], "warnings": [...]}`. **Pure rules, no model.** This is the safety piece.

**Checks (each separate and tested):**
1. **Numbers:** every number or percentage in the text (`12`, `£50,000`, `3%`, `2:1`, `2027`) must appear in the `numbers` of the cited facts **or** in the cited facts' text **or** (for years/dates) in the entry's dates. Otherwise violation `number_not_in_facts`.
2. **Named things:** capitalised phrases (organisations, institutions, tools, qualifications, places) in the text must appear (case-insensitive) in the cited facts, their entry (organisation, role, institution) or the personal block; or be on a short **safe list** at the top of the file (days, months, `UK`, `London`...). Otherwise `unknown_name`.
3. **Roles and titles:** a job title word set in the text (`Analyst`, `Associate`, `President`, `Head`, `Director`, `Lead`) must be in the cited entry's role; otherwise `inflated_role`. Also flag **seniority inflation** words not in the fact (`led`, `managed`, `headed`, `oversaw`) when the fact does not contain a similar verb or lead/manage tag: `possible_inflation` (warning).
4. **Skills and tools:** any known skill/tool term (use the same list as 3.3, plus finance tools) in the text must appear in the cited facts or in a skill that has evidence; otherwise `skill_not_evidenced`.
5. **never_claim:** any item present anywhere in the text: violation `never_claim`.
6. **Grade and qualification:** a grade or qualification in the text must equal the master's; a predicted grade must keep the word `predicted`; otherwise `grade_changed`.
7. **Employer claims** (cover letters): a statement about the employer must have words that appear in `job_text`; otherwise `employer_claim_not_in_job_text` (warning, becomes a violation if it contains a number or a proper name not in `job_text`).
8. **Tense and dates:** an end date in the future described in the past tense, or a current role described in the past: warning.
9. **Banned filler** from `writing_style.avoid_phrases`: warning.

**Severity:** violations block approval; warnings do not.

**Demo:** 12 sample sentences, 6 clean and 6 each breaking a different rule, printed with results. **Selftest:** at least 25 asserts, including **false-positive tests** (a clean sentence full of capitalised sentence-starts must pass) and **false-negative tests** (a one-digit change in a number must be caught).

---

### PIECE 3.7 - `build_cover_letter.py` (requirement: a cover letter from facts and the job text only)

**Purpose.** `build_cover_letter(master, evidence_plan, job, requirements, generate, max_words=330) -> dict`.

**Structure (fixed, each paragraph a separate model call, each returning text plus the fact ids used):**
1. **Opening:** the role and employer (from `job`), and **one honest reason I fit**, using the single strongest matched fact. No flattery.
2. **Evidence paragraph 1** and **evidence paragraph 2:** each ties 1-2 requirements to 1-2 facts, in plain language; one concrete number only if it is in a cited fact.
3. **Motivation paragraph:** why this employer or type of role, **using only statements that appear in the job description** (quote-able), never outside knowledge; if the description gives nothing usable, the paragraph is **omitted** and the output says so.
4. **Close:** availability (only if in the profile), thanks, a call to action.

**Rules:** British English; total at most `max_words` words (count in code; if over, shorten the longest paragraph by one more call, then fail the build with a message if still over); address "Dear Hiring Manager" unless a name is supplied in `job`; no clichés from `avoid_phrases`; no "I am passionate", "dynamic", "fast-paced environment"; no claims about **gaps** (never mention a skill the plan lists as a gap).

**Every paragraph passes through a copy of the truth check; a failing paragraph is re-requested once with the violations listed, then replaced by a plain fact-only paragraph and flagged.**

**Output:** `{"paragraphs": [{"text", "fact_ids", "checked_ok": bool, "notes"}], "word_count", "label": "DRAFT", "omitted": [...]}`.

**Selftest (fake generator):** at least 12 asserts: word limit, motivation omitted when the job text gives nothing, fallback on a failing paragraph, gap never mentioned, DRAFT label present.

---

### PIECE 3.8 - `draft_answers.py` (requirement: drafts for free-text questions, never for personal declarations)

**Purpose.** `draft_answers(questions, master, evidence_plan, job, generate) -> list` for application questions such as "Why do you want to work here?", "Describe a time you worked in a team", "What interests you about this role?" (word limits are often given: parse `max 250 words`, `up to 500 words`, `300 characters`).

**Hard rule: some questions are never drafted.** Detect and mark as `answer_yourself` (no draft text) any question about: right to work / visa / sponsorship; criminal convictions; disability, health or adjustments; gender, ethnicity, sexuality, religion, age, socioeconomic background (diversity monitoring); nationality; salary expectations; declarations ("I confirm that..."); references; consent and data protection; notice period / start date. Keep these patterns in a list at the top and test them.

**For the others:** a competency question (STAR style: Situation, Task, Action, Result) uses **one chosen fact (or two) and asks the model to structure it into STAR without adding anything**; word limit enforced by code; every draft passes the truth check; every draft is labelled `DRAFT: edit before use`.

**Output per question:** `{"question", "kind": "draft"|"answer_yourself", "text", "fact_ids", "word_limit", "word_count", "checked_ok", "notes"}`.

**Selftest:** at least 14 asserts: each protected pattern, word-limit parsing (three phrasings), STAR draft from a fake generator, over-limit trimming, truth-check fail fallback.

---

### PIECE 3.9 - `export_docs.py` (requirement: get Word and text files out)

**Purpose.** `export_cv_docx(cv, path)`, `export_letter_docx(letter, personal, job, path)`, `export_text(...)`.

**Rules:** **ATS-friendly formatting**: a single column; no tables, text boxes, images or headers/footers for content; standard heading names; a plain font (Arial or Calibri, 10-11 pt); margins 2 cm; bullets with real list style; dates right-aligned using a tab stop (not a table); name as the first line. Document properties: title = `Name - CV - Company - Role`; author = my name; no comments or hidden text. File names: `YYYY-MM-DD_Company_Role_CV.docx` with unsafe characters removed and a length limit. **Never overwrite** an existing file: add `_v2`, `_v3`. A `DRAFT` watermark is **not** put in the file; the file is only produced for an approved version unless `--allow-draft` is passed.

**Allowed library:** `python-docx` (give the install line).

**Demo:** writes a fake CV and letter into `out/` and reads them back to print their text. **Selftest:** at least 10 asserts by **re-opening the generated .docx**: no tables, bullets present, heading order, file naming and collision handling, property title.

---

### PIECE 3.10 - `document_versions.py` (requirement: remember every version and spot stale ones)

**Purpose.** A small store in `documents.sqlite`.

**Table:** `documents(doc_id INTEGER PRIMARY KEY, merged_id TEXT, kind TEXT, version INTEGER, content TEXT, created_on TEXT, master_hash TEXT, job_hash TEXT, truth_ok INTEGER, approved INTEGER, approved_on TEXT, exported_path TEXT, note TEXT)` (`kind` is `cv`, `cover_letter` or `answers`; `content` is JSON).

**Functions:** `save_version(...)` (version = previous + 1 per merged_id and kind), `latest(conn, merged_id, kind)`, `history(...)`, `approve(conn, doc_id)` (**refuses** if `truth_ok` is 0), `is_stale(conn, doc_id, current_master_hash, current_job_hash) -> (bool, reason)` (stale if my master profile changed, or the job text changed since), `diff_text(old, new)` (a readable line diff using `difflib`), `mark_exported(conn, doc_id, path)`.

**Selftest:** at least 10 asserts: auto-increment versions, approval blocked on failed truth check, staleness on each change, history order, diff output.

---

### PIECE 3.11 - `page_tailor.py` (requirement: the page where I tailor one application)

**Streamlit page. Stand-alone. One page, one requirement. NOT an app: no menu, no navigation, no other pages.**

**Important: this is an interface piece.** Pieces 3.3 to 3.10 are separate files that this page does **not** import. This page therefore contains **simple stand-in functions** for them (marked `# STAND-IN for piece 3.x: replace with the real piece when connected`), which work on the fake demo data: a trivial requirement splitter, a keyword matcher, a verbatim CV builder, a template letter with a fake generator, a minimal truth check (numbers and names only), a tiny version list in session state. **Do not re-implement the real logic of 3.3 to 3.10 here.** The job of this page is the screen, the flow and the approval rule.

**Page flow (the whole page, nothing else):**
1. Banner and "what this piece does" expander.
2. **Pick a job:** a select box of demo shortlisted jobs (from fake `shortlist.sqlite`), showing company, title, deadline with a days-left badge, and a clear **"snippet only: the full text is not fetched yet"** warning if the description is short (the page then stops: tailoring needs the full text).
3. **Requirements panel:** the extracted requirements, each with its quote; a coloured list: **met** (a matching fact exists), **gap** (no fact), **do not claim** (`never_claim`).
4. **Evidence plan:** the facts chosen, with the reason each was chosen, and a checkbox to include/exclude each.
5. **Generate** button -> the CV and cover letter drafts, side by side with the master profile text where bullets came from; **every bullet and paragraph shows its fact ids** (small grey text), and a click shows the source fact.
6. **Truth check panel:** green "all checks passed" or red list of violations, each next to the offending text; **the Approve button is disabled while any violation exists**; warnings are shown in amber.
7. **Edit boxes** for any text; an edit re-runs the truth check immediately; edited text that introduces a new number or name is flagged.
8. **Application questions:** a box to paste questions; protected questions show a red "answer yourself" card; the others show draft answers with word counts against the limit.
9. **Approve and export** (stand-in): enabled only when no violations remain; shows a list of what would be written.
10. A **version list** (stand-in) with "this version is out of date because your profile changed" labels.

**Selftest:** the approval rule as a pure function `can_approve(violations, stale, snippet_only) -> (bool, reason)` with at least 8 asserts.

---

## 3. FINISHING CHECKLIST FOR EVERY CHAPTER 3 REPLY (read before sending each reply)

- [ ] **One piece only**, in one file (two at most), with the header block naming the piece ID and requirement?
- [ ] Runs alone with `--demo` and `--selftest`, on fake data only?
- [ ] No app: no menu, no navigation, no framework, **no imports of other pieces**, no shared base code, no "CV generator product", no tying together?
- [ ] No invented facts possible: every generated sentence carries `fact_ids` and passes the truth check?
- [ ] No API key, provider or model name in the code (except the adapter's environment-variable names)?
- [ ] Everything labelled DRAFT and needing my approval; nothing sent anywhere?
- [ ] Unknown values `_unknown_`, dates ISO, British English, no secrets, no real personal data?
- [ ] "What I should see", "Assumptions", "Suggestions (not built)", "Integration notes" present?
- [ ] Stopped at the end and waited for "next"?

**One more time: INDIVIDUAL PIECES, ONE FILE THAT RUNS ALONE, LABELLED WITH ITS REQUIREMENT. NOT AN APP. NO TYING TOGETHER.**

Start with **Piece 3.1** when I say "start".
