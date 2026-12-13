"""
=====================================================================
PIECE 3.5  -  CHAPTER 3: TAILORING
REQUIREMENT: arrange my chosen facts into a one-to-two page CV structure
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python build_cv.py --demo     |     python build_cv.py --selftest
Depends on: nothing (takes the evidence plan and the master profile as arguments)
=====================================================================

UK CV conventions this piece follows (they are deliberate, not accidents):
  * reverse chronological order, newest first;
  * no photo, no date of birth, no marital status, no full address (town only);
  * one page for a student or graduate, two pages at the very most;
  * default section order: Profile (optional, only restates facts), Education,
    Experience, Projects, Skills, Awards and activities, Languages;
  * every bullet must be able to name the fact ids it came from;
  * British spelling, bullet starts with a strong verb, no first-person pronouns.
LINE ESTIMATE: a bullet is counted as 1 line plus 1 extra line for every
`chars_per_line` characters (default 95 characters of Arial 10pt on A4 with
2 cm margins). This is an estimate, so the budget is a target, not a guarantee.
"""

import json
import math
import re
import sys

LINE_BUDGET = 48          # lines for one page
CHARS_PER_LINE = 95       # documented estimate, see the note at the top

SECTION_ORDER = ["Profile", "Education", "Experience", "Projects", "Skills",
                 "Awards and activities", "Languages"]
# Which sections may be trimmed first when the CV is too long (1 = first to go).
TRIM_PRIORITY = {"Awards and activities": 1, "Languages": 1, "Projects": 2,
                 "Experience": 3, "Skills": 3, "Profile": 4, "Education": 4}

SECTION_FIELDS = {
    "education": ("institution", "degree"),
    "experience": ("organisation", "role"),
    "projects": ("organisation", "role"),
    "awards": ("organisation", "role"),
    "extracurricular": ("organisation", "role"),
}
SECTION_HEADING = {"education": "Education", "experience": "Experience", "projects": "Projects",
                   "awards": "Awards and activities", "extracurricular": "Awards and activities"}

# A short safe list of capitalised words that are not claims about me.
SAFE_WORDS = {
    "uk", "united kingdom", "britain", "british", "england", "scotland", "wales",
    "northern ireland", "london", "europe", "eu", "gcse", "a-level", "a-levels", "btec",
    "cv", "i", "dear", "yours", "hiring manager", "january", "february", "march", "april",
    "may", "june", "july", "august", "september", "october", "november", "december",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "present",
}

_NUM_RE = re.compile(r"\d:\d|£?\d[\d,]*(?:\.\d+)?%?")
_NAME_RE = re.compile(r"[A-Z][A-Za-z&'\-]*(?:\s+[A-Z][A-Za-z&'\-]*)*")


# ---------------------------------------------------------------------------
# Helpers (own copies, because pieces must not import each other)
# ---------------------------------------------------------------------------
def _all_facts(master):
    """Own copy of the master-profile helper so this file stands alone."""
    out = {}
    for sec, (org_field, role_field) in SECTION_FIELDS.items():
        for e in master.get(sec, []):
            label = "%s - %s" % (e.get(org_field, "_unknown_"), e.get(role_field, "_unknown_"))
            for f in e.get("facts", []):
                out[f.get("id", "")] = {
                    "id": f.get("id", ""), "text": f.get("text", ""),
                    "tags": list(f.get("tags", [])), "numbers": [str(n) for n in f.get("numbers", [])],
                    "section": sec, "entry_id": e.get("id", ""), "entry_label": label,
                    "organisation": e.get(org_field, ""), "role": e.get(role_field, ""),
                    "grade": e.get("grade", ""), "start": e.get("start", ""), "end": e.get("end", ""),
                }
    return out


def _evidenced_skills(master):
    return [s for s in master.get("skills", [])
            if [x for x in s.get("evidence_fact_ids", []) if str(x).strip()]]


def date_label(start, end):
    if start and end:
        return "%s - %s" % (start, end)
    if start:
        return "%s - present" % start
    return end or "_unknown_"


def _key_for_sort(entry):
    """Newest first. An open-ended entry (no end date) counts as newest."""
    end = entry.get("end", "")
    return end if end else "9999-99"


