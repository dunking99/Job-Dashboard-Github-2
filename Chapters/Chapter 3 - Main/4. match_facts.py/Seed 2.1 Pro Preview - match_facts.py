"""
=====================================================================
PIECE 3.4  -  CHAPTER 3: Tailoring
REQUIREMENT: Which of my facts answer which requirements, and where are the gaps?
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python match_facts.py --demo     |     python match_facts.py --selftest
Depends on: nothing (pure rules; consumes master profile dict and requirements dict from 3.3)
=====================================================================
"""
from __future__ import annotations
import re, json, argparse, copy
from typing import Optional

# ---------- Synonyms (two-way groups) ----------
SYN_GROUPS: list[list[str]] = [
    ["modelling", "modeling", "financial modelling", "financial modeling", "modelled", "modeled"],
    ["write", "writing", "drafting", "drafted", "wrote", "authored"],
    ["lead", "led", "captain", "president", "leadership", "led a team"],
    ["manage", "managed", "managing", "management", "oversaw"],
    ["analyse", "analyze", "analysis", "analytical", "analysed", "analyzed"],
    ["research", "researched", "investigated"],
    ["policy", "public policy", "policy analysis"],
    ["stakeholder", "stakeholders", "stakeholder management"],
    ["communicate", "communication", "presented", "presented to"],
    ["teamwork", "team", "worked in a team", "collaborated", "collaboration"],
    ["excel", "spreadsheet", "spreadsheets"],
    ["presentation", "presented", "presenting"],
    ["economics", "economic", "econometrics"],
    ["quantitative", "quant", "numerical", "statistics", "statistical"],
    ["valuation", "valuing", "dcf"],
]


# Build a map: word -> canonical form
def _build_canon_map() -> dict[str, str]:
    m: dict[str, str] = {}
    for grp in SYN_GROUPS:
        canon = sorted(grp, key=len)[-1]  # longest as canonical (arbitrary but stable)
        for w in grp:
            m[w.lower()] = canon.lower()
    return m

CANON = _build_canon_map()

STOP_WORDS = {
    "a","an","the","and","or","but","of","in","on","at","to","for","with","by","from",
    "as","is","are","was","were","be","been","being","this","that","these","those","you",
    "your","our","we","us","i","me","my","they","them","their","it","its","have","has",
    "had","do","does","did","will","would","can","could","should","may","might","must",
    "strong","excellent","good","ability","skill","skills","experience","role","roles",
    "required","desirable","essential","candidate","candidates","job","opportunity",
    "within","using","use","used","include","including","also","any","some","all",
    "related","relevant","ideal","ideally","proven","plus","familiarity","familiar",
    "knowledge","understanding","work","working","worked","applicant","applicants",
}

NUMBER_IN_TEXT = re.compile(r"[a-z]+", re.I)


def tokenise(s: str) -> list[str]:
    words = re.findall(r"[a-z]+", s.lower())
    out = []
    for w in words:
        if w in STOP_WORDS or len(w) <= 1:
            continue
        w = CANON.get(w, w)
        out.append(w)
    return out


def singular(w: str) -> str:
    # crude singularise
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("ses") or w.endswith("xes") or w.endswith("ches") or w.endswith("shes"):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def fact_signals(fact: dict) -> tuple[set[str], set[str]]:
    """Return (canon_tokens, numbers)."""
    text = fact.get("text", "")
    tags = fact.get("tags", [])
    numbers = set(str(n).strip().lower().replace(",", "") for n in fact.get("numbers", []))
    toks = set()
    for t in [text] + list(tags):
        for w in tokenise(t):
            toks.add(singular(w))
    return toks, numbers


def requirement_signals(text: str) -> set[str]:
    toks = set()
    for w in tokenise(text):
        toks.add(singular(w))
    return toks


def _grade_class(g: str) -> str:
    """Return 'first', '21', '22', 'masters', 'phd', 'unknown', 'degree', 'alevels', 'gcse'."""
    gl = g.lower()
    if "first class" in gl or gl.strip().startswith("first"):
        return "first"
    if re.search(r"\b2:?1\b", gl):
        return "21"
    if re.search(r"\b2:?2\b", gl):
        return "22"
    if "master" in gl or "msc" in gl or "ma" in gl or "mba" in gl:
        return "masters"
    if "phd" in gl or "doctorate" in gl:
        return "phd"
    if "a-level" in gl or " a level" in gl or gl.startswith("a level"):
        return "alevels"
    if "gcse" in gl:
        return "gcse"
    if "degree" in gl:
        return "degree"
    return "unknown"


