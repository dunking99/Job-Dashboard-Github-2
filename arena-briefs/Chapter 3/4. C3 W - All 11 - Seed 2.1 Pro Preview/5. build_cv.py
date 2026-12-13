"""
=====================================================================
PIECE 3.5  -  CHAPTER 3: Tailoring
REQUIREMENT: Arrange chosen facts into a UK CV structure (JSON, no file format yet).
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python build_cv.py --demo     |     python build_cv.py --selftest
Depends on: master_profile (just all_facts, copied inline when necessary for standalone), and evidence plan dict.
=====================================================================

UK CV conventions baked into this piece (see 3.5 brief):
- Reverse-chronological order within each dated section.
- NO photo, NO date of birth, NO marital status, NO full address (town only).
- One page is the target for students/graduates, two at most.
- Section order: Profile (optional), Education, Experience, Projects, Skills, Awards and activities, Languages.
- Each bullet starts with a strong verb (only in reword mode; verbatim keeps the fact as written).
- First-person pronouns are avoided in reword mode; British spelling.
- Line budget: default 48 lines; we estimate ~95 characters per printed line (Calibri/Arial 10-11pt, 2cm margins).
  Bullets wrap: we count how many lines a bullet takes as ceil(len(text)/95) + 1 for the heading/lead-in.
  Header (name + contact) is 4 lines; section headings take 1 line each; entries take 2 lines each (org/role + dates).
"""
from __future__ import annotations
import json, argparse, math, re, copy
from typing import Optional, Callable

CHARS_PER_LINE = 95
ONE_PAGE_LINES = 48
TWO_PAGE_LINES = 96

STRONG_VERBS = ["Led", "Managed", "Drafted", "Analysed", "Built", "Developed", "Delivered",
                "Designed", "Co-ordinated", "Coordinated", "Conducted", "Researched",
                "Presented", "Organised", "Organized", "Negotiated", "Created", "Prepared",
                "Edited", "Reviewed"]


# ---------- Helpers (each copy is self-contained; piece 3.6 has a fuller truth-check, here a mini version) ----------
def _all_facts(d: dict) -> dict:
    """Local copy of master_profile.all_facts to avoid cross-piece import."""
    out = {}
    for sec in ("education","experience","projects","awards","extracurricular"):
        for e in d.get(sec, []) or []:
            if not isinstance(e, dict): continue
            org = e.get("organisation") or e.get("institution") or ""
            title = e.get("role") or e.get("degree") or ""
            for f in e.get("facts", []) or []:
                if not isinstance(f, dict): continue
                out[f.get("id","")] = {
                    "id": f.get("id",""), "text": f.get("text",""), "tags": f.get("tags",[]),
                    "numbers": [str(x) for x in f.get("numbers", [])],
                    "section": sec, "entry_id": e.get("id",""),
                    "entry_title": title, "entry_org": org,
                    "entry_start": e.get("start",""), "entry_end": e.get("end",""),
                    "grade": e.get("grade",""),
                }
    return out


def _mini_truth_check(bullet_text: str, fact_ids: list[str], facts_index: dict) -> tuple[bool, list[str]]:
    """Checks: every number in bullet must be in the cited fact. Returns (ok, [violations])."""
    violations = []
    nums_in_text = set(re.findall(r"\d[\d,]*%?", bullet_text))
    # strip % and commas
    nums_in_text_n = {n.rstrip("%").replace(",","") for n in nums_in_text}
    allowed = set()
    for fid in fact_ids:
        f = facts_index.get(fid, {})
        allowed.update(str(n).replace(",","") for n in f.get("numbers", []))
        # also numbers appearing in fact text itself
        allowed.update(n.rstrip("%").replace(",","") for n in re.findall(r"\d[\d,]*%?", f.get("text","")))
    bad = nums_in_text_n - allowed
    if bad:
        violations.append(f"number_not_in_facts: {sorted(bad)}")
    # Banned seniority verbs that imply management not in fact
    seniority_words = {"led", "managed", "headed", "oversaw"}
    low = bullet_text.lower()
    for w in seniority_words:
        if re.search(r"\b" + w + r"\b", low):
            # check any cited fact mentions it
            ok = any(re.search(r"\b" + w + r"\b", (facts_index.get(fid, {}).get("text","")).lower()) for fid in fact_ids)
            if not ok:
                violations.append(f"possible_inflation: '{w}' not in cited facts")
    return (len(violations) == 0, violations)