def _numbers_in(text):
    out = []
    for m in _NUM_RE.findall(text or ""):
        out.append(m.replace("£", "").replace(",", "").replace("%", "").strip())
    return [n for n in out if n]


def _names_in(text):
    """Capitalised phrases, skipping the first word of a sentence (which is
    capitalised for grammar, not because it is a name)."""
    names, skip_next = [], True
    for token in re.findall(r"[A-Za-z&'\-]+|\s+|[.!?]", text or ""):
        if token in (" ", None) or token.strip() == "":
            continue
        if token in ".!?":
            skip_next = True
            continue
        if skip_next:
            skip_next = False
            continue
        if token[0].isupper():
            names.append(token)
    # multi-word names: keep any capitalised word that follows a capitalised word
    return names


def _first_json(text):
    """Own copy of the JSON finder, because pieces must not import each other."""
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None


# ---------------------------------------------------------------------------
# A small local truth check (a copy of the idea in the truth-check piece).
# Only numbers, names and never_claim are checked here; the full checker is a
# separate stand-alone piece, so it is not imported.
# ---------------------------------------------------------------------------
def _bullet_problems(text, fact_ids, facts, master, job_text=""):
    problems = []
    allowed_numbers = set()
    for fid in fact_ids:
        fact = facts.get(fid)
        if not fact:
            continue
        for n in fact["numbers"]:
            allowed_numbers.add(n.replace(",", ""))
        for n in _numbers_in(fact["text"]):
            allowed_numbers.add(n)
        for d in (fact["start"], fact["end"]):
            for part in re.findall(r"\d+", d or ""):
                allowed_numbers.add(part)
    for n in _numbers_in(text):
        if n not in allowed_numbers and n.lstrip("0") not in {x.lstrip("0") for x in allowed_numbers}:
            problems.append({"type": "number_not_in_facts", "text": n,
                             "why": "the number %s is not in the facts you cited" % n})
    allowed_words = set(SAFE_WORDS)
    for fid in fact_ids:
        fact = facts.get(fid, {})
        for blob in [fact.get("text", ""), " ".join(fact.get("tags", [])), fact.get("entry_label", ""),
                     fact.get("role", ""), fact.get("organisation", ""), fact.get("grade", "")]:
            allowed_words.update(w.lower() for w in re.findall(r"[A-Za-z&'\-]+", blob))
    personal = master.get("personal", {})
    for blob in [str(personal.get("name", "")), str(personal.get("location", ""))]:
        allowed_words.update(w.lower() for w in re.findall(r"[A-Za-z&'\-]+", blob))
    allowed_words.update(w.lower() for w in re.findall(r"[A-Za-z&'\-]+", job_text or ""))
    for name in _names_in(text):
        if name.lower() not in allowed_words:
            problems.append({"type": "unknown_name", "text": name,
                             "why": "'%s' does not appear in the facts you cited" % name})
    for nc in master.get("never_claim", []):
        if nc and re.search(r"(?<![A-Za-z])" + re.escape(nc) + r"(?![A-Za-z])", text, re.I):
            problems.append({"type": "never_claim", "text": nc,
                             "why": "you said you do not have '%s'" % nc})
    for phrase in master.get("writing_style", {}).get("avoid_phrases", []):
        if phrase and phrase.lower() in text.lower():
            problems.append({"type": "avoid_phrase", "text": phrase, "why": "'%s' is on your avoid list" % phrase})
    return problems


def reword_prompt(bullet_text, fact_ids, facts, master, job):
    allowed_numbers = sorted({n for fid in fact_ids for n in facts.get(fid, {}).get("numbers", [])})
    style = master.get("writing_style", {})
    return (
        "Rewrite ONE curriculum vitae bullet so the words this employer cares about come first.\n"
        "FACT (do not change its meaning): " + bullet_text + "\n"
        "NUMBERS YOU MAY USE (you may not use any other number): "
        + (", ".join(allowed_numbers) if allowed_numbers else "none") + "\n"
        "TONE: " + str(style.get("tone", "plain and direct")) + "\n"
        "PHRASES TO AVOID: " + ", ".join(style.get("avoid_phrases", [])) + "\n"
        "THE JOB IS FOR: %s at %s\n" % (job.get("title", "_unknown_"), job.get("company", "_unknown_")) +
        "RULES: add nothing. No new number, employer, tool, grade or achievement. No first person "
        "(no 'I' or 'my'). Start with a strong verb. British spelling. Under 30 words.\n"
        "Reply with ONE JSON object: {\"text\": \"...\"}")


