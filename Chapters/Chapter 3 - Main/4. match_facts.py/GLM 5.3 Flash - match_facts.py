"""
=====================================================================
PIECE 3.4  -  CHAPTER 3: TAILORING
REQUIREMENT: which of my facts answer which requirements, and where are the gaps?
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python match_facts.py --demo     |     python match_facts.py --selftest
Depends on: nothing (pure rules, no model, no network)
Reads:      nothing from disk in --demo (it makes its own fake profile and requirements)
=====================================================================
"""

import json
import re
import sys

# ---------------------------------------------------------------------------
# Synonyms. Key = canonical word, value = other words that mean the same here.
# Matching is explained with these, so nothing is hidden.
# ---------------------------------------------------------------------------
SYNONYMS = {
    "model": ["modelling", "modeling", "models", "financial modelling", "financial modeling"],
    "write": ["writing", "wrote", "drafting", "drafted", "draft", "brief", "briefs", "briefing"],
    "lead": ["led", "leading", "captain", "captained", "president", "leadership", "headed",
             "manage", "managed", "managing", "management"],
    "analyse": ["analysis", "analysed", "analyzed", "analytical", "analytics", "analysing"],
    "research": ["researching", "researched", "researcher"],
    "team": ["teamwork", "teams", "collaboration", "collaborate", "collaborative"],
    "communicate": ["communication", "communicating", "communicated", "presentation",
                    "presenting", "presented"],
    "policy": ["policies"],
    "data": ["dataset", "datasets", "database", "databases"],
    "detail": ["details", "detailed"],
    "excel": ["spreadsheet", "spreadsheets"],
    "finance": ["financial", "finances"],
}
SYNONYM_MAP = {}
for _canon, _variants in SYNONYMS.items():
    SYNONYM_MAP[_canon] = _canon
    for _v in _variants:
        SYNONYM_MAP[_v] = _canon

STOP_WORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "at", "by", "is",
    "are", "be", "been", "was", "were", "as", "that", "this", "these", "those", "it", "its",
    "we", "you", "your", "our", "they", "their", "he", "she", "his", "her", "i", "me", "my",
    "will", "would", "should", "can", "could", "must", "have", "has", "had", "do", "does",
    "not", "no", "yes", "if", "but", "from", "into", "about", "over", "under", "more", "most",
    "some", "any", "all", "each", "other", "than", "then", "also", "who", "which", "what",
    "when", "where", "how", "why", "work", "working", "role", "job", "ability", "able",
    "strong", "good", "excellent", "experience", "skills", "skill", "knowledge", "understanding",
    "demonstrate", "demonstrated", "show", "shown", "including", "include", "includes", "us",
    "want", "looking", "looking", "candidate", "candidates", "applicant", "applicants", "desirable",
    "essential", "please", "must", "highly", "very", "well", "new",
}

# Degree classes, ranked so they can be compared (higher = better).
GRADE_RANK = {
    "first": 4, "first class": 4, "first-class": 4, "1st": 4, "1st class": 4,
    "2:1": 3, "2.1": 3, "upper second": 3, "upper second class": 3, "2i": 3,
    "2:2": 2, "2.2": 2, "lower second": 2, "lower second class": 2,
    "third": 1, "third class": 1, "pass": 1,
}
GRADE_RE = re.compile(r"first[- ]class|1st(?:\s+class)?|2:1|2\.1|2:2|2\.2|upper second(?:[- ]class)?|"
                      r"lower second(?:[- ]class)?|third[- ]class|third|pass degree", re.I)

WORD_RE = re.compile(r"[a-z]+")