def compare_qualification(req_text: str, edu_entries: list[dict]) -> dict:
    """Returns {'status': 'meets'|'predicted'|'below'|'unknown'|'no_requirement', 'match': {...} or None}."""
    req_class = _grade_class(req_text)
    if req_class == "unknown":
        # Try to find specific mention
        # "degree in any discipline" is just 'degree'
        if "any discipline" in req_text.lower():
            req_class = "degree"
        else:
            return {"status": "unknown", "match": None}

    ranking = {"gcse":0, "alevels":1, "degree":2, "22":3, "21":4, "first":5, "masters":6, "phd":7}
    req_rank = ranking.get(req_class, -1)

    best = None
    best_rank = -1
    best_status = "unknown"
    for e in edu_entries:
        g = (e.get("grade") or "").lower()
        # Normalise to a class
        if req_class in ("degree",):
            # having any education entry is a "meets"
            return {"status": "meets", "match": e}
        if req_class == "first":
            ecls = "first" if "first" in g else ("21" if "2:1" in g or "2.1" in g else ("22" if "2:2" in g else None))
        elif req_class == "21":
            ecls = "first" if "first" in g else ("21" if "2:1" in g or "2.1" in g else ("22" if "2:2" in g else None))
        elif req_class == "22":
            ecls = ("first" if "first" in g else
                    ("21" if "2:1" in g or "2.1" in g else
                     ("22" if "2:2" in g else None)))
        elif req_class == "masters":
            ecls = "masters" if ("master" in g or "msc" in g or "ma " in g) else None
        elif req_class == "phd":
            ecls = "phd" if "phd" in g else None
        else:
            ecls = None
        if not ecls:
            continue
        erank = ranking[ecls]
        is_predicted = "predict" in g
        status = None
        if erank > req_rank:
            status = "meets"  # higher than required
        elif erank == req_rank:
            status = "predicted" if is_predicted else "meets"
        else:
            status = "below"
        # Track best available
        if erank > best_rank:
            best_rank = erank
            best = e
            best_status = status
    if best is None:
        return {"status": "unknown", "match": None}
    return {"status": best_status, "match": best}


def _safe_get(d, *keys, default=None):
    cur = d
    for k in keys:
        if isinstance(cur, dict):
            cur = cur.get(k)
        else:
            return default
    return cur if cur is not None else default