# ---------------------------------------------------------------------------
# The builder
# ---------------------------------------------------------------------------
def _entry_bullets(entry, section, facts, ranked, unranked_order):
    """Bullets for one entry: the chosen facts first (best score first), then the rest."""
    in_entry = [f for f in facts.values() if f["entry_id"] == entry.get("id", "")]
    scores = {r["fact_id"]: r["score"] for r in ranked}
    chosen = [f for f in in_entry if f["id"] in scores]
    chosen.sort(key=lambda f: (-scores[f["id"]], f["id"]))
    rest = [f for f in in_entry if f["id"] not in scores]
    rest.sort(key=lambda f: unranked_order.get(f["id"], 0))
    return chosen + rest, scores


def build_cv(master, evidence_plan, job, generate=None, mode="verbatim",
             line_budget=LINE_BUDGET, chars_per_line=CHARS_PER_LINE,
             include_profile=False, exclude_fact_ids=()):
    """Return the CV as a JSON-shaped structure. No file is written here."""
    facts = _all_facts(master)
    exclude = set(exclude_fact_ids or ())
    ranked = [o for o in (evidence_plan.get("overall") or [])
              if o.get("include", True) and o.get("fact_id") not in exclude]
    ranked_ids = {o["fact_id"] for o in ranked}
    job_text = " ".join([str(job.get("title", "")), str(job.get("company", "")),
                         str(job.get("description", ""))])
    omitted, notes = [], []

    # ---- gather the sections -------------------------------------------
    sections = {}
    if include_profile:
        profile_lines = []
        for o in ranked[:3]:
            f = facts.get(o["fact_id"])
            if f:
                profile_lines.append({"text": f["text"], "fact_ids": [f["id"]],
                                      "score": o["score"], "reworded": False, "note": ""})
        if profile_lines:
            sections["Profile"] = [{"title": master.get("personal", {}).get("name", ""),
                                    "meta": "", "date": "", "bullets": profile_lines}]

    edu_entries = []
    for e in master.get("education", []):
        bullets, scores = _entry_bullets(e, "education", facts, ranked, {})
        if not bullets:
            omitted.append({"fact_id": "", "text": "", "why": "the education entry '%s' has no facts "
                             "to quote" % e.get("id", "")})
        edu_entries.append({
            "title": "%s" % e.get("degree", "_unknown_"),
            "meta": e.get("institution", "_unknown_") + ((" (%s)" % e["grade"]) if e.get("grade") else ""),
            "date": date_label(e.get("start", ""), e.get("end", "")),
            "entry_id": e.get("id", ""),
            "bullets": [{"text": f["text"], "fact_ids": [f["id"]], "score": scores.get(f["id"], 0),
                         "reworded": False, "note": ""} for f in bullets],
        })
    edu_entries.sort(key=lambda x: x["date"], reverse=True)
    if edu_entries:
        sections["Education"] = edu_entries

    for section in ["experience", "projects"]:
        entries = []
        for e in master.get(section, []):
            entry_facts = [f for f in facts.values() if f["entry_id"] == e.get("id", "")]
            picked = [f for f in entry_facts if f["id"] in ranked_ids]
            if not picked:
                for f in entry_facts:
                    omitted.append({"fact_id": f["id"], "text": f["text"],
                                    "why": "low relevance: this fact did not match anything in the job"})
                continue
            picked.sort(key=lambda f: next((-r["score"], r["fact_id"]) for r in ranked if r["fact_id"] == f["id"]))
            entries.append({
                "title": e.get("role", "_unknown_"),
                "meta": e.get("organisation", "_unknown_"),
                "date": date_label(e.get("start", ""), e.get("end", "")),
                "entry_id": e.get("id", ""),
                "bullets": [{"text": f["text"], "fact_ids": [f["id"]],
                             "score": next(r["score"] for r in ranked if r["fact_id"] == f["id"]),
                             "reworded": False, "note": ""} for f in picked],
            })
        entries.sort(key=lambda x: _key_for_sort(
            next(e for e in master.get(section, []) if e.get("id", "") == x["entry_id"])), reverse=True)
        if entries:
            sections[SECTION_HEADING[section]] = entries

    # skills: only evidenced skills, and only those the job or the plan mentions
    skill_rows = []
    for s in _evidenced_skills(master):
        wanted = (s.get("name", "").lower() in job_text.lower()
                  or any(f["id"] in ranked_ids for f in facts.values()
                         if f["id"] in s.get("evidence_fact_ids", [])))
        if not wanted:
            notes.append("skill '%s' was left out: it is not mentioned in the job and none of its "
                         "evidence was chosen" % s.get("name", ""))
            continue
        skill_rows.append({"text": "%s - evidence: %s" % (s.get("name", ""), ", ".join(
            f["text"][:60] for f in [facts[x] for x in s.get("evidence_fact_ids", []) if x in facts])),
            "fact_ids": [x for x in s.get("evidence_fact_ids", []) if x in facts],
            "score": 1, "reworded": False, "note": ""})
    if skill_rows:
        sections["Skills"] = [{"title": "", "meta": "", "date": "", "entry_id": "skills",
                               "bullets": skill_rows}]

    acts = []
    for section in ["awards", "extracurricular"]:
        for e in master.get(section, []):
            entry_facts = [f for f in facts.values() if f["entry_id"] == e.get("id", "")]
            picked = [f for f in entry_facts if f["id"] in ranked_ids]
            if not picked:
                for f in entry_facts:
                    omitted.append({"fact_id": f["id"], "text": f["text"],
                                    "why": "low relevance: this fact did not match anything in the job"})
                continue
            acts.append({"title": e.get("role", "_unknown_"), "meta": e.get("organisation", "_unknown_"),
                         "date": date_label(e.get("start", ""), e.get("end", "")),
                         "entry_id": e.get("id", ""),
                         "bullets": [{"text": f["text"], "fact_ids": [f["id"]], "score": 1,
                                      "reworded": False, "note": ""} for f in picked]})
    if acts:
        sections["Awards and activities"] = acts

    langs = [l for l in master.get("languages", []) if str(l.get("language", "")).strip()]
    if langs:
        sections["Languages"] = [{"title": "", "meta": "", "date": "", "entry_id": "languages",
                                  "bullets": [{"text": "%s - %s" % (l.get("language", ""),
                                                                    l.get("level", "") or "_unknown_"),
                                               "fact_ids": [], "score": 0, "reworded": False,
                                               "note": "from the profile, not a numbered fact"}
                                              for l in langs]}]

    # ---- optional rewording: one model call per bullet ------------------
    calls = 0
    if mode == "reword":
        if generate is None:
            notes.append("mode is 'reword' but no generator was given, so the facts are used verbatim.")
        else:
            for heading in SECTION_ORDER:
                for entry in sections.get(heading, []):
                    for b in entry["bullets"]:
                        if not b["fact_ids"]:
                            continue
                        calls += 1
                        try:
                            raw = generate(reword_prompt(b["text"], b["fact_ids"], facts, master, job),
                                           "You rewrite CV bullets without adding anything.")
                            obj = _first_json(raw) or {}
                            new_text = str(obj.get("text", "")).strip()
                        except Exception as exc:
                            new_text = ""
                            b["note"] = "the model call failed (%s), so the fact is used verbatim" % str(exc)[:80]
                        if new_text:
                            bad = _bullet_problems(new_text, b["fact_ids"], facts, master, job_text)
                            if bad:
                                b["note"] = ("the rewrite was rejected (%s), so the fact is used verbatim"
                                             % "; ".join(p["type"] for p in bad))
                                notes.append(b["note"] + " | rejected text: " + new_text)
                            else:
                                b["text"] = new_text
                                b["reworded"] = True
                                b["note"] = "reworded and checked"

    # ---- line budget ----------------------------------------------------
    def count_lines():
        total = 0
        for heading in SECTION_ORDER:
            entries = sections.get(heading)
            if not entries:
                continue
            total += 1                                   # the heading line
            for e in entries:
                total += 1 if not e["title"] else 2      # title line, plus organisation line
                for b in e["bullets"]:
                    total += 1 + max(0, math.ceil(len(b["text"]) / float(chars_per_line)) - 1)
        return total

    line_count = count_lines()
    trimmable = lambda: [(h, i, j) for h in SECTION_ORDER for i, e in enumerate(sections.get(h, []))
                         for j in range(len(e["bullets"]))
                         if TRIM_PRIORITY.get(h, 2) < 4 and len(sections[h][i]["bullets"]) > 1]
    guard = 0
    while line_count > line_budget and guard < 500:
        guard += 1
        options = trimmable()
        if not options:
            notes.append("the CV is still %d lines against a budget of %d, but nothing else can be "
                         "removed without losing an education entry" % (line_count, line_budget))
            break
        options.sort(key=lambda x: (TRIM_PRIORITY.get(x[0], 2), -x[1], -x[2]))
        h, i, j = options[0]
        bullet = sections[h][i]["bullets"].pop(j)
        omitted.append({"fact_id": bullet["fact_ids"][0] if bullet["fact_ids"] else "",
                        "text": bullet["text"], "why": "line budget: the CV was %d lines against %d"
                                                        % (line_count, line_budget)})
        line_count = count_lines()

    return {
        "label": "DRAFT",
        "mode": mode,
        "approved": False,
        "header": {
            "name": master.get("personal", {}).get("name", "_unknown_"),
            "location": master.get("personal", {}).get("location", ""),
            "email": master.get("personal", {}).get("email", ""),
            "phone": master.get("personal", {}).get("phone", ""),
            "links": master.get("personal", {}).get("links", []),
        },
        "sections": [{"heading": h, "entries": sections[h]} for h in SECTION_ORDER if sections.get(h)],
        "line_count": line_count,
        "line_budget": line_budget,
        "chars_per_line": chars_per_line,
        "model_calls": calls,
        "omitted": omitted,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Demo data (fake)
# ---------------------------------------------------------------------------
DEMO_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900000",
                 "location": "London", "links": [{"label": "LinkedIn", "url": ""}]},
    "education": [{"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
                   "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
                   "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                              "tags": ["monetary policy", "research"], "numbers": []},
                             {"id": "edu1.f2", "text": "Module in econometrics, grade 72.",
                              "tags": ["statistics", "economics"], "numbers": ["72"]}]}],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
         "start": "2025-06", "end": "2025-08",
         "facts": [{"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                    "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
                   {"id": "exp1.f2", "text": "Built an Excel model comparing council house building programmes.",
                    "tags": ["excel", "financial modelling", "policy"], "numbers": []},
                   {"id": "exp1.f3", "text": "Presented findings to a panel of 4 senior researchers.",
                    "tags": ["presentation", "communication"], "numbers": ["4"]}]},
        {"id": "exp2", "role": "Volunteer Research Assistant", "organisation": "Example Charity",
         "start": "2024-10", "end": "",
         "facts": [{"id": "exp2.f1", "text": "Writes a monthly 800-word briefing note for volunteers.",
                    "tags": ["writing", "research"], "numbers": ["800"]}]}],
    "projects": [{"id": "proj1", "role": "Data Project", "organisation": "Example University Coursework",
                  "start": "2025-01", "end": "2025-03",
                  "facts": [{"id": "proj1.f1",
                             "text": "Cleaned and analysed an open dataset in Python and produced 6 charts.",
                             "tags": ["python", "data analysis", "statistics"], "numbers": ["6"]}]}],
    "awards": [], "extracurricular": [],
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"]},
               {"id": "sk2", "name": "Python", "evidence_fact_ids": ["proj1.f1"]},
               {"id": "sk3", "name": "Public speaking", "evidence_fact_ids": []}],   # no proof
    "languages": [{"language": "French", "level": "B2"}],
    "writing_style": {"tone": "plain, direct, no cliches", "avoid_phrases": ["passionate"],
                      "sentence_length": "short"},
    "never_claim": ["CFA", "Bloomberg certification"],
}

