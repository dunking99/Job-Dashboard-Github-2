# How `GLM 5.3 Flash - master_profile.py` works

Plain-English guide to piece 3.1 (Chapter 3, Tailoring). The Python file itself is untouched. Line numbers refer to that file.

## 1. What it is, in one paragraph

It is a **notebook of true facts about you**, stored as one JSON file. Every fact is one short sentence with an ID (like `exp1.f2`). Later pieces (CV writer, cover letter writer, truth checker) are only allowed to use sentences that point back to these IDs. So this piece does three jobs:

1. **Holds** your facts in a fixed format.
2. **Checks** the file and says in plain English what is wrong.
3. **Gives you a web page** (Streamlit) to edit the facts without touching JSON.

It does not write any CV or letter, and it does not talk to any other piece or send anything anywhere.

## 2. Three ways to run it

| Command | What happens |
| --- | --- |
| `python master_profile.py --demo` | Creates `master_profile_demo.json` (fake data) if missing, prints its hash, the validation messages, the fact IDs, then breaks a copy on purpose to show the warnings working |
| `python master_profile.py --selftest` | Runs 15 automatic checks, prints `SELFTEST PASSED` or stops with the failing check number |
| `streamlit run master_profile.py` | Opens the editing page in your browser |

The switch is at the bottom of the file (lines 611-617): `--demo`, then `--selftest`, otherwise the page.

## 3. The shape of the data

The profile is one JSON object. Think of it as a CV broken into the smallest pieces possible.

```
profile
├── version              (1; stored but not used for anything yet)
├── personal             name, email, phone, location, availability, links
├── education     [ entry, entry ... ]
├── experience    [ entry ... ]
├── projects      [ entry ... ]
├── awards        [ entry ... ]
├── extracurricular [ entry ... ]
├── skills        [ {name, evidence_fact_ids, level_note} ]
├── languages     [ {language, level} ]
├── writing_style {tone, avoid_phrases, sentence_length}
├── never_claim   [ things you do NOT have, e.g. "CFA" ]
└── protected_fields ["personal"]   (stored but not used yet)
```

**An entry** (one job, one degree, one prize) has an `id`, a role and organisation (education has institution, degree, grade instead), `start` and `end` dates (`YYYY-MM`, or empty for "still going"), and a list of **facts**.

**A fact** has:

| Field | Meaning | Example |
| --- | --- | --- |
| `id` | Permanent name | `exp1.f2` |
| `text` | One checkable sentence | "Built an Excel model comparing council house building programmes." |
| `tags` | Topics, for matching to a job ad later | `excel`, `policy` |
| `numbers` | Every figure in the sentence, listed separately so an invented number can be spotted later | `["3", "12"]` |

**ID shape** (line 36): letters, a number, then optionally `.f` and a number. So `exp1` is an entry and `exp1.f2` is a fact inside it.

**Skills must have proof.** A skill is just a name plus a list of fact IDs that back it up. "Excel" points at `exp1.f2` and `ec1.f1`. A skill with no evidence is flagged.

The fake sample person is `SAMPLE_PROFILE` (lines 41-140): "Alex Example", obviously invented. The code never holds your real details; your real profile is meant to be a separate JSON file.

## 4. The functions, one by one

All of these are pure Python with no Streamlit in them (lines 146-325), so another piece could reuse the ideas.

| Function | What it does |
| --- | --- |
| `load_master(path)` | Reads a profile JSON. Returns `None` if the file does not exist |
| `save_master(d, path)` | **Safe save**: writes to `file.json.tmp` first, then swaps it over the real file in one step. If the power dies mid-save, the old file survives |
| `next_entry_id(d, section)` | Makes a new entry ID like `experience3`. Looks at the highest number used anywhere in the document and adds 1, so a deleted ID is **never reused** |
| `next_fact_id(d, entry_id)` | Same idea for a new fact ID, e.g. `exp1.f4` |
| `entry_label` / `entry_role` / `entry_org` | Turn an entry into a readable label such as "Example Think Tank - Summer Intern". Education uses institution and degree; the others use organisation and role |
| `all_facts(d)` | Flattens the whole profile into one lookup of `fact id -> fact + where it sits` (section, entry, role, organisation, dates, grade). The later truth checker uses that context to decide whether a name or date in a draft is allowed |
| `profile_hash(d)` | A 16-character fingerprint of the whole profile. Change any fact and it changes. Piece 3.10 will use this to notice that a saved CV is out of date |
| `validate_master(d)` | The checker, described next |
| `hard_errors(msgs)` | Keeps only the messages starting `ERROR` |