# ---------- Main match function ----------
def match(requirements: dict, master: dict, top_n: int = 12, per_entry_cap: int = 5) -> dict:
    # Pull all facts with context
    from master_profile import all_facts  # local import so selftest can provide its own if needed
    facts = all_facts(master)

    # Build quick lookups
    skills_master = {s.get("name","").lower(): s for s in master.get("skills", [])}
    proven_skills = {name.lower() for name, s in skills_master.items() if s.get("evidence_fact_ids")}
    never_claim = [x.lower() for x in master.get("never_claim", [])]
    edu_entries = master.get("education", [])

    # Flatten all requirement items to iterate; tag each with a type
    req_items: list[dict] = []
    for item in requirements.get("must_have", []):
        req_items.append({"type": "must_have", "text": item.get("text",""), "quote": item.get("quote","")})
    for item in requirements.get("nice_to_have", []):
        req_items.append({"type": "nice_to_have", "text": item.get("text",""), "quote": item.get("quote","")})
    for item in requirements.get("skills", []):
        req_items.append({"type": "skill", "text": item.get("name",""), "quote": item.get("quote","")})
    for item in requirements.get("qualifications", []):
        req_items.append({"type": "qualification", "text": item.get("text",""), "quote": item.get("quote","")})
    for item in requirements.get("competencies", []):
        req_items.append({"type": "competency", "text": item.get("text",""), "quote": item.get("quote","")})

    results_by_req: list[dict] = []
    gaps: list[dict] = []
    do_not_claim_flags: list[dict] = []
    unproven_skills_not_used: list[str] = []

    # Fact -> list of (req_idx, score, reasons)
    fact_scores: dict[str, dict] = {}

    def add_score(fid: str, req_idx: int, score: int, reason_parts: list[str]):
        rec = fact_scores.setdefault(fid, {"total": 0, "matches": [], "per_entry_count": {}})
        rec["total"] += score
        rec["matches"].append({"req_idx": req_idx, "score": score, "reasons": list(reason_parts)})

    for ri, req in enumerate(req_items):
        rtype = req["type"]
        rtext = req["text"]
        rtext_l = rtext.lower()
        quote = req.get("quote","")

        # never_claim check first
        for nc in never_claim:
            if nc and nc in rtext_l:
                msg = f"Requirement mentions '{nc}' which is on your never_claim list. Do not claim it."
                do_not_claim_flags.append({"requirement": rtext, "flag": msg})

        if rtype == "qualification":
            cmp = compare_qualification(rtext, edu_entries)
            rec = {
                "type": rtype, "text": rtext, "quote": quote,
                "status": cmp["status"],
                "matching_facts": [],
            }
            if cmp["status"] in ("meets", "predicted") and cmp["match"]:
                # Add facts from that education entry
                for f in cmp["match"].get("facts", []):
                    rec["matching_facts"].append({"fact_id": f["id"], "score": 20, "reasons": ["in matching education entry"]})
                    add_score(f["id"], ri, 20, ["qualification match"])
                # Record a synthetic "qualification fact" (the grade itself is a property)
            elif cmp["status"] == "below":
                gaps.append({"type": rtype, "text": rtext, "reason": "Your highest grade is below what is asked."})
            elif cmp["status"] == "unknown":
                gaps.append({"type": rtype, "text": rtext, "reason": "No education entry could be matched to this requirement."})
            results_by_req.append(rec)
            continue

        if rtype == "skill":
            # Must be a proven skill
            if rtext_l in proven_skills:
                sk = skills_master[rtext_l]
                matching_facts = []
                for fid in sk.get("evidence_fact_ids", []):
                    if fid in facts:
                        matching_facts.append({"fact_id": fid, "score": 30, "reasons": [f"cited as evidence for skill '{rtext}'"]})
                        add_score(fid, ri, 30, [f"skill evidence: {rtext}"])
                if not matching_facts:
                    gaps.append({"type": rtype, "text": rtext, "reason": f"Skill '{rtext}' is on your profile but no evidence fact ids resolve."})
                    results_by_req.append({"type": rtype, "text": rtext, "quote": quote, "matching_facts": []})
                else:
                    results_by_req.append({"type": rtype, "text": rtext, "quote": quote, "matching_facts": matching_facts})
            else:
                # Check if it's an unproven skill (i.e. listed but without evidence)
                if rtext_l in skills_master and not skills_master[rtext_l].get("evidence_fact_ids"):
                    unproven_skills_not_used.append(rtext)
                gaps.append({"type": rtype, "text": rtext, "reason": f"No proven skill '{rtext}' in profile."})
                results_by_req.append({"type": rtype, "text": rtext, "quote": quote, "matching_facts": []})
            continue

        # must_have / nice_to_have / competency: text matching
        req_toks = requirement_signals(rtext + " " + quote)
        matching = []
        for fid, f in facts.items():
            ftoks, fnums = fact_signals(f)
            inter = req_toks & ftoks
            if not inter:
                continue
            reasons = [f"shared words: {', '.join(sorted(inter)[:6])}"]
            score = len(inter) * 2
            # Bonus for skill name overlap
            for sk_name in proven_skills:
                # check if skill name tokens are in fact and in requirement
                sk_toks = set(tokenise(sk_name))
                if sk_toks and sk_toks.issubset(ftoks) and sk_toks & req_toks:
                    score += 5
                    reasons.append(f"proven skill: {sk_name}")
            # Number matches (small bonus)
            # Numbers in the requirement? (rare but if e.g. "3 years" and fact has "3")
            req_nums = set(re.findall(r"\d[\d,]*", rtext))
            req_nums = {n.replace(",","") for n in req_nums}
            num_hit = req_nums & fnums
            if num_hit:
                score += 3 * len(num_hit)
                reasons.append(f"numbers: {','.join(sorted(num_hit))}")
            matching.append({"fact_id": fid, "score": score, "reasons": reasons})
            add_score(fid, ri, score, reasons)
        matching.sort(key=lambda m: (-m["score"], m["fact_id"]))
        if not matching:
            gaps.append({"type": rtype, "text": rtext, "reason": "No fact in the profile shares signals with this requirement."})
        results_by_req.append({"type": rtype, "text": rtext, "quote": quote, "matching_facts": matching[:5]})

    # Build overall best list, applying per-entry cap
    entry_counts: dict[str, int] = {}
    overall = []
    for fid, rec in sorted(fact_scores.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
        fctx = facts.get(fid)
        if not fctx:
            continue
        eid = fctx["entry_id"]
        if entry_counts.get(eid, 0) >= per_entry_cap:
            continue
        entry_counts[eid] = entry_counts.get(eid, 0) + 1
        overall.append({"fact_id": fid, "total_score": rec["total"], "matches": rec["matches"]})
        if len(overall) >= top_n:
            break

    # unused_strong_facts: facts with many tags that matched nothing
    unused_strong = []
    chosen_ids = {o["fact_id"] for o in overall}
    for fid, f in facts.items():
        if fid in chosen_ids:
            continue
        tags = f.get("tags", [])
        if len(tags) >= 2:
            unused_strong.append({"fact_id": fid, "tags": tags, "text": f["text"]})

    return {
        "by_requirement": results_by_req,
        "gaps": gaps,
        "do_not_claim": do_not_claim_flags,
        "unproven_skills_not_used": unproven_skills_not_used,
        "overall": overall,
        "unused_strong_facts": unused_strong[:10],
    }


# ---------- Demo / Selftest ----------
# We need a minimal master-profile to keep this piece self-contained; to avoid importing master_profile
# we duplicate a tiny sample (in real use, upstream tool connects them).
SAMPLE_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "", "location": "London", "links": []},
    "education": [
        {"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
         "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
         "facts": [
             {"id": "edu1.f1", "text": "Dissertation on central bank independence.", "tags": ["monetary policy", "research"], "numbers": []},
             {"id": "edu1.f2", "text": "Modules in macroeconomics and quantitative methods.", "tags": ["economics", "quantitative"], "numbers": []},
         ]},
    ],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank", "start": "2025-06", "end": "2025-08",
         "facts": [
             {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person team.", "tags": ["policy", "writing"], "numbers": ["3", "12"]},
             {"id": "exp1.f2", "text": "Analysed survey data in Excel for 2 reports.", "tags": ["excel", "analysis", "data"], "numbers": ["2"]},
             {"id": "exp1.f3", "text": "Collaborated with 4 analysts on a literature review.", "tags": ["teamwork", "research"], "numbers": ["4"]},
         ]},
        {"id": "exp2", "role": "Society President", "organisation": "Example Economics Society", "start": "2025-09", "end": "",
         "facts": [
             {"id": "exp2.f1", "text": "Led a team of 8 people to organise 6 speaker events.", "tags": ["leadership", "teamwork", "events"], "numbers": ["8", "6"]},
         ]},
    ],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [
        {"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""},
        {"id": "sk2", "name": "Python", "evidence_fact_ids": [], "level_note": ""},   # unproven
    ],
    "languages": [],
    "writing_style": {"tone": "plain", "avoid_phrases": [], "sentence_length": "short"},
    "never_claim": ["CFA", "Bloomberg certification"],
    "protected_fields": ["personal"],
}