DEMO_PLAN = {
    "overall": [
        {"fact_id": "exp1.f1", "score": 9, "reason": "tag: policy, writing", "entry_id": "exp1",
         "entry_label": "Example Think Tank - Summer Intern", "include": True},
        {"fact_id": "exp1.f2", "score": 8, "reason": "tag: excel, financial modelling", "entry_id": "exp1",
         "entry_label": "Example Think Tank - Summer Intern", "include": True},
        {"fact_id": "exp1.f3", "score": 5, "reason": "tag: presentation", "entry_id": "exp1",
         "entry_label": "Example Think Tank - Summer Intern", "include": True},
        {"fact_id": "proj1.f1", "score": 6, "reason": "skill: Python", "entry_id": "proj1",
         "entry_label": "Example University Coursework - Data Project", "include": True},
        {"fact_id": "exp2.f1", "score": 4, "reason": "tag: writing", "entry_id": "exp2",
         "entry_label": "Example Charity - Volunteer Research Assistant", "include": False},
    ],
    "requirements": [], "gaps": [], "do_not_claim": [], "qualifications": [],
    "unused_strong_facts": [], "unproven_skills_not_used": [],
}

DEMO_JOB = {"company": "Example Bank", "title": "Graduate Analyst",
            "description": "You will support the rates desk. Strong Excel skills required."}