# ---------------------------------------------------------------------------
# Small helpers (own copies: pieces must not import each other)
# ---------------------------------------------------------------------------
def _singular(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _canon(word):
    """Canonical form of one word: synonyms first, then a simple plural strip."""
    w = word.lower()
    if w in SYNONYM_MAP:
        return SYNONYM_MAP[w]
    s = _singular(w)
    if s in SYNONYM_MAP:
        return SYNONYM_MAP[s]
    return s


def content_tokens(text):
    """The words that carry meaning, lower-cased, singular, no stop words."""
    return {_canon(w) for w in WORD_RE.findall(str(text or "").lower())
            if w not in STOP_WORDS and len(w) > 1}


def _all_facts(master):
    """Own copy of the same function as in the master profile piece, because
    these pieces are stand-alone files that never import each other."""
    out = {}
    sections = [("education", "institution", "degree"), ("experience", "organisation", "role"),
                ("projects", "organisation", "role"), ("awards", "organisation", "role"),
                ("extracurricular", "organisation", "role")]
    for sec, org_field, role_field in sections:
        for e in master.get(sec, []):
            label = "%s - %s" % (e.get(org_field, "_unknown_"), e.get(role_field, "_unknown_"))
            for f in e.get("facts", []):
                out[f.get("id", "")] = {
                    "id": f.get("id", ""), "text": f.get("text", ""),
                    "tags": list(f.get("tags", [])), "numbers": [str(n) for n in f.get("numbers", [])],
                    "section": sec, "entry_id": e.get("id", ""), "entry_label": label,
                    "entry_words": content_tokens(label),
                    "start": e.get("start", ""), "end": e.get("end", ""),
                    "grade": e.get("grade", ""), "institution": e.get("institution", ""),
                    "degree": e.get("degree", ""), "role": e.get("role", ""),
                    "organisation": e.get("organisation", ""),
                }
    return out


def _evidenced_skills(master):
    """Skill name -> the fact ids that prove it."""
    out = {}
    for sk in master.get("skills", []):
        ids = [x for x in sk.get("evidence_fact_ids", []) if str(x).strip()]
        if ids:
            out[sk.get("name", "")] = ids
    return out


def _requirement_text(item):
    if isinstance(item, dict):
        return str(item.get("text") or item.get("name") or "")
    return str(item)


def _grade_status(req_text, entry_grade):
    """Compare a required degree class with one education entry's grade.
    Never 'meets' for a predicted grade."""
    req = GRADE_RE.search(str(req_text or ""))
    if not req:
        return "unknown", "the requirement does not state a degree class"
    have = GRADE_RE.search(str(entry_grade or ""))
    if not have:
        return "unknown", "your profile does not state a degree class for this entry"
    req_key = _grade_key(req.group(0))
    have_key = _grade_key(have.group(0))
    predicted = "predicted" in str(entry_grade).lower()
    if GRADE_RANK.get(have_key, 0) > GRADE_RANK.get(req_key, 0):
        return "meets", "your %s is above the %s asked for" % (have.group(0), req.group(0))
    if GRADE_RANK.get(have_key, 0) < GRADE_RANK.get(req_key, 0):
        return "below", "the requirement asks for %s but your entry says %s" % (req.group(0), have.group(0))
    if predicted:
        return "predicted", "your grade is %s, which is predicted, so it is not yet met" % entry_grade
    return "meets", "your grade %s matches the %s asked for" % (entry_grade, req.group(0))


def _grade_key(text):
    t = text.lower().strip()
    for key in ["first class", "first-class", "1st class", "1st", "upper second class",
                "upper second", "lower second class", "lower second", "2:1", "2.1", "2:2", "2.2",
                "third class", "third", "pass degree", "pass"]:
        if key in t:
            return key
    return t


# ---------------------------------------------------------------------------
# The matcher
# ---------------------------------------------------------------------------
def _score_fact(fact, req_text, req_tokens, skill_map):
    """Explainable score. Every point has a name, so the reason can be shown."""
    score, reason = 0, []
    fact_tokens = content_tokens(fact["text"] + " " + " ".join(fact["tags"]))

    # (a) shared tags
    tag_hits = []
    for tag in fact["tags"]:
        if content_tokens(tag) & req_tokens:
            tag_hits.append(tag)
    if tag_hits:
        score += 3 * len(tag_hits)
        reason.append("tag: " + ", ".join(sorted(tag_hits)))

    # (b) an evidenced skill that points at this fact
    for name, ids in skill_map.items():
        if fact["id"] in ids and (content_tokens(name) & req_tokens):
            score += 3
            reason.append("skill: " + name)

    # (c) synonyms (the two sides share a canonical word but not the same word)
    raw_fact = set(WORD_RE.findall((fact["text"] + " " + " ".join(fact["tags"])).lower()))
    raw_req = set(WORD_RE.findall(str(req_text or "").lower()))
    shared_canon = fact_tokens & req_tokens
    raw_shared = raw_fact & raw_req
    syn_hits = {c for c in shared_canon if c not in raw_shared}   # matched only through the table
    if syn_hits:
        score += 2 * min(2, len(syn_hits))
        reason.append("synonym: " + ", ".join(sorted(syn_hits)))

    # (d) plain word overlap (needs at least two shared words to count at all)
    shared_words = sorted(raw_fact & raw_req)
    if len(shared_words) >= 2:
        score += min(3, len(shared_words))
        reason.append("shared words: " + ", ".join(shared_words[:6]))

    # (e) a small extra if the fact's own entry matches (role or organisation)
    if fact["entry_words"] & req_tokens:
        score += 1
        reason.append("entry: " + fact["entry_label"])
    return score, "; ".join(reason) if reason else ""


def match(requirements, master, top_n=12, per_entry_cap=5):
    """Build the evidence plan: which facts answer which requirements, and the gaps."""
    facts = _all_facts(master)
    skill_map = _evidenced_skills(master)
    never_claim = [str(x) for x in master.get("never_claim", []) if str(x).strip()]

    rows, gaps, do_not_claim = [], [], []

    def handle(kind, item):
        text = _requirement_text(item)
        if not text.strip():
            return
        quote = item.get("quote", "") if isinstance(item, dict) else ""
        req_tokens = content_tokens(text)
        blocked = [nc for nc in never_claim if re.search(r"(?<![A-Za-z])" + re.escape(nc) + r"(?![A-Za-z])",
                                                         text, re.I)]
        if blocked:
            do_not_claim.append({"kind": kind, "text": text, "quote": quote, "term": ", ".join(blocked),
                                 "why": "you said you do not have this, so it must not be claimed"})
            rows.append({"kind": kind, "text": text, "quote": quote, "status": "do_not_claim",
                         "matches": [], "best_fact_id": "", "why": "in never_claim: " + ", ".join(blocked)})
            return
        scored = []
        for fid, fact in facts.items():
            score, reason = _score_fact(fact, text, req_tokens, skill_map)
            if score > 0:
                scored.append({"fact_id": fid, "score": score, "reason": reason,
                               "entry_label": fact["entry_label"], "entry_id": fact["entry_id"]})
        scored.sort(key=lambda x: (-x["score"], x["fact_id"]))     # deterministic
        status = "met" if scored else "gap"
        if status == "gap":
            gaps.append({"kind": kind, "text": text, "quote": quote,
                         "why": "no evidence in your profile for: " + text})
        rows.append({"kind": kind, "text": text, "quote": quote, "status": status,
                     "matches": scored[:5], "best_fact_id": scored[0]["fact_id"] if scored else "",
                     "why": "" if scored else "no evidence in your profile for: " + text})

    for kind, key in [("must-have", "must_have"), ("nice-to-have", "nice_to_have"),
                      ("skill", "skills"), ("competency", "competencies")]:
        for item in (requirements.get(key) or []):
            handle(kind, item)

    # qualifications are compared structurally against education entries only
    qual_rows = []
    for item in (requirements.get("qualifications") or []):
        text = _requirement_text(item)
        quote = item.get("quote", "") if isinstance(item, dict) else ""
        edu = [e for e in master.get("education", [])]
        if not edu:
            qual_rows.append({"text": text, "quote": quote, "entry_id": "", "entry_label": "",
                              "status": "unknown", "why": "your profile has no education entries"})
            gaps.append({"kind": "qualification", "text": text, "quote": quote,
                         "why": "no evidence in your profile for: " + text})
            continue
        best = None
        for e in edu:
            status, why = _grade_status(text, e.get("grade", ""))
            row = {"text": text, "quote": quote, "entry_id": e.get("id", ""),
                   "entry_label": "%s - %s" % (e.get("institution", ""), e.get("degree", "")),
                   "status": status, "why": why}
            if best is None or status == "meets" or (status == "predicted" and best["status"] != "meets"):
                best = row
        qual_rows.append(best)
        if best["status"] in ("below", "unknown"):
            gaps.append({"kind": "qualification", "text": text, "quote": quote, "why": best["why"]})

    # the overall pick: best facts first, no more than per_entry_cap from one entry
    best_by_fact = {}
    for row in rows:
        for m in row["matches"]:
            cur = best_by_fact.get(m["fact_id"])
            if cur is None or m["score"] > cur["score"]:
                best_by_fact[m["fact_id"]] = m
    ordered = sorted(best_by_fact.values(), key=lambda x: (-x["score"], x["fact_id"]))
    overall, per_entry = [], {}
    for m in ordered:
        if len(overall) >= top_n:
            break
        if per_entry.get(m["entry_id"], 0) >= per_entry_cap:
            continue
        overall.append({"fact_id": m["fact_id"], "score": m["score"], "reason": m["reason"],
                        "entry_label": m["entry_label"], "entry_id": m["entry_id"],
                        "include": True, "answers": [r["text"] for r in rows
                                                     if any(x["fact_id"] == m["fact_id"]
                                                            for x in r["matches"])][:3]})
        per_entry[m["entry_id"]] = per_entry.get(m["entry_id"], 0) + 1

    chosen = {o["fact_id"] for o in overall}
    unused = []
    for fid, fact in sorted(facts.items()):
        if fid in chosen or len(fact["tags"]) < 2:
            continue
        unused.append({"fact_id": fid, "text": fact["text"], "tags": fact["tags"],
                       "entry_label": fact["entry_label"]})

    unproven = [sk.get("name", "") for sk in master.get("skills", [])
                if not [x for x in sk.get("evidence_fact_ids", []) if str(x).strip()]]

    return {
        "requirements": rows, "qualifications": qual_rows, "gaps": gaps,
        "do_not_claim": do_not_claim, "overall": overall,
        "unused_strong_facts": unused, "unproven_skills_not_used": unproven,
        "top_n": top_n, "per_entry_cap": per_entry_cap,
        "note": "Pure rules. Scores are only a hint: you decide what goes in the document.",
    }


# ---------------------------------------------------------------------------
# Demo data (fake, obviously not a real person)
# ---------------------------------------------------------------------------
DEMO_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "location": "London"},
    "education": [{"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
                   "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
                   "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                              "tags": ["monetary policy", "research"], "numbers": []}]}],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
         "start": "2025-06", "end": "2025-08",
         "facts": [
             {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
              "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
             {"id": "exp1.f2", "text": "Built an Excel model comparing council house building programmes.",
              "tags": ["excel", "financial modelling", "policy"], "numbers": []},
             {"id": "exp1.f3", "text": "Presented findings to a panel of 4 senior researchers.",
              "tags": ["presentation", "communication"], "numbers": ["4"]},
             {"id": "exp1.f4", "text": "Checked housing statistics against published datasets.",
              "tags": ["statistics", "data analysis", "attention to detail"], "numbers": []},
         ]},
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
               {"id": "sk3", "name": "Financial modelling", "evidence_fact_ids": ["exp1.f2"]},
               {"id": "sk4", "name": "Bloomberg", "evidence_fact_ids": []}],   # no proof
    "languages": [], "writing_style": {"avoid_phrases": ["passionate"]},
    "never_claim": ["CFA", "Bloomberg certification"],
}