SAMPLE_REQS = {
    "must_have": [
        {"text": "Strong policy analysis and writing skills", "quote": "Strong policy analysis and writing skills"},
        {"text": "Good team player", "quote": "Good team player"},
    ],
    "nice_to_have": [
        {"text": "Experience leading a team", "quote": "Experience leading a team"},
    ],
    "skills": [
        {"name": "Excel", "quote": "Proficient in Excel"},
        {"name": "Bloomberg", "quote": "Bloomberg experience desirable"},
        {"name": "Python", "quote": "Python a plus"},
    ],
    "qualifications": [
        {"text": "2:1 degree", "quote": "2:1 degree required"},
    ],
    "competencies": [
        {"text": "leadership", "quote": "demonstrated leadership"},
    ],
}


def run_demo():
    plan = match(SAMPLE_REQS, SAMPLE_MASTER)
    print(json.dumps(plan, indent=2))


def run_selftest():
    # 1. Tag/word overlap produces a match (writing -> exp1.f1 has writing tag)
    plan = match(SAMPLE_REQS, SAMPLE_MASTER)
    by_req = {r["text"]: r for r in plan["by_requirement"]}
    # 2. Synonym match: "leading a team" -> exp2.f1 (lead/led synonym, teamwork tag)
    lead_req = by_req.get("Experience leading a team")
    assert lead_req and lead_req["matching_facts"], lead_req
    assert any(m["fact_id"] == "exp2.f1" for m in lead_req["matching_facts"])
    # 3. Predicted 2:1 vs 2:1 required -> "predicted" not "meets"
    qual_req = by_req.get("2:1 degree")
    assert qual_req["status"] == "predicted", qual_req
    # 4. Gaps are listed for "Bloomberg" (never_claim and no fact)
    assert any(g["text"].lower() == "bloomberg" for g in plan["gaps"]), plan["gaps"]
    # 5. never_claim flag for Bloomberg (it appears on list and in requirements)
    assert any("bloomberg" in f["flag"].lower() for f in plan["do_not_claim"]), plan["do_not_claim"]
    # 6. Unproven skill Python excluded
    assert "python" in plan["unproven_skills_not_used"], plan
    # 7. Per-entry cap: even if all exp1 facts score, only up to 5 included
    #    we have 3 exp1 facts so cap 5 not binding here, but test with low cap
    plan2 = match(SAMPLE_REQS, SAMPLE_MASTER, top_n=20, per_entry_cap=2)
    exp1_in = [o for o in plan2["overall"] if o["fact_id"].startswith("exp1.")]
    assert len(exp1_in) <= 2, exp1_in
    # 8. Deterministic order: same inputs produce same ordering
    plan_b = match(SAMPLE_REQS, SAMPLE_MASTER)
    assert [o["fact_id"] for o in plan["overall"]] == [o["fact_id"] for o in plan_b["overall"]]
    # 9. Skill match: Excel must_have evidence fact
    excel_req = by_req.get("Excel")
    assert any(m["fact_id"] == "exp1.f2" for m in excel_req["matching_facts"])
    # 10. "below" grade when requirement is first class and profile has 2:1 predicted
    reqs_first = copy.deepcopy(SAMPLE_REQS)
    reqs_first["qualifications"] = [{"text": "first class degree", "quote": "First class degree required"}]
    plan_first = match(reqs_first, SAMPLE_MASTER)
    qr = [r for r in plan_first["by_requirement"] if r["type"] == "qualification"]
    assert qr[0]["status"] == "below", qr
    # 11. Empty requirements produces empty overall (no crash)
    plan_empty = match({"must_have": [], "nice_to_have": [], "skills": [], "qualifications": [], "competencies": []}, SAMPLE_MASTER)
    assert plan_empty["overall"] == []
    # 12. meeps: no "meets" for a predicted grade
    reqs_pred = copy.deepcopy(SAMPLE_REQS)
    reqs_pred["qualifications"] = [{"text": "2:1 degree", "quote": "2:1 (predicted) acceptable"}]
    plan_pred = match(reqs_pred, SAMPLE_MASTER)
    qr2 = [r for r in plan_pred["by_requirement"] if r["type"] == "qualification"][0]
    assert qr2["status"] == "predicted", qr2
    # 13. Word overlap finds teamwork fact for "Good team player"
    team_req = by_req.get("Good team player")
    assert any(m["fact_id"] in ("exp1.f3", "exp2.f1") for m in team_req["matching_facts"]), team_req
    # 14. gaps list includes leadership? No, we have exp2.f1 - check it does NOT appear in gaps
    assert not any(g.get("text","").lower() == "leadership" for g in plan["gaps"])
    # 15. never_claim "CFA" not in requirements -> no flag
    assert not any("cfa" in f["flag"].lower() for f in plan["do_not_claim"])

    print("SELFTEST PASSED")


