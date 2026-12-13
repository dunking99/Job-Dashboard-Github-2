Part 2 of 5. Work in site-scraping-scripts-v2/apply/. Build only this part, then stop.

I've uploaded questions.csv: about 1,000 real question
wordings from employer application forms (label, kind, required, options,
number of jobs). Your copy of apply.sqlite is empty, so this is your real data.

## First: undo part of your last round
You changed more than I asked. Put the current_employer, current_title and
available_from rules back to how they were before that round, so that
"When are you available to start?", "What is your earliest possible start
date?" and "Who is your current employer?" are filled again. Keep your email,
Visa-company, adjustments and notice-period fixes.

## Part 2: answer store and matching
The aim: I answer something once, and the filler gets it right however a form
words it. A wrong answer is far worse than a blank.

1. Store FACTS about the applicant, not Yes/No replies to wordings. The same
   fact can need opposite replies. With "right to work in the UK: yes" and
   "needs sponsorship: no", "Do you require sponsorship?" is No, but "Do you
   have the right to work in the UK without sponsorship?" is Yes. Today that
   second one gets "No". "For which countries do you have the right to
   work...?" is not a Yes/No question.
2. Facts include right to work and visa need for UK, EU and US separately,
   plus the personal and equality questions you see in the file. Sensitive and
   legal questions are never guessed: stored value or blank.
3. A new wording can be linked to a known fact: suggest the closest known one
   ("same as this?"), remember my choice, and let me link or unlink by hand.
   No AI.
4. Answers specific to one employer ("Why us?") are never reused for another.
5. Dropdowns: exact match, then an explicit synonym list, otherwise blank.
6. Every answer carries a short tag: stored / past / guess / blank. Anything
   left blank can be listed in one place.
7. A page in desk.py ("About me") to view and edit all facts and links.
   Same style of server as the rest: standard library, 127.0.0.1. Light theme,
   not plain default browser styling.
8. One matcher only. apply.py and fillers/engine.py currently have separate,
   overlapping rule lists; merge them.

## Keep working
- apply.answer_for(c, me, key, company, field, label, kind) still returns
  (answer, source), and engine, desk, todo and status all use the same logic.
- Existing applicant.json keys and the existing tables in apply.sqlite stay
  valid. New tables are fine. Never drop or delete existing rows.
- Declarations and signatures are never ticked automatically.
- No new dependencies, no network calls, no form submitting.

## Proof
- Run every wording in questions.csv through old and new code with a made-up
  applicant, and show me what changed: counts, plus each wording that went
  from filled to blank or changed meaning. Read that list yourself and fix
  what is wrong before reporting.
- Tests that fail without your change. Show the real output.
- Don't commit apply.sqlite or questions.csv.
- Say what you did not test. List any extra ideas separately.

Later parts, so you can design for them (don't build them): 3 finding the real
application link behind job-board listings; 4 deciding whether a cover letter
is needed, and drafting it; 5 one filling engine for all platforms, a record of
every fill, a background queue, and the apply buttons and lists.