def demo():
    print("PIECE 3.5 - demo. verbatim mode: no model, no network.\n")
    cv = build_cv(DEMO_MASTER, DEMO_PLAN, DEMO_JOB)
    print("%s | %s | %s" % (cv["header"]["name"], cv["header"]["email"], cv["header"]["location"]))
    for sec in cv["sections"]:
        print("\n%s" % sec["heading"].upper())
        for e in sec["entries"]:
            head = (e["title"] + (" - " + e["meta"] if e["meta"] else "")).strip(" -")
            print("  %s%s" % (head, ("    " + e["date"]) if e["date"] else ""))
            for b in e["bullets"]:
                print("    - %s   [%s]" % (b["text"], ", ".join(b["fact_ids"]) or "profile field"))
    print("\nLines used: %d of a budget of %d (estimate at %d characters per line)"
          % (cv["line_count"], cv["line_budget"], cv["chars_per_line"]))
    print("Left out on purpose (%d):" % len(cv["omitted"]))
    for o in cv["omitted"]:
        print("  - %s : %s" % (o["fact_id"] or "(none)", o["why"]))
    for n in cv["notes"]:
        print("note: " + n)

    print("\nSame CV with a tight budget of 12 lines:")
    tight = build_cv(DEMO_MASTER, DEMO_PLAN, DEMO_JOB, line_budget=12)
    print("  lines: %d, sections kept: %s" % (tight["line_count"],
                                               ", ".join(s["heading"] for s in tight["sections"])))
    print("\nreword mode with a FAKE generator that adds an invented number "
          "(the bullet must fall back to the fact):")

    def bad_generate(prompt, system=""):
        return '{"text": "Led 7 analysts to build Excel models and cut costs by 40%"}'

    cv2 = build_cv(DEMO_MASTER, DEMO_PLAN, DEMO_JOB, generate=bad_generate, mode="reword")
    for sec in cv2["sections"]:
        if sec["heading"] == "Experience":
            for e in sec["entries"]:
                for b in e["bullets"]:
                    print("  - %s   (%s)" % (b["text"], b["note"]))


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    m = json.loads(json.dumps(DEMO_MASTER))
    p = json.loads(json.dumps(DEMO_PLAN))
    job = dict(DEMO_JOB)

    # 1 verbatim mode leaves the fact text exactly as written
    cv = build_cv(m, p, job)
    bullets = {b["text"]: b for s in cv["sections"] for e in s["entries"] for b in e["bullets"]}
    assert "Drafted 3 policy briefs on housing for a 12-person research team." in bullets, "check 1"
    # 2 all education entries are always present
    edu = [s for s in cv["sections"] if s["heading"] == "Education"][0]
    assert len(edu["entries"]) == len(m["education"]), "check 2: %s" % len(edu["entries"])
    # 3 inside an entry, the most relevant bullet comes first
    exp1 = [e for s in cv["sections"] if s["heading"] == "Experience" for e in s["entries"]
            if e["entry_id"] == "exp1"][0]
    assert exp1["bullets"][0]["fact_ids"] == ["exp1.f1"], "check 3: %s" % [b["fact_ids"] for b in exp1["bullets"]]
    # 4 the line budget is respected
    assert cv["line_count"] <= cv["line_budget"], "check 4: %d > %d" % (cv["line_count"], cv["line_budget"])
    # 5 trimming keeps education
    tight = build_cv(m, p, job, line_budget=10)
    assert any(s["heading"] == "Education" and s["entries"] for s in tight["sections"]), "check 5"
    assert tight["line_count"] <= 10 or any("cannot be removed" in n for n in tight["notes"]), "check 5b"
    # 6 what was dropped is reported, with a reason
    assert any(o["fact_id"] == "exp1.f3" for o in tight["omitted"]), "check 6: %s" % tight["omitted"]
    assert all(o["why"] for o in tight["omitted"]), "check 6b"
    # 7 a fact switched off in the plan is not used
    assert not any(b["fact_ids"] == ["exp2.f1"] for s in cv["sections"] for e in s["entries"]
                   for b in e["bullets"]), "check 7"
    # 8 entries are reverse chronological
    order = [e["date"] for s in cv["sections"] if s["heading"] == "Experience" for e in s["entries"]]
    assert order == sorted(order, reverse=True), "check 8: %s" % order
    # 9 no photo / date of birth / marital status / full address fields
    blob = json.dumps(cv["header"]).lower()
    for banned in ["photo", "date_of_birth", "dob", "marital", "street", "postcode", "nationality"]:
        assert banned not in blob, "check 9: %s present" % banned
    # 10 a skill with no evidence is never included
    all_text = json.dumps(cv["sections"]).lower()
    assert "public speaking" not in all_text, "check 10: unproven skill was used"
    # 11 nothing from never_claim appears anywhere
    assert "cfa" not in all_text and "bloomberg" not in all_text, "check 11"
    # 12 every bullet names its facts (languages are profile fields, so they are exempt)
    for s in cv["sections"]:
        if s["heading"] == "Languages":
            continue
        for e in s["entries"]:
            for b in e["bullets"]:
                assert b["fact_ids"], "check 12: bullet without fact ids: %s" % b["text"]
    # 13 verbatim mode makes no model calls at all
    calls = {"n": 0}

    def counting_generate(prompt, system=""):
        calls["n"] += 1
        return '{"text": "Rewrote bullet"}'

    build_cv(m, p, job, generate=counting_generate, mode="verbatim")
    assert calls["n"] == 0, "check 13: verbatim mode called the model %d times" % calls["n"]
    # 14 reword mode: an invented number is caught and the verbatim fact is used instead
    def bad_generate(prompt, system=""):
        return '{"text": "Led 7 analysts to build Excel models and cut costs by 40%"}'

    cv2 = build_cv(m, p, job, generate=bad_generate, mode="reword")
    texts = [b["text"] for s in cv2["sections"] for e in s["entries"] for b in e["bullets"]]
    assert not any("7 analysts" in t for t in texts), "check 14a: invented text survived"
    assert "Built an Excel model comparing council house building programmes." in texts, "check 14b"
    assert any("rejected" in b["note"] for s in cv2["sections"] for e in s["entries"]
               for b in e["bullets"]), "check 14c"
    assert cv2["model_calls"] > 0, "check 14d"
    # 15 reword mode: a clean rewrite is accepted and keeps its fact ids
    def good_generate(prompt, system=""):
        return '{"text": "Drafted housing policy briefs for a research team"}'

    cv3 = build_cv(m, p, job, generate=good_generate, mode="reword")
    b3 = [b for s in cv3["sections"] for e in s["entries"] for b in e["bullets"]
          if b["fact_ids"] == ["exp1.f1"]][0]
    assert b3["reworded"] is True and b3["text"] == "Drafted housing policy briefs for a research team", \
        "check 15: %s" % b3
    # 16 the profile section only appears when it is asked for
    assert not any(s["heading"] == "Profile" for s in cv["sections"]), "check 16a"
    cvp = build_cv(m, p, job, include_profile=True)
    assert any(s["heading"] == "Profile" for s in cvp["sections"]), "check 16b"
    # 17 every bullet carries the DRAFT label at document level
    assert cv["label"] == "DRAFT" and cv["approved"] is False, "check 17"
    # 18 an empty evidence plan still gives a CV with education in it
    cv4 = build_cv(m, {"overall": []}, job)
    assert any(s["heading"] == "Education" and s["entries"] for s in cv4["sections"]), "check 18"
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