def main():
    # If imported by another piece's test we allow using master_profile.all_facts; but for standalone
    # demo/selftest we use the embedded sample.
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.demo:
        run_demo()
    elif a.selftest:
        # Make sure all_facts is available locally without requiring import
        # The function uses `from master_profile import all_facts`; for standalone running we
        # supply a fallback so the selftest runs without master_profile on PYTHONPATH.
        try:
            import master_profile  # noqa
        except ImportError:
            # define a minimal all_facts that matches our SAMPLE_MASTER shape
            import sys, types
            mp = types.ModuleType("master_profile")
            def _all_facts(d):
                out = {}
                for sec in ("education","experience","projects","awards","extracurricular"):
                    for e in d.get(sec, []):
                        org = e.get("organisation") or e.get("institution") or ""
                        title = e.get("role") or e.get("degree") or ""
                        for f in e.get("facts", []):
                            out[f["id"]] = {
                                "id": f["id"], "text": f.get("text",""), "tags": f.get("tags",[]),
                                "numbers": f.get("numbers", []),
                                "section": sec, "entry_id": e.get("id",""),
                                "entry_title": title, "entry_org": org,
                                "entry_start": e.get("start",""), "entry_end": e.get("end",""),
                            }
                return out
            mp.all_facts = _all_facts
            sys.modules["master_profile"] = mp
        run_selftest()
    else:
        print("Use --demo or --selftest.")


if __name__ == "__main__":
    main()