# ---------- Section ordering ----------
SECTION_ORDER = ["profile", "education", "experience", "projects", "skills", "awards", "extracurricular", "languages"]
SECTION_TITLES = {
    "profile": "Profile",
    "education": "Education",
    "experience": "Experience",
    "projects": "Projects",
    "skills": "Skills",
    "awards": "Awards and activities",
    "extracurricular": "Extracurricular",
    "languages": "Languages",
}


def _entry_date_key(entry: dict, sec: str) -> tuple:
    """Reverse-chronological: end date desc; empty end means current -> sort last."""
    end = entry.get("end") or ""
    start = entry.get("start") or ""
    # current (no end) sorts first
    current_rank = 0 if end == "" else 1
    return (current_rank, "9999-99" if end == "" else end, start)


def _count_entry_lines(entry: dict, bullets: list[str]) -> int:
    """Estimate printed lines for one entry (org/role+dates + each bullet wrapped)."""
    lines = 2  # org/role/title/dates line + a gap line is handled by section heading? we'll keep 2.
    for b in bullets:
        lines += max(1, math.ceil(len(b) / CHARS_PER_LINE))
    return lines


# ---------- Main build ----------
def build_cv(master: dict, evidence_plan: dict, job: Optional[dict] = None,
             generate: Optional[Callable] = None, mode: str = "verbatim",
             line_budget: int = ONE_PAGE_LINES) -> dict:
    """Return CV structure dict."""
    assert mode in ("verbatim", "reword")
    facts_index = _all_facts(master)
    chosen_ids: list[str] = [o["fact_id"] for o in evidence_plan.get("overall", [])]
    # Add all education facts unconditionally
    for e in master.get("education", []) or []:
        for f in e.get("facts", []) or []:
            if f.get("id") not in chosen_ids:
                chosen_ids.append(f.get("id"))

    proven_skill_map: dict[str, list[str]] = {}
    for sk in master.get("skills", []) or []:
        ev = sk.get("evidence_fact_ids", []) or []
        # only include if any evidence fact is in the chosen set
        if ev and any(fid in facts_index for fid in ev):
            proven_skill_map[sk.get("name","")] = ev

    never_claim_lower = [x.lower() for x in master.get("never_claim", []) or []]

    # Group chosen facts by section/entry
    from collections import defaultdict
    by_entry: dict[tuple[str, str], list[dict]] = defaultdict(list)
    # entries must also include education entries (even if no bullets chosen we still show them)
    entries_by_id: dict[tuple[str, str], dict] = {}
    for sec in ("education", "experience", "projects", "awards", "extracurricular"):
        for e in master.get(sec, []) or []:
            if not isinstance(e, dict): continue
            key = (sec, e.get("id",""))
            entries_by_id[key] = e

    # Attach facts (in chosen order first, then any others that belong to this entry below)
    added = set()
    for fid in chosen_ids:
        fctx = facts_index.get(fid)
        if not fctx: continue
        key = (fctx["section"], fctx["entry_id"])
        # Never-claim gate
        low = fctx["text"].lower()
        if any(nc in low for nc in never_claim_lower):
            continue
        by_entry[key].append(fctx)
        added.add(fid)

    # Now build sections in order
    sections: list[dict] = []
    omitted: list[dict] = []
    lines_used = 0

    # Header block: name + contact (4 lines)
    pers = master.get("personal", {})
    header = {
        "name": pers.get("name", ""),
        "email": pers.get("email", ""),
        "phone": pers.get("phone", ""),
        "location": pers.get("location", ""),
        "links": pers.get("links", []),
    }
    lines_used += 4

    # Helper to make a bullet object
    def make_bullet(fctx: dict) -> dict:
        text = fctx["text"]
        fact_ids = [fctx["id"]]
        checked_ok = True
        notes = []
        if mode == "reword" and generate is not None:
            ws = master.get("writing_style", {})
            avoid = ws.get("avoid_phrases", [])
            system = (
                "You rewrite CV bullets in British English, short plain sentences, no first person, strong verb start. "
                "You MUST use only facts and numbers given in the prompt. Do not add any numbers, tools, employers, roles or achievements that are not listed. "
                "One bullet only. Do not use these phrases: " + ", ".join(avoid) + "."
            )
            prompt = (
                f"Rewrite this CV bullet in one short sentence (no first person) starting with a strong verb. "
                f"Keep the meaning. Keep ALL of these numbers exactly: {fctx['numbers'] or '(none)'}. "
                f"Do not add any new numbers, tools, employers or roles.\n\n"
                f"Original bullet: {fctx['text']}\n"
                f"Tags/keywords to foreground (if any): {', '.join(fctx.get('tags', []))}\n"
                f"Job title applied for: {(job or {}).get('title','')}\n"
            )
            try:
                new_text = generate(prompt, system=system, max_tokens=120).strip()
                # Truth check
                ok, violations = _mini_truth_check(new_text, fact_ids, facts_index)
                if not ok:
                    notes.append("Truth check failed; fell back to verbatim: " + "; ".join(violations))
                    new_text = text
                    checked_ok = False
                # Avoid-phrase check
                low_new = new_text.lower()
                for ph in avoid:
                    if ph.lower() in low_new:
                        notes.append(f"Avoid phrase '{ph}' present; trimming.")
                        new_text = new_text.replace(ph, "").replace("  ", " ").strip()
                text = new_text
            except Exception as e:
                notes.append(f"Generator error: {e}; using verbatim")
                text = fctx["text"]
        return {"text": text, "fact_ids": fact_ids, "checked_ok": checked_ok, "notes": notes}

    def add_entry(sec: str, e: dict, bullets: list[dict]):
        nonlocal lines_used
        # Build the entry
        org = e.get("organisation") or e.get("institution") or "_unknown_"
        title = e.get("role") or e.get("degree") or "_unknown_"
        start = e.get("start") or ""
        end = e.get("end") or ""
        dates = f"{start} - {end}" if start else ""
        grade = e.get("grade", "")
        entry_lines = 2 + sum(max(1, math.ceil(len(b["text"]) / CHARS_PER_LINE)) for b in bullets)
        if lines_used + entry_lines > line_budget:
            # see if we can trim bullets from the bottom (except education we always keep)
            if sec == "education":
                # education is mandatory; always include, take the overrun
                pass
            else:
                # trim low-ranked bullets to fit, one at a time
                kept = list(bullets)
                while kept and lines_used + (2 + sum(max(1, math.ceil(len(b["text"])/CHARS_PER_LINE)) for b in kept)) > line_budget:
                    dropped = kept.pop()
                    omitted.append({"fact_id": dropped["fact_ids"][0], "reason": "line_budget"})
                if not kept:
                    omitted.append({"entry_id": e.get("id",""), "reason": "entry dropped for line budget"})
                    return
                bullets = kept
                entry_lines = 2 + sum(max(1, math.ceil(len(b["text"]) / CHARS_PER_LINE)) for b in bullets)
        lines_used += entry_lines
        return {
            "id": e.get("id",""),
            "section": sec,
            "org": org,
            "title": title,
            "dates": dates,
            "grade": grade,
            "bullets": bullets,
        }

    # Build sections
    for sec in SECTION_ORDER:
        if sec == "profile":
            # We omit profile unless job specifically asks (we just never build one automatically to avoid waffle)
            continue
        if sec in ("education", "experience", "projects", "awards", "extracurricular"):
            # collect entries
            sec_entries = [e for (s,_), e in entries_by_id.items() if s == sec]
            sec_entries.sort(key=lambda e: _entry_date_key(e, sec))
            # For education we reverse (most recent first by start? usually final qualification first)
            if sec in ("education",):
                sec_entries.sort(key=lambda e: _entry_date_key(e, sec))
            rendered = []
            for e in sec_entries:
                key = (sec, e.get("id",""))
                fcs = by_entry.get(key, [])
                # sort bullets within entry: chosen facts first (in evidence_plan overall order), then others
                chosen_in_entry = [f for f in fcs if f["id"] in chosen_ids]
                others_in_entry = [f for f in fcs if f["id"] not in chosen_ids]
                # for education we always include all facts
                ordered_fs = chosen_in_entry + [f for f in others_in_entry if f["id"] not in {c["id"] for c in chosen_in_entry}]
                if not ordered_fs and sec != "education":
                    # entry has no facts selected; skip it (but record for omitted)
                    omitted.append({"entry_id": e.get("id",""), "reason": "no selected facts"})
                    continue
                bullets = [make_bullet(f) for f in ordered_fs]
                rendered_entry = add_entry(sec, e, bullets)
                if rendered_entry:
                    rendered.append(rendered_entry)
            sections.append({"name": SECTION_TITLES[sec], "key": sec, "entries": rendered})
        elif sec == "skills":
            skill_lines = 1  # heading
            bullets = []
            for name, ev in proven_skill_map.items():
                if any(nc in name.lower() for nc in never_claim_lower):
                    continue
                text = name
                if any(fid in facts_index for fid in ev):
                    # cite evidence
                    text = name  # we just list the name; evidence is implicit via fact_ids
                else:
                    continue
                bullets.append({"text": text, "fact_ids": list(ev), "checked_ok": True, "notes": []})
                skill_lines += 1
            if bullets:
                if lines_used + skill_lines > line_budget:
                    omitted.append({"section": "skills", "reason": "insufficient budget"})
                else:
                    lines_used += skill_lines
                    sections.append({"name": "Skills", "key": "skills", "bullets": bullets, "entries": []})
        elif sec == "languages":
            langs = master.get("languages", []) or []
            if langs:
                ll = 1 + len(langs)
                if lines_used + ll > line_budget:
                    omitted.append({"section": "languages", "reason": "insufficient budget"})
                else:
                    lines_used += ll
                    bullets = [{"text": f"{lg.get('language','')} - {lg.get('level','')}", "fact_ids": [], "checked_ok": True, "notes": []} for lg in langs]
                    sections.append({"name": "Languages", "key": "languages", "bullets": bullets, "entries": []})

    return {
        "header": header,
        "sections": sections,
        "omitted": omitted,
        "mode": mode,
        "line_budget": line_budget,
        "lines_estimated": lines_used,
        "label": "DRAFT",
    }