## 5. The checker (`validate_master`)

It returns a list of plain-English messages. Two levels:

- **ERROR** = blocks saving.
- **WARNING** = allowed, shown in amber.

| Problem | Level |
| --- | --- |
| A whole section is missing | ERROR |
| Name empty, or email has no `@` | ERROR |
| Entry or fact with no ID | ERROR |
| Duplicate ID anywhere in the document | ERROR |
| Date not in `YYYY-MM` form (e.g. "Sept 2024") | ERROR |
| Fact with no text | ERROR |
| Skill with no name | ERROR |
| Skill points at a fact ID that does not exist | ERROR |
| Entry has no facts ("nothing can be quoted from it") | WARNING |
| Fact ID does not start with its entry ID | WARNING |
| Text contains a digit but the `numbers` list is empty | WARNING |
| `numbers` lists a figure that is not in the text | WARNING |
| Skill has no evidence ("will not be used in documents") | WARNING |
| Link without a label, language without a name, `never_claim` empty | WARNING |

## 6. The editing page (`page()`)

Streamlit is only imported inside this function, so `--demo` and `--selftest` work without it installed.

From top to bottom the page shows:

1. A blue box saying this is one stand-alone piece, plus two explanation panels ("What this piece does / does not do", "Why facts, and why ids") and the sample JSON.
2. **Personal details**: text boxes. Links are typed one per line as `label | url`.
3. **Five sections** (education, experience, projects, awards, extracurricular). Each has:
   - A picker plus **Add entry**, **Delete entry**, **Move up** buttons.
   - Boxes for role, organisation, dates.
   - A **facts box, one fact per line**: `fact text | tag, tag | number, number`. Whatever you type here is parsed back into proper fact records each time the page refreshes. Existing lines keep their IDs by position; extra lines get fresh IDs.
4. **Skills** (`name | fact ids | level note`), **Languages** (`language | level`), **Writing style and never_claim**.
5. **Checks**: every message from the checker, red for errors, amber for warnings, green if none.
6. Buttons: **Save** (disabled while any ERROR exists), **Load sample (fake data)**, **New empty profile**, **Download JSON**, **Upload a profile JSON** (rejected if it has errors; a broken file shows a message instead of crashing).
7. The current profile hash at the bottom.

The profile lives in `st.session_state` while you edit, so nothing reaches disk until you press Save.

## 7. The 15 self-tests

Each one builds a damaged copy of the sample and confirms the checker notices.

| # | Checks that... |
| --- | --- |
| 1 | The clean sample has no errors |
| 2 | Save then load gives back an identical profile |
| 3-4 | `all_facts` finds every fact and attaches its context and numbers |
| 5-6 | Duplicate entry ID / fact ID is an ERROR |
| 7-8 | Skill without proof warns; skill pointing at a missing fact is an ERROR |
| 9-10 | Missing or wrong `numbers` list warns |
| 11-12 | Bad date format and empty name are ERRORs |
| 13-14 | Hash changes when a fact changes, and stays the same for identical content |
| 15 | After deleting `exp2`, the ID `exp2` is never offered again |

## 8. Things I noticed while reading (not changed, just so you know)

These are observations from reading the code, not from running it.

1. **It never touches the real profile file.** `REAL_PROFILE` (line 22) is defined but unused. The page loads from and saves to `master_profile_demo.json` only (lines 452, 579). So at present it edits the demo file, not a separate real one.
2. **Two new facts added in one edit can get the same ID.** `next_fact_id` looks at the saved profile, and new facts are only added to it after the loop finishes (lines 518-530). If you type two new lines at once, both may get the same ID, which then shows as a "duplicate fact id" ERROR. Adding one at a time avoids it. I have not run this to confirm.
3. **Facts keep their ID by line position.** If you delete a line in the middle of the facts box, the lines below take the IDs of the lines above them. Anything that referenced the old IDs (such as a skill's evidence) would then point at the wrong fact.
4. **Skill IDs are renumbered** (`sk1`, `sk2`...) every time the page refreshes, so they are not stable. Skills are not checked for duplicate IDs anyway.
5. **Stored but unused:** `version`, `protected_fields`, and the `seen_texts` variable inside the checker (line 294). `never_claim` is not yet compared against skills or facts; that is presumably the truth checker's job later.
6. **Not checked:** an end date earlier than the start date. The block at lines 276-277 is an empty `pass`.
7. **Move up** exists but there is no Move down.
8. The tidy-up of `numbers` is only a text match: it checks the figure appears in the sentence, not that it is a sensible figure.
