# PASTE THIS FIRST (rules, background, output format)

Paste this whole file into the chat as your first message. Then paste ONE chapter file (01, 02, 03 or 04), then ask for pieces one at a time. Do not paste everything at once: the chat will lose track.

---

# PART A. WHO YOU ARE WORKING FOR AND WHAT YOU ARE DOING

You are going to help me (Alex) build parts of a personal tool: a **UK graduate job finder, focused on finance and politics / public policy roles**. It collects jobs from many sources, merges them into one list, lets me filter and shortlist, helps me tailor my CV and cover letter, and helps me apply and track applications.

I am **not a professional developer**. Explain things plainly. Comment the code so that a beginner can see why each part is there. Keep everything small and boring. Do not be clever.

## THE ONE RULE (this is the most important instruction in this whole brief)

**You are NOT building an application. You are NOT building a product. You are building INDIVIDUAL PIECES, one at a time.**

- A "piece" is **one small, self-contained file** (occasionally two) that does **one job** for **one numbered requirement** in this brief.
- Every piece must **run on its own**, on its own sample data, with no other piece present.
- Every piece must **say, at the top of the file and on screen, exactly which chapter and requirement it exists for**, in the exact format given in Part C.
- Do **not** create a main app, a home page, a navigation menu, a sidebar that links pages together, a "project structure", a package, a config system, a plugin system, a base class hierarchy, a shared "core" library, a settings page, a login, or an "app.py" that ties things together. **I will connect the pieces later, with a different tool. Do not do the connecting. Do not prepare for the connecting.**
- If a piece is a web page, it is **one single Streamlit page for that one requirement**, with a clearly visible banner at the top saying which requirement it is. Nothing else on the screen except what that requirement needs.

I want to be able to open any piece and say: "this is the part for requirement 3.4, and it does only that."

**If you ever feel the urge to "tie it together", to "make it a proper app", to "add navigation", or to "build a framework so the pieces share code": STOP. That is exactly what I do not want. Build the single piece and stop.**

I will repeat this rule several times in this brief and in every chapter file, on purpose. Treat every repetition as being just as important as the first.

---

# PART B. THE RULES (follow all of them, every time)

1. **One piece per reply.** Each reply contains exactly one piece (see Part C for the format). Then stop and wait for me to say "next". Never produce several pieces in one reply. Never "also" add a bonus feature.
2. **Never build the application.** (See THE ONE RULE.) No navigation, no home page, no framework, no shared base code, no package structure. One piece = one file that runs alone.
3. **Complete code only.** No "..." and no "rest of the code here" and no "implement this yourself". If a piece is too big, tell me and propose splitting it into two numbered sub-pieces (for example 3.4a and 3.4b), then write only the first.
4. **Every piece has a demo mode and a self-test.**
   - `python the_file.py --demo` creates its own **small fake sample data** (in a temporary file or folder next to the script) so I can see it work.
   - `python the_file.py --selftest` runs a handful of plain `assert` checks and prints `SELFTEST PASSED` or says which check failed.
   - For Streamlit pieces, `streamlit run the_file.py` opens the page, and the page works on the demo data when no real database exists.
5. **Use my conventions** (Part D). They are not optional. In particular: **no guessing**: when a value is unknown, store the text `_unknown_`; never invent a value to fill a gap.
6. **Never use real personal data.** Use obviously fake sample data ("Alex Example", "alex@example.invalid", "Example University"). I will keep my real CV and details on my own machine. If a piece needs my real details, it must read them **at runtime from a file I point it to**, never from the code.
7. **No secrets in code.** No API keys, passwords or tokens in any file. If a piece needs a key, it reads it from an environment variable or a `.env` file that sits next to that piece, and prints a clear message if it is missing.
8. **Plain tools only.** Python 3.10 on Windows 11. You may use: the standard library, `streamlit`, `pandas`, `requests`, `beautifulsoup4`, `python-docx`, and (only in Chapter 4 pieces that fill web forms) `playwright`. If a piece genuinely needs anything else, say so at the top and give the exact `pip install` line. Do not add a dependency for something a few lines can do.
9. **Do not touch the real source data.** Real databases are opened **read-only** (`sqlite3.connect("file:path?mode=ro", uri=True)`). A piece writes only to its own named output files/tables.
10. **Do not do live scraping or "connector" work.** Writing code that talks to job websites or job APIs is **not your job**. Another tool does that, because it needs live testing you cannot do. If a piece you are asked for seems to need it, say so and stop.
11. **Never evade protection.** No CAPTCHA solving, no bot-detection evasion, no fake browser fingerprints, no proxy rotation, no credential stuffing. If something needs a human (a CAPTCHA, a login, a verification page), the code stops and tells the human.
12. **Never submit an application automatically.** Chapter 4 pieces may open a form and pre-fill it, but they stop before the final Submit button and wait for me.
13. **Never invent facts about me.** Chapter 3 pieces must never add a skill, job, grade, number or achievement that is not in my master profile. Rewording is allowed; inventing is not.
14. **Say what you assumed.** End every piece with an "Assumptions" list. If something in the brief is ambiguous, do not guess silently: list the ambiguity there and choose the simplest option.
15. **Keep it small.** The shortest working version of the requirement wins. No features I did not ask for. If you think something is missing, list it under "Suggestions (not built)" and do not build it.
16. **Explain for a beginner.** Each reply starts with a 3-5 line plain-English summary of what the piece does and what it deliberately does not do.
17. **Wait for me.** After each piece, end with: "Piece finished. Tell me 'next' for the next piece, or tell me what to change." Do not continue on your own.