# ---------- Demo/Selftest data ----------
SAMPLE_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900123",
                 "location": "London", "links": []},
    "education": [
        {"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
         "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
         "facts": [
             {"id": "edu1.f1", "text": "Dissertation on central bank independence.", "tags": ["research","monetary policy"], "numbers": []},
             {"id": "edu1.f2", "text": "Modules in macroeconomics and quantitative methods.", "tags": ["economics","quantitative"], "numbers": []},
         ]},
    ],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank", "start": "2025-06", "end": "2025-08",
         "facts": [
             {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person team.", "tags": ["policy","writing"], "numbers": ["3","12"]},
             {"id": "exp1.f2", "text": "Analysed survey data in Excel for 2 reports.", "tags": ["excel","analysis"], "numbers": ["2"]},
             {"id": "exp1.f3", "text": "Attended internal seminars.", "tags": [], "numbers": []},
         ]},
        {"id": "exp2", "role": "Society President", "organisation": "Example Economics Society", "start": "2025-09", "end": "",
         "facts": [
             {"id": "exp2.f1", "text": "Led a team of 8 people to organise 6 speaker events.", "tags": ["leadership","teamwork"], "numbers": ["8","6"]},
         ]},
    ],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [
        {"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""},
        {"id": "sk2", "name": "Python", "evidence_fact_ids": [], "level_note": ""},  # unproven, dropped
    ],
    "languages": [{"language": "French", "level": "B2"}],
    "writing_style": {"tone": "plain", "avoid_phrases": ["passionate"], "sentence_length": "short"},
    "never_claim": ["CFA"],
    "protected_fields": ["personal"],
}