DEMO_REQUIREMENTS = {
    "must_have": [{"text": "Experience of policy analysis and writing short briefings",
                   "quote": "Experience of policy analysis and writing short briefings"},
                  {"text": "Strong financial modelling skills", "quote": "Strong financial modelling skills"},
                  {"text": "Be a qualified CFA charterholder", "quote": "Be a qualified CFA charterholder"},
                  {"text": "Fluent Mandarin", "quote": "Fluent Mandarin"}],
    "nice_to_have": [{"text": "Python for data analysis", "quote": "Python for data analysis"}],
    "skills": [{"name": "Excel", "quote": "Strong Excel skills"},
               {"name": "Bloomberg", "quote": "Bloomberg terminal experience"}],
    "competencies": [{"text": "teamwork and communication", "quote": "teamwork and communication"}],
    "qualifications": [{"text": "Expected 2:1 degree in any discipline", "quote": "Expected 2:1 degree in any discipline"},
                       {"text": "First class degree preferred", "quote": "First class degree preferred"}],
    "stages": [], "application_questions": [], "deadline": "", "right_to_work_mentioned": False,
    "notes": [],
}


def demo():
    print("PIECE 3.4 - demo. Pure rules on fake data.\n")
    plan = match(DEMO_REQUIREMENTS, DEMO_MASTER)
    print("REQUIREMENT BY REQUIREMENT")
    for row in plan["requirements"]:
        print("- [%s] (%s) %s" % (row["status"], row["kind"], row["text"]))
        for m in row["matches"][:2]:
            print("      %2d  %s   because: %s" % (m["score"], m["fact_id"], m["reason"]))
        if row["why"]:
            print("      why: %s" % row["why"])
    print("\nQUALIFICATIONS (compared with education entries only)")
    for q in plan["qualifications"]:
        print("- [%s] %s | %s | %s" % (q["status"], q["text"], q["entry_label"], q["why"]))
    print("\nDO NOT CLAIM")
    for d in plan["do_not_claim"]:
        print("- %s (because of %s)" % (d["text"], d["term"]))
    print("\nGAPS")
    for g in plan["gaps"]:
        print("- %s: %s" % (g["kind"], g["why"]))
    print("\nOVERALL FACTS TO USE (top %d, at most %d per entry)" % (plan["top_n"], plan["per_entry_cap"]))
    for o in plan["overall"]:
        print("- %2d  %s  %s   because: %s" % (o["score"], o["fact_id"], o["entry_label"], o["reason"]))
    print("\nUNPROVEN SKILLS NOT USED: %s" % ", ".join(plan["unproven_skills_not_used"]))
    print("UNUSED STRONG FACTS (2+ tags, matched nothing): %s"
          % ", ".join(u["fact_id"] for u in plan["unused_strong_facts"]))


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    m = json.loads(json.dumps(DEMO_MASTER))       # a deep copy, so tests cannot break each other
    r = json.loads(json.dumps(DEMO_REQUIREMENTS))
    plan = match(r, m)

    # 1 tag match: policy + writing + research tags answer the policy requirement
    policy = [x for x in plan["requirements"] if "policy analysis" in x["text"]][0]
    assert policy["status"] == "met", "check 1: %s" % policy
    ids = [x["fact_id"] for x in policy["matches"]]
    assert "exp1.f1" in ids, "check 1b: %s" % ids
    assert any("tag: policy" in x["reason"] for x in policy["matches"]), "check 1c: reason not shown"
    # 2 synonym match: 'financial modelling' answers 'financial modelling'/'modelling'
    fin = [x for x in plan["requirements"] if "financial modelling" in x["text"]][0]
    assert fin["status"] == "met" and "exp1.f2" in [x["fact_id"] for x in fin["matches"]], "check 2"
    # 3 predicted grade is not 'meets'
    q1 = [q for q in plan["qualifications"] if "2:1" in q["text"]][0]
    assert q1["status"] == "predicted", "check 3: a predicted grade must not be 'meets', got %s" % q1["status"]
    # 4 a first-class requirement against a predicted 2:1 is 'below'
    q2 = [q for q in plan["qualifications"] if "First class" in q["text"]][0]
    assert q2["status"] == "below", "check 4: got %s (%s)" % (q2["status"], q2["why"])
    # 5 an achieved grade better than required is 'meets'
    m2 = json.loads(json.dumps(DEMO_MASTER))
    m2["education"][0]["grade"] = "First class"
    p2 = match({"qualifications": [{"text": "2:1 degree", "quote": "2:1 degree"}]}, m2)
    assert p2["qualifications"][0]["status"] == "meets", "check 5: %s" % p2["qualifications"][0]
    # 6 no grade in the requirement -> unknown, never a guess
    p3 = match({"qualifications": [{"text": "a degree in any discipline", "quote": "a degree"}]}, m2)
    assert p3["qualifications"][0]["status"] == "unknown", "check 6: %s" % p3["qualifications"][0]
    # 7 gaps are listed with a plain-English reason
    mandarin = [x for x in plan["requirements"] if "Mandarin" in x["text"]][0]
    assert mandarin["status"] == "gap", "check 7a: %s" % mandarin
    assert any("Mandarin" in g["why"] and "no evidence" in g["why"] for g in plan["gaps"]), "check 7b"
    # 8 never_claim is flagged and never counted as met
    cfa = [x for x in plan["requirements"] if "CFA" in x["text"]][0]
    assert cfa["status"] == "do_not_claim", "check 8a: %s" % cfa
    assert any(d["term"] == "CFA" for d in plan["do_not_claim"]), "check 8b"
    assert not any("CFA" in g["text"] for g in plan["gaps"]), "check 8c: never_claim must not be a plain gap"
    # 9 no more than per_entry_cap facts from one entry in the overall list
    counts = {}
    for o in plan["overall"]:
        counts[o["entry_id"]] = counts.get(o["entry_id"], 0) + 1
    assert all(v <= plan["per_entry_cap"] for v in counts.values()), "check 9: %s" % counts
    p9 = match(r, m, per_entry_cap=2)          # a tight cap must actually bite
    tight = {}
    for o in p9["overall"]:
        tight[o["entry_id"]] = tight.get(o["entry_id"], 0) + 1
    assert all(v <= 2 for v in tight.values()), "check 9b: %s" % tight
    # 10 an unproven skill is excluded from matching and listed separately
    bloom = [x for x in plan["requirements"] if x["text"] == "Bloomberg"][0]
    assert bloom["status"] == "gap", "check 10a: unproven skill must not match: %s" % bloom["matches"]
    assert "Bloomberg" in plan["unproven_skills_not_used"], "check 10b"
    # 11 deterministic: running twice gives the same order
    assert match(r, m)["overall"] == plan["overall"], "check 11: the order is not deterministic"
    # 12 top_n is respected
    assert len(plan["overall"]) <= plan["top_n"], "check 12"
    p4 = match(r, m, top_n=3)
    assert len(p4["overall"]) <= 3, "check 12b"
    # 13 the overall list is ordered by score, best first
    scores = [o["score"] for o in plan["overall"]]
    assert scores == sorted(scores, reverse=True), "check 13: %s" % scores
    # 14 a qualification is matched only against education, never against experience
    assert all(q["entry_id"] in ("edu1", "") for q in plan["qualifications"]), "check 14: %s" % plan["qualifications"]
    # 15 an empty requirement set gives empty results without an error
    p5 = match({}, m)
    assert p5["requirements"] == [] and p5["overall"] == [], "check 15"
    # 16 every match points at a fact that really exists
    facts = _all_facts(m)
    for row in plan["requirements"]:
        for x in row["matches"]:
            assert x["fact_id"] in facts, "check 16: unknown fact id %s" % x["fact_id"]
    # 17 the Excel skill requirement is met through the evidenced skill
    ex = [x for x in plan["requirements"] if x["text"] == "Excel"][0]
    assert ex["status"] == "met" and "exp1.f2" in [x["fact_id"] for x in ex["matches"]], "check 17"
    # 18 a fact needs two shared words before plain overlap counts (no single-word noise)
    p6 = match({"must_have": [{"text": "umbrella", "quote": "umbrella"}]}, m)
    assert p6["requirements"][0]["status"] == "gap", "check 18: %s" % p6["requirements"][0]
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
