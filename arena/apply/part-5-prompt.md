Part 5a: one filling engine, a record of every fill, and an "at a glance" page.
Continue on your branch, build only this, then stop. Part 5b (next message) adds
the background queue, buttons and lists, and will be built on what you make here.

Don't change the answer matching, resolve_portals.py or cover_letter.py. I know of
faults there and will fix them myself; their function names will stay.

## 1. One engine

Greenhouse is filled by its own code (apply.cmd_fill + gh_fill_one); everything
else goes through fillers/engine.py. Move Greenhouse onto the engine so it gets the
same closed-job check, waits, stops and record. It is the only filler proven on a
real form, so lose nothing it does now: searchable drop-downs, the location picker,
tick-box lists, file upload. Prove that with the same local form filled by the old
code and the new, values compared.

## 2. A call 5b can use

fill_job(key, ...) -> result, with `apply.py fill` as a thin wrapper round it.
The result says: one status (ready_to_submit / needs_you / closed / stuck /
error), a plain reason, the page it reached, and what was filled and left. A caller
must never have to read printed text to know what happened.

It takes a "watch" choice:

| Situation | watch on | watch off |
|---|---|---|
| robot check, email or text code | wait for me | return needs_you at once |
| sign-in with a Keychain password | sign in | sign in |
| no account | create only if allowed (--create-account) | return needs_you |
| required question with no answer | fill the rest, stop before Next | same |
| page doesn't change after Next | stuck, with the page number | same |
| closed job | closed, nothing typed | same |
| review / submit page | stop | stop |

Anything unexpected ends in stuck or error with a screenshot, never a silent
success. With watch off, a tab that needs me stays open so I can carry on in it.

## 3. The fill record

A new table in apply.sqlite, one row per box per run: job, date and time, page,
question, the value, where it came from (stored / past / guess / blank), required.
- The value is what is IN the box, read back from the page after filling, not what
  we meant to type. A box that didn't take it is blank, with why.
- Earlier runs are kept: this is my dated copy of what went in.
- Passwords and codes are never recorded or printed.

## 4. CV and cover letter

- Upload that job's tailored CV (cv_render.py), not applicant.json's cv_file. Say
  if it is more than one page.
- Use cover_need, is_letter_approved and letter_pdf. Approved letter: upload the
  PDF or paste the text. Needed but not approved: leave the box, return needs_you
  saying so. Optional: leave it and list it.
- Running again after I approve (or change) the letter puts the new one in, even if
  its page was already passed.
- Don't call the AI from the filler.

## 5. At a glance

A page in desk.py for a job's latest fill: blanks and guesses first, then
everything by page, with the status, the reason, and which CV and letter went in.
Link older runs. The Desk's existing fill button keeps working and lands here.

## Hard rules

- Nothing ever presses Submit, Apply, Send or Finish on an application. (Opening a
  form with its "Apply" button is fine, as now.) Greenhouse now runs through a loop
  that presses Next, so test this specifically.
- Declarations and signatures are never ticked.
- Don't type into or upload to any live employer form. Test with local HTML forms
  in a real headless browser, made-up details, temporary copies of the databases,
  and no real applicant.json or me/ files.

## Proof

Run the local forms through the real engine (not a faked page object): one page,
several pages, sign-in, robot check, closed job, a page that won't advance, and a
submit button that records whether it was ever clicked. Show real output and say
what you couldn't test.