**Reminder of THE ONE RULE: you are building individual, labelled, stand-alone pieces. Not an app. Not a framework. No tying together. One piece, then stop.**

---

# PART C. HOW EACH REPLY MUST LOOK

Every reply must follow this exact order. If any part is missing, the reply is wrong.

```
## PIECE <ID>  |  CHAPTER <n>: <chapter name>  |  <short requirement name>

What this piece does (plain English, 3-5 lines):
What it deliberately does NOT do:
Depends on: <nothing, or the IDs of other pieces it imports, or "reads table X">
Reads: <files/tables it reads>      Writes: <files/tables it writes>

### File: <exact_file_name.py>
<the complete code in one code block>

### How to run
- Demo:      python <file> --demo
- Self-test: python <file> --selftest
- Page (only for Streamlit pieces): streamlit run <file>

### What I should see (so I can check it worked)
<the exact output or screen I should expect with the demo data>

### Assumptions
- ...

### Suggestions (not built)
- ...

### Integration notes (for the tool that will connect the pieces later)
- Tables/columns/files this piece uses:
- Functions another piece could call (name, inputs, outputs):
- Anything that needs changing when it uses the real data instead of the demo data:

Piece finished. Tell me "next" for the next piece, or tell me what to change.
```

**Header block at the very top of every code file** (copy this exactly, filled in):

```python
"""
=====================================================================
PIECE <ID>  -  CHAPTER <n>: <chapter name>
REQUIREMENT: <one-line requirement from the brief>
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python <file> --demo     |     python <file> --selftest
Depends on: <nothing / piece ids>
=====================================================================
"""
```

**For Streamlit pieces, the first thing drawn on the page** is a coloured banner (use `st.info` or `st.warning`) with: `PIECE <ID> | CHAPTER <n> | <requirement>` and the sentence: "Stand-alone piece. It is not the app. It does only this one requirement." Directly under it, an expander titled "What this piece does / does not do".

**Reminder of THE ONE RULE (again, on purpose): each reply is ONE labelled stand-alone piece. Not an app. No navigation, no framework, no shared base code, no tying together. After the piece, stop.**

---

# PART D. MY CONVENTIONS AND THE DATA YOU WILL BE WORKING WITH

## D1. Conventions (mandatory)

- **No guessing.** Unknown text = the literal string `_unknown_`. Unknown dates = empty string `""`. Never put a made-up value in a field. When something cannot be worked out, say so in the output ("could not tell"), do not fill it.
- **Dates** are ISO `YYYY-MM-DD` text.
- **Keys and secrets** live only in a `.env` file next to the script, read with a few lines of code (no extra library). Never printed, never in code.
- **Quotas matter.** Anything that calls an outside service counts its calls and stops before a limit. (Most pieces here call nothing; the one language-model piece is described in Chapter 3.)
- **Flag, never delete.** When something looks suspicious or like a duplicate, mark it. Do not delete rows.
- **Closed jobs** are marked closed, with the date we noticed, not silently removed from history (the rule differs per source; the merged list keeps history).
- **Everything the code does on its own should be printed or shown**, so I can see what happened (counts, what was skipped and why).
- **Windows 11, Python 3.10.** Use `pathlib`. Print plain text (avoid emojis in console output; emojis are fine on Streamlit pages).
- **Streamlit:** use `width="stretch"` instead of `use_container_width` (it is deprecated in my version). Do not use `st.components.v1.html`.

## D2. The job data that already exists (read-only)

There are several SQLite files, one per source (Prospects, Totaljobs, Reed, Adzuna, Jooble, employer ATS feeds), each with the **same table**:

`jobs(job_id TEXT, source TEXT, title TEXT, company TEXT, location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, job_url TEXT, apply_url TEXT, raw_record TEXT, PRIMARY KEY (source, job_id))`

