"""
=====================================================================
PIECE 3.11  -  CHAPTER 3: TAILORING
REQUIREMENT: the page where I pick a job, see the draft, compare, edit and approve
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  streamlit run page_tailor.py     |     python page_tailor.py --selftest
Depends on: NOTHING. It does not import pieces 3.1 - 3.10.
=====================================================================
IMPORTANT: this is an interface piece. The functions below marked
"# STAND-IN for piece 3.x: replace with the real piece when connected"
are deliberately simple. They are NOT the real logic of 3.3 - 3.10.
"""

import datetime
import json
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHORTLIST_DB = HERE / "shortlist.sqlite"

# ---------------------------------------------------------------------------
# STAND-IN for piece 3.1: a tiny fake master profile (never real data)
# ---------------------------------------------------------------------------
DEMO_PROFILE = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900000",
                 "location": "London", "availability": "available from 1 July 2026"},
    "education": [{"id": "edu1", "institution": "Example University",
                   "degree": "BA Politics and Economics", "grade": "2:1 (predicted)",
                   "start": "2024-09", "end": "2027-06",
                   "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                              "tags": ["monetary policy", "research"], "numbers": []}]}],
    "experience": [{"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
                    "start": "2025-06", "end": "2025-08",
                    "facts": [{"id": "exp1.f1",
                               "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                               "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
                              {"id": "exp1.f2",
                               "text": "Built an Excel model comparing council house building programmes.",
                               "tags": ["excel", "financial modelling", "policy"], "numbers": []}]}],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"]}],
    "languages": [{"language": "French", "level": "B2"}],
    "writing_style": {"tone": "plain, direct", "avoid_phrases": ["passionate", "dynamic"],
                      "sentence_length": "short"},
    "never_claim": ["CFA", "Bloomberg certification"],
}

DEMO_JOBS = [
    {"merged_id": "merged_demo_0001", "company": "Example Bank", "title": "Graduate Policy Analyst",
     "closing_date": (datetime.date.today() + datetime.timedelta(days=12)).isoformat(),
     "description": "Example Bank Graduate Policy Analyst programme in London.\n"
                    "Requirements\n- Experience of policy analysis and writing short briefings\n"
                    "- Strong Excel skills\n- Desirable: SQL\n"
                    "You will support our policy team with research and briefing. We offer training.\n"
                    "Closing date: in about a fortnight. You must have the right to work in the UK."},
    {"merged_id": "merged_demo_0002", "company": "Example Ministry", "title": "Policy Adviser",
     "closing_date": (datetime.date.today() + datetime.timedelta(days=3)).isoformat(),
     "description": "Example Ministry is looking for a policy adviser with research and writing "
                    "skills. You will brief ministers. Assessment centre in week three. "
                    "Strong Excel skills are needed, plus an interest in housing policy."},
    {"merged_id": "merged_demo_0003", "company": "Example Fund", "title": "Investment Analyst",
     "closing_date": (datetime.date.today() + datetime.timedelta(days=30)).isoformat(),
     "description": "Investment analyst role. Excel and modelling. Some travelling."},
]
SNIPPET_LIMIT = 400          # characters. Shorter than this, we call it a snippet.


def profile_hash(profile):
    """STAND-IN for piece 3.1: a short fingerprint of the profile."""
    import hashlib
    blob = json.dumps(profile, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# STAND-IN for piece 3.3: a trivial requirement splitter (quotes only)
# ---------------------------------------------------------------------------
def split_requirements(description):
    out = {"must_have": [], "nice_to_have": [], "notes": []}
    section = "must_have"
    for line in str(description or "").splitlines():
        clean = re.sub(r"^[\s\-*\u2022]+", "", line).strip()
        if not clean:
            continue
        if clean.lower().startswith("desirable"):
            section = "nice_to_have"
            continue
        if clean.lower().startswith("requirements") or clean.lower().startswith("what we"):
            section = "must_have"
            continue
        if clean.endswith(":") or len(clean) < 12:
            continue
        out[section].append({"text": clean, "quote": clean})
    return out


def _all_facts(profile):
    """STAND-IN for piece 3.1: every fact with its context."""
    out = {}
    for sec, fields in [("education", ("institution", "degree")), ("experience", ("organisation", "role")),
                        ("projects", ("organisation", "role")), ("awards", ("organisation", "role")),
                        ("extracurricular", ("organisation", "role"))]:
        for e in profile.get(sec, []):
            for f in e.get("facts", []):
                out[f["id"]] = {"id": f["id"], "text": f["text"], "tags": f.get("tags", []),
                                "numbers": [str(n) for n in f.get("numbers", [])],
                                "entry_label": "%s - %s" % (e.get(fields[0], ""), e.get(fields[1], ""))}
    return out


# ---------------------------------------------------------------------------
# STAND-IN for piece 3.4: a keyword matcher (met / gap / do not claim)
# ---------------------------------------------------------------------------
def keyword_match(requirements, profile):
    facts = _all_facts(profile)
    never = [str(x).lower() for x in profile.get("never_claim", [])]
    rows = []
    for kind in ("must_have", "nice_to_have"):
        for req in requirements.get(kind, []):
            words = {w.lower() for w in re.findall(r"[A-Za-z]+", req["text"]) if len(w) > 3}
            blocked = [n for n in never if n in req["text"].lower()]
            if blocked:
                rows.append({"kind": kind, "text": req["text"], "quote": req["quote"],
                             "status": "do_not_claim", "why": "in never_claim: " + ", ".join(blocked),
                             "matches": []})
                continue
            matches = []
            for fid, f in facts.items():
                hay = (f["text"] + " " + " ".join(f["tags"])).lower()
                hit = sorted(words & {w.lower() for w in re.findall(r"[A-Za-z]+", hay) if len(w) > 3})
                if hit:
                    matches.append({"fact_id": fid, "reason": "shared words: " + ", ".join(hit[:4])})
            rows.append({"kind": kind, "text": req["text"], "quote": req["quote"],
                         "status": "met" if matches else "gap",
                         "why": "" if matches else "no evidence in your profile for: " + req["text"],
                         "matches": matches[:3]})
    return {"requirements": rows, "facts": facts}


# ---------------------------------------------------------------------------
# STAND-IN for piece 3.5: a verbatim CV builder (no model, no trimming)
# ---------------------------------------------------------------------------
def build_cv_verbatim(profile, plan, chosen_ids):
    facts = plan["facts"]
    sections = []
    edu = []
    for e in profile.get("education", []):
        edu.append({"title": e.get("degree", ""), "meta": e.get("institution", ""),
                    "date": "%s - %s" % (e.get("start", ""), e.get("end", "") or "present"),
                    "bullets": [{"text": f["text"], "fact_ids": [f["id"]]} for f in e.get("facts", [])]})
    if edu:
        sections.append({"heading": "Education", "entries": edu})
    exp = []
    for e in profile.get("experience", []):
        bullets = [{"text": f["text"], "fact_ids": [f["id"]]} for f in e.get("facts", [])
                   if f["id"] in chosen_ids]
        if bullets:
            exp.append({"title": e.get("role", ""), "meta": e.get("organisation", ""),
                        "date": "%s - %s" % (e.get("start", ""), e.get("end", "") or "present"),
                        "bullets": bullets})
    if exp:
        sections.append({"heading": "Experience", "entries": exp})
    skills = [{"text": "%s - evidence: %s" % (s["name"], facts[s["evidence_fact_ids"][0]]["text"]
                                              if s.get("evidence_fact_ids") else "none"),
               "fact_ids": list(s.get("evidence_fact_ids", []))}
              for s in profile.get("skills", []) if s.get("evidence_fact_ids")
              and s["evidence_fact_ids"][0] in chosen_ids]
    if skills:
        sections.append({"heading": "Skills", "entries": [{"title": "", "meta": "", "date": "",
                                                           "bullets": skills}]})
    return {"label": "DRAFT", "approved": False, "header": dict(profile.get("personal", {})),
            "sections": sections, "omitted": []}


# ---------------------------------------------------------------------------
# STAND-IN for piece 3.7: a template letter using a fake generator
# ---------------------------------------------------------------------------
def fake_generate(prompt, system=""):
    return ('{"text": "Draft paragraph: I would bring the policy writing and Excel work shown in my '
            'facts. [This is the stand-in generator in piece 3.11, not the real piece 3.7.]", '
            '"fact_ids": []}')


def build_letter_stand_in(profile, plan, job, generate=fake_generate):
    facts = plan["facts"]
    paras = []
    top = [o for o in plan.get("overall", [])][:1]
    fact = facts[top[0]["fact_id"]] if top else None
    if fact:
        paras.append({"kind": "opening", "fact_ids": [fact["id"]],
                      "text": "I am applying for the %s role at %s. %s"
                              % (job.get("title", ""), job.get("company", ""), fact["text"])})
    met = [r for r in plan.get("requirements", []) if r["status"] == "met"][:2]
    for n, r in enumerate(met, start=1):
        ids = [m["fact_id"] for m in r["matches"][:1]]
        text = "On %s: %s" % (r["text"], "; ".join(facts[i]["text"] for i in ids if i in facts) or "")
        paras.append({"kind": "evidence%d" % n, "fact_ids": ids, "text": text})
    paras.append({"kind": "close", "fact_ids": [],
                  "text": "Thank you for considering my application. I am %s and would welcome the "
                          "chance to discuss it." % profile.get("personal", {}).get("availability", "")})
    return {"label": "DRAFT", "approved": False, "address": "Dear Hiring Manager",
            "paragraphs": paras, "word_count": sum(len(p["text"].split()) for p in paras)}


# ---------------------------------------------------------------------------
# STAND-IN for piece 3.6: a minimal truth check (numbers and names only)
# ---------------------------------------------------------------------------
SAFE_WORDS = {"i", "uk", "london", "britain", "british", "europe", "the", "this", "role", "cv",
              "dear", "hiring", "manager", "thank", "yours", "sincerely", "january", "february",
              "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december", "present", "at", "in", "on", "excel", "policy", "research",
              "writing", "housing", "team", "think", "tank", "example", "university"}


def mini_truth_check(text, fact_ids, facts, profile, job_text=""):
    """Numbers and names only. The real checker is piece 3.6."""
    allowed_numbers, allowed_words = set(), set(SAFE_WORDS)
    for fid in fact_ids:
        f = facts.get(fid)
        if not f:
            continue
        allowed_numbers |= {str(n).replace(",", "") for n in f["numbers"]}
        allowed_numbers |= set(re.findall(r"\d+", f["text"]))
        allowed_words |= {w.lower() for w in re.findall(r"[A-Za-z]+", f["text"] + " " + f["entry_label"])}
    allowed_words |= {w.lower() for w in re.findall(r"[A-Za-z]+", job_text or "")}
    allowed_numbers |= set(re.findall(r"\d+", job_text or ""))
    allowed_words |= {w.lower() for w in re.findall(r"[A-Za-z]+", json.dumps(profile.get("personal", {})))}

    violations, warnings = [], []
    for n in re.findall(r"\d:\d|£?\d[\d,]*(?:\.\d+)?%?", str(text or "")):
        plain = n.replace("£", "").replace(",", "").replace("%", "")
        if plain not in allowed_numbers:
            violations.append({"type": "number_not_in_facts", "text": str(text)[:80],
                               "why": "the number %s is not in the facts you cited" % plain})
    skip = True
    for token in re.findall(r"[A-Za-z]+|[.!?]", str(text or "")):
        if token in ".!?":
            skip = True
            continue
        if skip:
            skip = False
            continue
        if token[0].isupper() and token.lower() not in allowed_words:
            violations.append({"type": "unknown_name", "text": token,
                               "why": "'%s' does not appear in the facts you cited" % token})
    for phrase in profile.get("writing_style", {}).get("avoid_phrases", []):
        if phrase and str(phrase).lower() in str(text or "").lower():
            warnings.append({"type": "avoid_phrase", "text": str(text)[:80],
                             "why": "'%s' is on your avoid list" % phrase})
    return {"violations": violations, "warnings": warnings}


# ---------------------------------------------------------------------------
# STAND-IN for piece 3.8: protected questions and a very short draft
# ---------------------------------------------------------------------------
PROTECTED_PATTERNS = [
    ("right to work, visa or sponsorship", r"right to work|visa|sponsor|work permit"),
    ("criminal convictions", r"conviction|criminal record"),
    ("disability, health or adjustments", r"disabilit|health condition|adjustment"),
    ("diversity monitoring", r"\bgender\b|ethnic|sexuality|religio|marital|diversity|\bage\b"),
    ("nationality", r"nationality|citizenship"),
    ("salary expectations", r"salary expectation|expected salary|salary requirement"),
    ("declarations", r"i confirm|i declare|declaration"),
    ("references", r"\breferee|\breference"),
    ("consent and data protection", r"consent|data protection|\bgdpr\b"),
    ("notice period or start date", r"notice period|start date|when are you available"),
]


def draft_answer_stand_in(question, plan, profile):
    for label, pattern in PROTECTED_PATTERNS:
        if re.search(pattern, question, re.I):
            return {"question": question, "kind": "answer_yourself", "text": "", "fact_ids": [],
                    "word_count": 0, "note": "you must answer this yourself (%s)" % label}
    m = re.search(r"(\d+)\s*(words?|characters?)", question, re.I)
    limit = int(m.group(1)) if m else 0
    facts = plan["facts"]
    ids = [o["fact_id"] for o in plan.get("overall", [])[:1]]
    text = ("Draft answer: " + (facts[ids[0]]["text"] if ids and ids[0] in facts
                                else "no fact chosen yet")) + " [stand-in, not piece 3.8]"
    if limit and len(text.split()) > limit:
        text = " ".join(text.split()[:limit])
    return {"question": question, "kind": "draft", "text": text, "fact_ids": ids,
            "word_count": len(text.split()), "note": "stand-in draft"}


# ---------------------------------------------------------------------------
# THE APPROVAL RULE (a pure function, so it can be tested without Streamlit)
# ---------------------------------------------------------------------------
def can_approve(violations, stale, snippet_only):
    """Approve is only allowed when the truth check is clean, the draft is not
    stale, and the full job text was used."""
    if snippet_only:
        return False, ("the full job text has not been fetched yet, so the draft was built from a "
                       "snippet. Fetch the full text first.")
    if violations:
        return False, ("%d truth-check violation(s) must be fixed first. Nothing can be approved "
                       "while a violation is open." % len(violations))
    if stale:
        return False, ("this draft is out of date: your profile or the job text changed after it "
                       "was generated. Generate it again.")
    return True, "no violations, and the draft is up to date."


# ---------------------------------------------------------------------------
# The demo shortlist (fake data in shortlist.sqlite, read back read-only)
# ---------------------------------------------------------------------------
def load_shortlist():
    """Creates a tiny fake shortlist.sqlite if there is not one, then reads it read-only."""
    if not SHORTLIST_DB.exists():
        conn = sqlite3.connect(str(SHORTLIST_DB))
        conn.execute("CREATE TABLE shortlist(merged_id TEXT, company TEXT, title TEXT, "
                     "closing_date TEXT, description TEXT, snippet INTEGER)")
        for j in DEMO_JOBS:
            conn.execute("INSERT INTO shortlist VALUES(?,?,?,?,?,?)",
                         (j["merged_id"], j["company"], j["title"], j["closing_date"],
                          j["description"], 1 if len(j["description"]) < SNIPPET_LIMIT else 0))
        conn.commit()
        conn.close()
    conn = sqlite3.connect("file:%s?mode=ro" % SHORTLIST_DB.as_posix(), uri=True)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM shortlist ORDER BY closing_date").fetchall()]
    conn.close()
    return rows


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------
def page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 3.11 tailor one application", layout="wide")
    st.info("**PIECE 3.11 | CHAPTER 3 | the page where I tailor one application**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.markdown(
            "**Does:** picks one shortlisted job, shows its requirements against my facts, lets me "
            "choose the facts, produces draft CV and cover letter text, checks them, lets me edit, "
            "handles application questions, and only lets me approve when nothing is wrong.\n\n"
            "**Does not:** use the real pieces 3.3 - 3.10 (it has simple stand-ins, marked in the "
            "code); fetch the full text of a job; send anything anywhere; submit an application.")

    profile = DEMO_PROFILE
    if "profile_hash" not in st.session_state:
        st.session_state["profile_hash"] = profile_hash(profile)
    if "versions" not in st.session_state:
        st.session_state["versions"] = []
    if "edits" not in st.session_state:
        st.session_state["edits"] = {}

    # ---- 2 pick a job ---------------------------------------------------
    st.header("1. Pick a shortlisted job")
    jobs = load_shortlist()

    def label(j):
        days = (datetime.date.fromisoformat(j["closing_date"]) - datetime.date.today()).days
        badge = "closes in %d days" % days if days >= 0 else "CLOSED"
        return "%s - %s   (%s, %s)" % (j["company"], j["title"], j["closing_date"], badge)

    job = st.selectbox("Shortlisted jobs (fake data)", jobs, format_func=label)
    days_left = (datetime.date.fromisoformat(job["closing_date"]) - datetime.date.today()).days
    if days_left <= 3:
        st.error("Closing soon: %d day(s) left." % max(0, days_left))
    elif days_left <= 10:
        st.warning("Closing in %d days." % days_left)
    else:
        st.success("Closing in %d days." % days_left)

    snippet_only = bool(job.get("snippet")) or len(job["description"]) < SNIPPET_LIMIT
    if snippet_only:
        st.warning("**Snippet only: the full text is not fetched yet.** Tailoring needs the whole "
                   "description, so this page stops here. Fetch the full text and try again.")
        st.stop()

    # ---- 3 requirements -------------------------------------------------
    st.header("2. What the job asks for")
    requirements = split_requirements(job["description"])
    plan = keyword_match(requirements, profile)
    colour = {"met": "green", "gap": "red", "do_not_claim": "orange"}
    for row in plan["requirements"]:
        icon = {"met": "GREEN", "gap": "RED", "do_not_claim": "DO NOT CLAIM"}[row["status"]]
        st.markdown("**%s** · %s" % (icon, row["text"]))
        st.caption('quote: "%s"' % row["quote"])
        if row["status"] == "gap":
            st.caption(row["why"])
        if row["status"] == "do_not_claim":
            st.caption(row["why"])
        for m in row["matches"]:
            st.caption("   matched by %s" % m["reason"])

    # ---- 4 evidence plan ------------------------------------------------
    st.header("3. Evidence plan: which facts to use")
    facts = plan["facts"]
    ordered = sorted({m["fact_id"] for r in plan["requirements"] for m in r["matches"]})
    if "chosen" not in st.session_state:
        st.session_state["chosen"] = set(ordered)
    for fid in ordered:
        f = facts[fid]
        tick = st.checkbox("%s — %s" % (fid, f["entry_label"]), value=fid in st.session_state["chosen"],
                           key="use_" + fid)
        st.caption("%s   (tags: %s)" % (f["text"], ", ".join(f["tags"]) or "none"))
        if tick:
            st.session_state["chosen"].add(fid)
        else:
            st.session_state["chosen"].discard(fid)

    # ---- 5 generate -----------------------------------------------------
    st.header("4. Generate the drafts")
    if st.button("Generate CV and cover letter from the chosen facts"):
        cv = build_cv_verbatim(profile, plan, set(st.session_state["chosen"]))
        letter = build_letter_stand_in(profile, plan, job)
        st.session_state["cv"] = cv
        st.session_state["letter"] = letter
        st.session_state["versions"].append({
            "when": datetime.datetime.now().strftime("%H:%M:%S"),
            "profile_hash": profile_hash(profile),
            "cv": json.dumps(cv), "letter": json.dumps(letter), "job_text": job["description"]})
        st.success("Drafts generated. Everything below is a DRAFT: nothing has been sent anywhere.")

    cv = st.session_state.get("cv")
    letter = st.session_state.get("letter")
    if not cv or not letter:
        st.info("Press Generate to build the drafts from the facts you ticked.")
        return

    left, right = st.columns(2)
    violations, warnings = [], []
    with left:
        st.subheader("CV draft")
        st.caption("Grey text under each bullet is the fact it came from.")
        for s_i, section in enumerate(cv["sections"]):
            st.markdown("**%s**" % section["heading"])
            for e_i, entry in enumerate(section["entries"]):
                st.markdown("%s — %s   %s" % (entry["title"], entry["meta"], entry["date"]))
                for b_i, bullet in enumerate(entry["bullets"]):
                    key = "cv-%d-%d-%d" % (s_i, e_i, b_i)
                    new_text = st.text_input("bullet", value=bullet["text"], key="edit_" + key,
                                             label_visibility="collapsed")
                    if new_text != bullet["text"]:
                        st.session_state["edits"][key] = new_text
                    st.caption("facts: %s" % (", ".join(bullet["fact_ids"]) or "profile field"))
                    with st.expander("show the source fact"):
                        for fid in bullet["fact_ids"]:
                            st.write(facts.get(fid, {}).get("text", "_unknown_"))
                    check = mini_truth_check(new_text, bullet["fact_ids"], facts, profile,
                                             job["description"])
                    for v in check["violations"]:
                        violations.append(v)
                    for w in check["warnings"]:
                        warnings.append(w)
    with right:
        st.subheader("Cover letter draft")
        st.caption("Every paragraph is checked in the same way.")
        for p_i, para in enumerate(letter["paragraphs"]):
            key = "letter-%d" % p_i
            new_text = st.text_area(para["kind"], value=para["text"], key="edit_" + key, height=90)
            if new_text != para["text"]:
                st.session_state["edits"][key] = new_text
            st.caption("facts: %s" % (", ".join(para["fact_ids"]) or "none"))
            check = mini_truth_check(new_text, para["fact_ids"], facts, profile, job["description"])
            for v in check["violations"]:
                violations.append(v)
            for w in check["warnings"]:
                warnings.append(w)

    # ---- 6 truth check panel -------------------------------------------
    st.header("5. Truth check")
    unique_v = {(v["type"], v["why"]): v for v in violations}.values()
    unique_w = {(w["type"], w["why"]): w for w in warnings}.values()
    if not list(unique_v):
        st.success("All checks passed.")
    else:
        st.error("%d violation(s). Approve is disabled until they are gone." % len(list(unique_v)))
        for v in unique_v:
            st.markdown("- **%s** — %s\n     text: %s" % (v["type"], v["why"], v.get("text", "")))
    for w in unique_w:
        st.warning("%s — %s (text: %s)" % (w["type"], w["why"], w.get("text", "")))

    # ---- 8 application questions ---------------------------------------
    st.header("6. Application questions")
    pasted = st.text_area("Paste the free-text questions, one per line",
                          "Why do you want to work here?\n"
                          "Describe a time you worked in a team (max 250 words)\n"
                          "What is your right to work status in the UK?\n"
                          "What is your salary expectation?")
    for line in [q for q in pasted.splitlines() if q.strip()]:
        ans = draft_answer_stand_in(line.strip(), plan, profile)
        if ans["kind"] == "answer_yourself":
            st.error("ANSWER YOURSELF — %s\n\n%s" % (ans["note"], ans["question"]))
        else:
            st.markdown("**%s**" % ans["question"])
            st.write(ans["text"])
            st.caption("%d words%s · %s" % (ans["word_count"],
                                            (" of a limit of %d" % int(re.search(r"(\d+)", line).group(1)))
                                            if re.search(r"(\d+)\s*(words?|characters?)", line, re.I) else "",
                                            ans["note"]))

    # ---- 7 + 9 approve and export --------------------------------------
    st.header("7. Approve and export")
    this_version = st.session_state["versions"][-1] if st.session_state["versions"] else None
    stale = bool(this_version and this_version["profile_hash"] != profile_hash(profile))
    ok, reason = can_approve(list(unique_v), stale, snippet_only)
    st.write(reason)
    if st.button("Approve this version", disabled=not ok):
        st.session_state["approved"] = True
        st.success("Approved. (This is the stand-in approval in piece 3.11. Piece 3.10 would store "
                   "it, and piece 3.9 would write the files.)")
    if st.session_state.get("approved"):
        st.markdown("**What would be written:**")
        day = datetime.date.today().isoformat()
        company = re.sub(r"[^A-Za-z0-9]+", "_", job["company"])
        role = re.sub(r"[^A-Za-z0-9]+", "_", job["title"])
        st.write("- %s_%s_%s_CV.docx" % (day, company, role))
        st.write("- %s_%s_%s_CoverLetter.docx" % (day, company, role))
        st.write("- %s_%s_%s_CV.txt" % (day, company, role))
        st.caption("Piece 3.9 does the real writing, and never overwrites an existing file.")

    # ---- 10 version list ------------------------------------------------
    st.header("8. Versions of this document (stand-in list)")
    for n, v in enumerate(reversed(st.session_state["versions"]), start=1):
        out_of_date = v["profile_hash"] != profile_hash(profile)
        name = "version %d at %s" % (len(st.session_state["versions"]) - n + 1, v["when"])
        if out_of_date:
            st.warning("%s — **this version is out of date because your profile changed** "
                       "(hash was %s, now %s)" % (name, v["profile_hash"], profile_hash(profile)))
        else:
            st.success("%s — up to date (profile hash %s)" % (name, v["profile_hash"]))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        # ---- the approval rule, tested without Streamlit ----------------
        # 1 no problems at all -> approvable
        assert can_approve([], False, False) == (True, can_approve([], False, False)[1]), "check 1"
        assert can_approve([], False, False)[0] is True, "check 1b"
        # 2 a snippet stops approval
        ok, why = can_approve([], False, True)
        assert ok is False and "snippet" in why, "check 2: %s" % why
        # 3 any violation blocks approval, and says how many
        v = [{"type": "number_not_in_facts", "why": "x"}]
        ok, why = can_approve(v, False, False)
        assert ok is False and "1 truth-check violation" in why, "check 3: %s" % why
        ok, why = can_approve([v[0], v[0], {"type": "unknown_name", "why": "y"}], False, False)
        assert ok is False and "3 truth-check violation" in why, "check 3b: %s" % why
        # 4 a stale draft blocks approval
        ok, why = can_approve([], True, False)
        assert ok is False and "out of date" in why, "check 4: %s" % why
        # 5 snippet beats everything else: it is reported first
        ok, why = can_approve(v, True, True)
        assert "snippet" in why, "check 5: %s" % why
        # 6 violations beat staleness in the message order
        ok, why = can_approve(v, True, False)
        assert "violation" in why, "check 6: %s" % why
        # 7 warnings alone never block (they are not passed in as violations)
        ok, why = can_approve([], False, False)
        assert ok is True, "check 7"
        # 8 the rule is pure: same inputs, same answer
        assert can_approve([], False, False) == can_approve([], False, False), "check 8"
        assert can_approve([{"type": "t"}], False, False)[0] is False, "check 8b"
        # 9 the stand-ins give sensible shapes (so the page cannot crash on them)
        reqs = split_requirements(DEMO_JOBS[0]["description"])
        assert reqs["must_have"], "check 9: no requirements split out"
        plan = keyword_match(reqs, DEMO_PROFILE)
        assert any(r["status"] == "met" for r in plan["requirements"]), "check 9b"
        assert any(r["status"] == "gap" for r in plan["requirements"]), "check 9c"
        cv = build_cv_verbatim(DEMO_PROFILE, plan, {"exp1.f1"})
        assert cv["sections"][0]["heading"] == "Education", "check 9d"
        letter = build_letter_stand_in(DEMO_PROFILE, plan, DEMO_JOBS[0])
        assert letter["label"] == "DRAFT" and letter["paragraphs"], "check 9e"
        check = mini_truth_check("I drafted 3 briefs and used CFA.", ["exp1.f1"], plan["facts"],
                                 DEMO_PROFILE, DEMO_JOBS[0]["description"])
        assert any(v["type"] == "number_not_in_facts" for v in check["violations"]), "check 9f"
        assert any(v["type"] == "unknown_name" for v in check["violations"]), "check 9g"
        ans = draft_answer_stand_in("What is your ethnicity?", plan, DEMO_PROFILE)
        assert ans["kind"] == "answer_yourself", "check 9h"
        ans2 = draft_answer_stand_in("Why do you want to work here?", plan, DEMO_PROFILE)
        assert ans2["kind"] == "draft" and ans2["text"], "check 9i"
        print("SELFTEST PASSED")
    else:
        page()