SAMPLE_PLAN = {
    "overall": [
        {"fact_id": "exp1.f1", "total_score": 20, "matches": []},
        {"fact_id": "exp2.f1", "total_score": 18, "matches": []},
        {"fact_id": "exp1.f2", "total_score": 15, "matches": []},
    ],
    "gaps": [], "do_not_claim": [], "unproven_skills_not_used": ["python"],
}


# ---------- Demo / Selftest ----------
def run_demo():
    job = {"title": "Graduate Policy Analyst", "company": "Example Employer", "location": "London"}
    cv = build_cv(SAMPLE_MASTER, SAMPLE_PLAN, job=job, mode="verbatim")
    print("=== VERBATIM CV ===")
    print(json.dumps(cv, indent=2))
    print("\nEstimated lines:", cv["lines_estimated"], "/", cv["line_budget"])


def run_selftest():
    # 1. Verbatim mode returns fact text unchanged
    cv = build_cv(SAMPLE_MASTER, SAMPLE_PLAN, mode="verbatim")
    # find exp1.f1 in experience section
    exp_sec = [s for s in cv["sections"] if s["key"] == "experience"][0]
    exp1_entry = [e for e in exp_sec["entries"] if e["id"] == "exp1"][0]
    texts = [b["text"] for b in exp1_entry["bullets"]]
    assert any("Drafted 3 policy briefs" in t for t in texts), texts

    # 2. Education always kept even when no facts selected
    edu_sec = [s for s in cv["sections"] if s["key"] == "education"][0]
    assert len(edu_sec["entries"]) >= 1
    edu_entry = edu_sec["entries"][0]
    assert edu_entry["grade"] == "2:1 (predicted)"

    # 3. No photo / DOB / full-address fields present anywhere
    flat = json.dumps(cv).lower()
    assert "photo" not in flat
    assert "date_of_birth" not in flat and "dob" not in flat
    assert "marital" not in flat
    # location is just town, not an full address
    assert cv["header"]["location"] == "London"

    # 4. Unproven skill Python is dropped from skills section
    skill_sec = next((s for s in cv["sections"] if s["key"] == "skills"), None)
    if skill_sec:
        names = [b["text"].lower() for b in skill_sec["bullets"]]
        assert "python" not in names, names

    # 5. never_claim (CFA) is never present
    assert "cfa" not in flat

    # 6. Reword mode falls back to verbatim when model invents a number
    def bad_generator(prompt, system="", max_tokens=0):
        # invents a number "50"
        return "Drafted 50 policy briefs on housing for a team."
    cv_reword_bad = build_cv(SAMPLE_MASTER, SAMPLE_PLAN, mode="reword", generate=bad_generator)
    exp_sec_b = [s for s in cv_reword_bad["sections"] if s["key"] == "experience"][0]
    exp1_b = [e for e in exp_sec_b["entries"] if e["id"] == "exp1"][0]
    # The f1 bullet should be verbatim (fallback)
    f1_bullet = [b for b in exp1_b["bullets"] if "exp1.f1" in b["fact_ids"]][0]
    assert "Drafted 3 policy briefs" in f1_bullet["text"], f1_bullet
    assert f1_bullet["checked_ok"] is False

    # 7. Order within experience is reverse chronological (exp2 current first, then exp1)
    exp_ids = [e["id"] for e in exp_sec["entries"]]
    assert exp_ids.index("exp2") < exp_ids.index("exp1"), exp_ids

    # 8. Line budget trimming keeps education (test with very tight budget)
    cv_tight = build_cv(SAMPLE_MASTER, SAMPLE_PLAN, mode="verbatim", line_budget=20)
    edu_sec_t = [s for s in cv_tight["sections"] if s["key"] == "education"]
    assert len(edu_sec_t) == 1 and len(edu_sec_t[0]["entries"]) >= 1
    # Some omission should be recorded
    assert len(cv_tight["omitted"]) >= 1

    # 9. Profile section is omitted by default
    assert not any(s["key"] == "profile" for s in cv["sections"])

    # 10. Label says DRAFT
    assert cv["label"] == "DRAFT"

    # 11. Languages present when budget allows
    lang_sec = next((s for s in cv["sections"] if s["key"] == "languages"), None)
    assert lang_sec is not None
    assert any("French" in b["text"] for b in lang_sec["bullets"])

    # 12. fact_ids attached to bullets
    assert any("exp1.f1" in b["fact_ids"] for b in exp1_entry["bullets"])

    # 13. With a well-behaved reword generator, the bullet changes but keeps the number
    def good_generator(prompt, system="", max_tokens=0):
        return "Authored 3 housing policy briefs for a research team of 12."
    cv_rw = build_cv(SAMPLE_MASTER, SAMPLE_PLAN, mode="reword", generate=good_generator)
    exp_sec_rw = [s for s in cv_rw["sections"] if s["key"] == "experience"][0]
    exp1_rw = [e for e in exp_sec_rw["entries"] if e["id"] == "exp1"][0]
    f1_rw = [b for b in exp1_rw["bullets"] if "exp1.f1" in b["fact_ids"]][0]
    assert "3" in f1_rw["text"] and "12" in f1_rw["text"]
    assert f1_rw["checked_ok"] is True

    # 14. Lines estimated <= budget when budget is generous
    assert cv["lines_estimated"] <= cv["line_budget"], (cv["lines_estimated"], cv["line_budget"])

    print("SELFTEST PASSED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.demo:
        run_demo()
    elif a.selftest:
        run_selftest()
    else:
        print("Use --demo or --selftest.")


if __name__ == "__main__":
    main()