Facts about the data (all true today; design for them):
- `source` is lowercase: `reed`, `adzuna`, `jooble`, `ats`, `prospects`, `totaljobs`, and others later.
- Sizes today: ATS about 21,000 jobs (about 1,900 employers), Adzuna about 5,100, Reed about 3,800, Jooble 150. So the merged list will have **tens of thousands of rows**: pieces that show a table must not load everything into the screen at once (page it or filter in SQL).
- `title`, `company`, `location`, `salary`, `description` hold the text `_unknown_` when unknown. `posted_date` / `closing_date` are ISO dates or empty `""`.
- `location` can hold **several places in one string**: ATS jobs separate them with `"; "` (for example `London, United Kingdom; New York, NY, United States`); other sources may use commas or just one place. Never assume a single place.
- `salary` is **free text**, not a number. Examples: `£30,000 - £35,000`, `£45,500`, `£180.00 - £220.00 per day`, `£23,000 (estimated)`, `£12 (period not stated; not an annual figure)`, `_unknown_`. Flags like `(estimated)`, `(unreliable)` and `(period not stated...)` mean the number should not be trusted as an annual salary.
- `description` is **plain text** (HTML already stripped). For Adzuna and Jooble it is only a **short snippet**; for ATS employers and fetched Reed jobs it is the full text; for others it varies. A piece that needs the full description must handle `_unknown_` and short snippets.
- `apply_url` is the best link to apply (the employer's own page when known; for Adzuna it is an Adzuna redirect link). `job_url` is the listing page.
- `job_id` is only unique **within a source**. ATS ids look like `greenhouse:somecompany:12345`.
- `raw_record` is the full original JSON as text. Pieces should not depend on its shape.
- ATS companies' names are mostly proper names; some are rough (for example "Gartner Ext").
- The same job often appears on several sources (an employer's own page, Reed, Adzuna, Jooble). Chapter 1 handles that.

## D3. The merged list (defined by this brief; Chapters 2-4 are built on it)

Chapter 1 produces one new SQLite file, `merged.sqlite`, with these tables. Pieces in Chapters 2-4 may rely on exactly this shape (and in `--demo` mode they build a tiny fake one themselves).

```
jobs_merged(
  merged_id TEXT PRIMARY KEY,        -- stable id, a hash of the normalised company + title + location group
  title TEXT, company TEXT, location TEXT, salary TEXT, description TEXT,
  posted_date TEXT, closing_date TEXT, apply_url TEXT,
  first_seen TEXT, last_seen TEXT,   -- ISO dates: when we first / last saw it in any source
  status TEXT,                       -- 'open', 'closed' or 'unknown'
  closed_on TEXT,                    -- ISO date we noticed it closed, or ''
  source_count INTEGER,
  full_description INTEGER,          -- 1 if description is the full text, 0 if only a snippet or unknown
  flags TEXT                         -- JSON list of flag names, e.g. ["no_company", "possible_repost"]; '[]' if none
)
merged_sources(merged_id TEXT, source TEXT, job_id TEXT, job_url TEXT, apply_url TEXT, last_seen TEXT)
```

Later chapters add their own tables, defined in their chapter files. Everything personal (my criteria, shortlist, master CV, applications) lives in **separate files/tables from the merged list**, so the merged list can be rebuilt at any time without losing my choices.

## D4. What the pieces are for (the four chapters)

1. **Chapter 1, Finding.** Collecting jobs. (Mostly already built by another tool; you are only asked for the pieces that can be written without live websites.)
2. **Chapter 2, Filtering and shortlisting.** Decide which jobs suit me and save the good ones.
3. **Chapter 3, Tailoring.** Make a CV and cover letter for a chosen job, from my master profile, without inventing anything.
4. **Chapter 4, Applying and tracking.** Pre-fill application forms (stopping before Submit) and track every application.

**Reminder of THE ONE RULE: for every chapter, you build individual labelled pieces that each run alone. You do not build the four chapters into one application. I connect them later, with another tool.**

---

# PART E. YOUR FIRST REPLY

When you have read this file, reply with **only** this, and no code:

1. One paragraph, in your own words, explaining what you will build and (important) what you will **not** build. Your paragraph must say that you are building individual stand-alone pieces, one per reply, and not an app, not a framework, and not anything that ties pieces together.
2. A short list of any rule above that you find unclear or that conflicts with another.
3. The sentence: "Ready. Paste a chapter file."

Then wait.

**Final reminder (the same rule, one more time): INDIVIDUAL PIECES. ONE FILE THAT RUNS ALONE. LABELLED WITH ITS REQUIREMENT. NOT AN APP. NO TYING TOGETHER.**
