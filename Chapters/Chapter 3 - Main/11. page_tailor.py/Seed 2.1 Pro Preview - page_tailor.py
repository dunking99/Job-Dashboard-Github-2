"""
=====================================================================
PIECE 3.11  -  CHAPTER 3: Tailoring
REQUIREMENT: The page where I tailor one application (one job at a time).
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  streamlit run page_tailor.py
             python page_tailor.py --selftest
Depends on: streamlit. This page does NOT import pieces 3.1-3.10. It uses simple stand-in
            functions marked "# STAND-IN for piece 3.x: replace with the real piece when connected".
=====================================================================
"""
from __future__ import annotations
import json, re, argparse, datetime, hashlib, sqlite3, pathlib
from typing import Optional

# ---------- Pure function used in the selftest: can_approve ----------
def can_approve(violations: list[dict], stale: bool, snippet_only: bool) -> tuple[bool, str]:
    """Returns (ok, reason)."""
    if snippet_only:
        return False, "The description is only a snippet; fetch the full text before approving."
    if stale:
        return False, "This draft is out of date with your profile or the job text; regenerate."
    if violations:
        return False, f"{len(violations)} truth-check violation(s) remain."
    return True, "ok"


# ============================================================
# Streamlit page (only loaded if invoked with streamlit)
# ============================================================
def run_streamlit():
    import streamlit as st
    st.set_page_config(page_title="Piece 3.11 - Tailor one application", layout="wide")
    st.info("**PIECE 3.11 | CHAPTER 3: Tailoring | Tailor one job application (screen/flow only)**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.markdown("""
        **Does:** Implements the screen flow for picking one shortlisted job, seeing extracted requirements,
        seeing an evidence plan, generating draft CV + cover letter, running a minimal truth check,
        editing the drafts, and approving only when all violations are fixed.
        **Does NOT:** use the real 3.3-3.10 pieces; it uses simple stand-in functions that work on fake data
        so this page can be developed and tested on its own.
        """)

    here = pathlib.Path(__file__).parent
    demo_db = here / "shortlist_demo.sqlite"

    # ---------- STAND-IN for piece 3.10 (version store) ----------
    # We use st.session_state to stand in for the documents table.
    if "versions" not in st.session_state:
        st.session_state.versions = []  # list of dicts

    # ---------- STAND-IN for demo shortlist DB ----------
    def _ensure_demo_db():
        conn = sqlite3.connect(demo_db)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shortlist (
                merged_id TEXT PRIMARY KEY,
                company TEXT, title TEXT, location TEXT, closing_date TEXT,
                description TEXT, apply_url TEXT, status TEXT
            )
        """)
        conn.commit()
        n = conn.execute("SELECT COUNT(*) FROM shortlist").fetchone()[0]
        if n == 0:
            conn.executemany(
                "INSERT INTO shortlist(merged_id, company, title, location, closing_date, description, apply_url, status) VALUES (?,?,?,?,?,?,?,?)",
                [
                    ("job_policya", "Example Employer", "Graduate Policy Analyst", "London", "2026-03-15",
                     "Graduate Policy Analyst role.\n\nRequirements\n- Strong policy analysis and writing skills\n- Good team player\n- Proficient in Excel\n- 2:1 degree required\n\nDesirable\n- Interest in housing policy\n\nClosing date: 15 March 2026.\n\nWhy do you want to work here? Describe a time you worked in a team.",
                     "https://example.invalid/apply/policya", "open"),
                    ("job_financeb", "Global Bank", "Graduate Finance Scheme", "London", "2026-01-10",
                     "Graduate Finance Scheme. Requirements: 2:1 in any discipline, strong analytical skills, Excel. Stages: online test, assessment centre. Do you have the right to work in the UK?",
                     "https://example.invalid/apply/financeb", "open"),
                    ("job_snippetc", "Vague Co", "Mystery Role", "London", "",
                     "We have an exciting opportunity. Apply soon.",
                     "https://example.invalid/apply/snippetc", "open"),
                ])
            conn.commit()
        conn.close()
    _ensure_demo_db()

    # STAND-IN master profile (demo only; page 3.1 handles real editing)
    DEMO_MASTER = {
        "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900123", "location": "London", "links": []},
        "education": [
            {"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
             "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
             "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                        "tags": ["research","monetary policy"], "numbers": []}]},
        ],
        "experience": [
            {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
             "start": "2025-06", "end": "2025-08",
             "facts": [
                 {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person team.",
                  "tags": ["policy","writing"], "numbers": ["3","12"]},
                 {"id": "exp1.f2", "text": "Analysed survey data in Excel.", "tags": ["excel","analysis"], "numbers": []},
             ]},
            {"id": "exp2", "role": "Society President", "organisation": "Example Economics Society",
             "start": "2025-09", "end": "",
             "facts": [{"id": "exp2.f1", "text": "Led a team of 8 people to organise 6 events.",
                        "tags": ["leadership","teamwork"], "numbers": ["8","6"]}]},
        ],
        "projects": [], "awards": [], "extracurricular": [],
        "skills": [
            {"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""},
        ],
        "languages": [{"language": "French", "level": "B2"}],
        "writing_style": {"tone": "plain", "avoid_phrases": ["passionate"]},
        "never_claim": ["CFA", "Bloomberg certification"],
    }

    # ---------- STAND-IN for piece 3.3 (extract requirements) ----------
    def _standin_extract_reqs(desc: str) -> dict:
        must, nice, skills, quals, comps, stages, questions = [], [], [], [], [], [], []
        rtw = False
        lines = [ln.strip() for ln in desc.splitlines() if ln.strip()]
        section = None
        for ln in lines:
            low = ln.lower().rstrip(":")
            if low in ("requirements", "essential", "must have", "about you"):
                section = "must"; continue
            if low in ("desirable", "nice to have"):
                section = "nice"; continue
            if low in ("skills", "qualifications"):
                section = low; continue
            if re.match(r"^\s*(?:[-*•]|\d+\.)", ln):
                body = re.sub(r"^\s*(?:[-*•]|\d+\.)\s*", "", ln).strip()
                if section == "must":
                    must.append({"text": body, "quote": body})
                elif section == "nice":
                    nice.append({"text": body, "quote": body})
                else:
                    # keyword classification
                    if "excel" in body.lower(): skills.append({"name":"Excel","quote":body})
                    elif "2:1" in body or "degree" in body.lower(): quals.append({"text": body, "quote": body})
                    elif "team" in body.lower(): comps.append({"text": "teamwork", "quote": body})
                    elif "analytical" in body.lower(): comps.append({"text": "analytical thinking", "quote": body})
                    else: must.append({"text": body, "quote": body})
            elif ln.endswith("?") and len(ln) < 200:
                questions.append(ln)
        if re.search(r"right to work|visa", desc, re.I): rtw = True
        for st in ["online test", "assessment centre", "video interview", "hirevue", "telephone interview"]:
            if st in desc.lower(): stages.append(st)
        # deadline
        deadline = ""
        m = re.search(r"closing date:\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})", desc, re.I)
        if m:
            # parse UK
            months = {"january":1,"february":2,"march":3,"april":4,"may":5,"june":6,"july":7,"august":8,"september":9,"october":10,"november":11,"december":12}
            parts = m.group(1).split()
            try:
                d = int(re.sub(r"(st|nd|rd|th)","", parts[0])); mo = months[parts[1].lower()]; y = int(parts[2])
                deadline = f"{y:04d}-{mo:02d}-{d:02d}"
            except Exception:
                deadline = ""
        return {"must_have": must, "nice_to_have": nice, "skills": skills,
                "qualifications": quals, "competencies": comps,
                "deadline": deadline, "stages": stages,
                "application_questions": questions,
                "right_to_work_mentioned": rtw, "notes": []}

    # ---------- STAND-IN for piece 3.4 (match facts) ----------
    def _standin_match(reqs: dict, master: dict):
        # index facts
        findex = {}
        for sec in ("education","experience","projects","awards","extracurricular"):
            for e in master.get(sec, []):
                for f in e.get("facts", []):
                    findex[f["id"]] = {**f, "entry_title": e.get("role") or e.get("degree",""),
                                       "entry_org": e.get("organisation") or e.get("institution","")}
        by_req, gaps, overall, do_not_claim = [], [], [], []
        all_reqs = []
        for lst, t in [(reqs["must_have"],"must_have"), (reqs["nice_to_have"],"nice_to_have"),
                       (reqs["skills"],"skill"), (reqs["qualifications"],"qualification"),
                       (reqs["competencies"],"competency")]:
            for r in lst:
                all_reqs.append({**r, "type": t})
        # never_claim matching
        for nc in master.get("never_claim", []):
            for r in all_reqs:
                txt = (r.get("text") or r.get("name") or "").lower()
                if nc.lower() in txt:
                    do_not_claim.append({"requirement": r.get("text") or r.get("name"),
                                         "flag": f"You listed '{nc}' as never_claim. Do not claim it."})
        # very simple keyword scoring
        scored = {}
        for r in all_reqs:
            rtext = (r.get("text") or r.get("name") or "").lower()
            matches = []
            r_toks = set(re.findall(r"[a-z]+", rtext))
            for fid, f in findex.items():
                f_toks = set(re.findall(r"[a-z]+", (f["text"] + " " + " ".join(f.get("tags",[]))).lower()))
                score = len(r_toks & f_toks)
                # skill evidence
                if r["type"] == "skill":
                    for sk in master["skills"]:
                        if sk["name"].lower() == rtext and fid in sk.get("evidence_fact_ids", []):
                            score += 10
                if score > 0:
                    matches.append({"fact_id": fid, "score": score,
                                    "reasons": [f"keyword overlap with: {', '.join(sorted(r_toks & f_toks))}"]})
            matches.sort(key=lambda m: -m["score"])
            if not matches:
                gaps.append({"type": r["type"], "text": r.get("text") or r.get("name",""),
                             "reason": "no matching fact"})
            by_req.append({"type": r["type"], "text": r.get("text") or r.get("name",""),
                           "quote": r.get("quote",""), "matching_facts": matches[:3]})
            for m in matches[:2]:
                scored[m["fact_id"]] = scored.get(m["fact_id"], 0) + m["score"]
        # overall top facts
        overall = sorted([{"fact_id": fid, "total_score": s} for fid, s in scored.items()],
                         key=lambda x: -x["total_score"])[:10]
        return {"by_requirement": by_req, "gaps": gaps, "do_not_claim": do_not_claim,
                "overall": overall, "unused_strong_facts": [], "unproven_skills_not_used": []}

    # ---------- STAND-IN for piece 3.5 (build CV) ----------
    def _standin_build_cv(master, plan, job):
        findex = {}
        for sec in ("education","experience","projects","awards","extracurricular"):
            for e in master.get(sec, []):
                org = e.get("organisation") or e.get("institution","")
                title = e.get("role") or e.get("degree","")
                for f in e.get("facts", []):
                    findex[f["id"]] = {**f, "org": org, "title": title,
                                       "dates": f"{e.get('start','')} - {e.get('end','')}",
                                       "grade": e.get("grade",""), "entry_id": e.get("id",""),
                                       "section": sec}
        chosen = [o["fact_id"] for o in plan["overall"]]
        # add all education facts
        for fid in findex:
            if findex[fid]["section"] == "education" and fid not in chosen:
                chosen.append(fid)
        sections = []
        # education section (always)
        edu_entries = {}
        exp_entries = {}
        for fid in chosen:
            f = findex.get(fid)
            if not f: continue
            bucket = edu_entries if f["section"] == "education" else exp_entries
            bucket.setdefault(f["entry_id"], {"org": f["org"], "title": f["title"], "dates": f["dates"],
                                              "grade": f.get("grade",""), "bullets": []})
            bucket[f["entry_id"]]["bullets"].append({"text": f["text"], "fact_ids": [fid],
                                                     "checked_ok": True, "notes": []})
        sections.append({"name": "Education", "key": "education",
                         "entries": list(edu_entries.values()), "bullets": []})
        sections.append({"name": "Experience", "key": "experience",
                         "entries": list(exp_entries.values()), "bullets": []})
        # skills
        skill_bullets = []
        for sk in master.get("skills", []):
            if sk.get("evidence_fact_ids"):
                skill_bullets.append({"text": sk["name"], "fact_ids": sk["evidence_fact_ids"],
                                      "checked_ok": True, "notes": []})
        if skill_bullets:
            sections.append({"name": "Skills", "key": "skills", "entries": [], "bullets": skill_bullets})
        langs = [{"text": f"{l['language']} - {l['level']}", "fact_ids": [],
                  "checked_ok": True, "notes": []} for l in master.get("languages", [])]
        if langs:
            sections.append({"name": "Languages", "key": "languages", "entries": [], "bullets": langs})
        return {"header": {"name": master["personal"]["name"], "email": master["personal"]["email"],
                           "phone": master["personal"]["phone"], "location": master["personal"]["location"],
                           "links": master["personal"].get("links", [])},
                "sections": sections, "omitted": [], "mode": "verbatim",
                "line_budget": 48, "lines_estimated": 30, "label": "DRAFT"}

    # ---------- STAND-IN for piece 3.6 (mini truth check for page) ----------
    def _standin_truth_check(text: str, fact_ids: list[str], master: dict, job_text: str = ""):
        violations, warnings = [], []
        findex = {}
        for sec in ("education","experience","projects","awards","extracurricular"):
            for e in master.get(sec, []):
                for f in e.get("facts", []):
                    findex[f["id"]] = f
        # numbers
        allowed_nums = set()
        for fid in fact_ids:
            f = findex.get(fid, {})
            for n in f.get("numbers", []): allowed_nums.add(str(n).replace(",",""))
            for n in re.findall(r"\d[\d,]*", f.get("text","")): allowed_nums.add(n.replace(",",""))
        for n in re.findall(r"\d[\d,]*", text):
            if n.replace(",","") not in allowed_nums:
                violations.append({"type": "number_not_in_facts", "text": n,
                                   "why": f"Number '{n}' not in cited facts", "severity": "violation"})
        # never_claim
        low = text.lower()
        for nc in master.get("never_claim", []):
            if nc.lower() in low:
                violations.append({"type": "never_claim", "text": nc, "why": f"'{nc}' on your never_claim list",
                                   "severity": "violation"})
        # banned filler
        for ph in master.get("writing_style", {}).get("avoid_phrases", []):
            if ph.lower() in low:
                warnings.append({"type": "banned_filler", "text": ph,
                                 "why": f"'{ph}' is on your avoid list", "severity": "warning"})
        return {"ok": len(violations) == 0, "violations": violations, "warnings": warnings}

    # ---------- STAND-IN for piece 3.7 (cover letter) ----------
    def _standin_build_letter(master, plan, job, reqs):
        strongest_id = plan["overall"][0]["fact_id"] if plan["overall"] else ""
        strongest_text = ""
        for sec in master.get("experience", []) + master.get("education", []):
            for f in sec.get("facts", []):
                if f["id"] == strongest_id:
                    strongest_text = f["text"]
        paras = [
            {"kind": "opening",
             "text": f"Dear Hiring Manager,\n\nI am writing to apply for the {job['title']} at {job['company']}. My experience in {strongest_text.lower()[0:60]} makes me a strong fit.",
             "fact_ids": [strongest_id] if strongest_id else [],
             "checked_ok": True, "notes": []},
            {"kind": "evidence_1",
             "text": "At my previous role I " + strongest_text.lower() if strongest_text else "I have relevant experience.",
             "fact_ids": [strongest_id] if strongest_id else [],
             "checked_ok": True, "notes": []},
            {"kind": "close",
             "text": "I would welcome the chance to discuss my application. Yours sincerely,\n" + master["personal"]["name"],
             "fact_ids": [], "checked_ok": True, "notes": []},
        ]
        full = "\n\n".join(p["text"] for p in paras)
        return {"label": "DRAFT", "paragraphs": paras, "full_text": full,
                "word_count": len(full.split()), "salutation": "Dear Hiring Manager,",
                "omitted": ["motivation: stand-in does not build motivation paragraph"],
                "notes": []}

    # ---------- STAND-IN for piece 3.8 (draft answers) ----------
    def _standin_draft_answers(questions, master, plan, job):
        out = []
        # protected patterns
        protected = [("right to work / visa", re.compile(r"right to work|visa|sponsorship|nationality", re.I)),
                     ("criminal convictions", re.compile(r"conviction|criminal", re.I)),
                     ("diversity monitoring", re.compile(r"gender|ethnicity|religion|sexuality", re.I)),
                     ("salary expectations", re.compile(r"salary expectation", re.I)),
                     ("declarations", re.compile(r"i confirm|i declare", re.I)),
                     ("references", re.compile(r"\breferences\b|\breferee", re.I)),
                     ("consent", re.compile(r"consent|gdpr", re.I)),
                     ("notice / start date", re.compile(r"notice period|start date", re.I))]
        for q in questions:
            q = q.strip()
            if not q: continue
            kind = "draft"; category = ""
            for label, rx in protected:
                if rx.search(q):
                    kind = "answer_yourself"; category = label; break
            limit_m = re.search(r"(\d+)\s*words?", q, re.I)
            limit = int(limit_m.group(1)) if limit_m else None
            if kind == "answer_yourself":
                out.append({"question": q, "kind": kind, "category": category, "text": "",
                            "fact_ids": [], "word_limit": limit, "word_count": 0,
                            "checked_ok": False,
                            "notes": [f"Protected category '{category}': answer this yourself."]})
                continue
            # pick first overall fact
            fid = plan["overall"][0]["fact_id"] if plan["overall"] else ""
            # find fact text
            ftext = ""
            for sec in master.get("experience", []) + master.get("education", []):
                for f in sec.get("facts", []):
                    if f["id"] == fid: ftext = f["text"]
            draft_text = f"DRAFT: edit before use.\n\n[Stand-in STAR answer based on {fid}] {ftext}"
            check = _standin_truth_check(draft_text, [fid] if fid else [], master)
            out.append({"question": q, "kind": "draft", "text": draft_text,
                        "fact_ids": [fid] if fid else [], "word_limit": limit,
                        "word_count": len(draft_text.split()),
                        "checked_ok": check["ok"],
                        "notes": ["Stand-in draft; replace with piece 3.8 output when connected."]})
        return out

    # ---------- STAND-IN hashes ----------
    def _json_hash(d) -> str:
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]

    master_hash = _json_hash(DEMO_MASTER)

    # ---------- Load shortlist ----------
    conn = sqlite3.connect(demo_db)
    jobs = conn.execute("SELECT * FROM shortlist").fetchall()
    conn.close()

    # Step 1: pick a job
    st.subheader("1. Pick a shortlisted job")
    job_labels = []
    for j in jobs:
        deadline = j["closing_date"] or ""
        days = ""
        if deadline:
            try:
                dd = datetime.date.fromisoformat(deadline)
                delta = (dd - datetime.date.today()).days
                days = f" ({'closed' if delta < 0 else f'{delta} days left'})"
            except Exception:
                pass
        label = f"{j['company']} - {j['title']} - {j['location']} | deadline {deadline}{days}"
        job_labels.append(label)
    if not job_labels:
        st.warning("No shortlisted jobs in the demo shortlist.")
        st.stop()
    chosen_idx = st.selectbox("Job", range(len(jobs)), format_func=lambda i: job_labels[i])
    job_row = jobs[chosen_idx]
    job = dict(zip(["merged_id","company","title","location","closing_date","description","apply_url","status"], job_row))

    # Snippet warning
    desc = job["description"] or ""
    snippet_only = len(desc.strip()) < 250
    if snippet_only:
        st.warning(f"This job has only a short description ({len(desc)} chars). Tailoring needs the full text. The page will stop here until you fetch it.")
        with st.expander("Show description anyway"):
            st.write(desc)
        st.stop()

    # Step 2: extract requirements (stand-in)
    st.subheader("2. Requirements (extracted)")
    reqs = _standin_extract_reqs(desc)
    plan = _standin_match(reqs, DEMO_MASTER)
    job_hash = _json_hash(desc)

    # Status lights per requirement
    gap_texts = {g["text"].lower() for g in plan["gaps"]}
    dnc_texts = {d["flag"] for d in plan["do_not_claim"]}
    for r in plan["by_requirement"]:
        txt = r["text"]
        if any(nc in txt.lower() for nc in [x.lower() for x in DEMO_MASTER["never_claim"]]):
            st.error(f"🛑 DO NOT CLAIM: {txt}  — quote: {r['quote'][:80]}")
        elif r.get("matching_facts"):
            st.success(f"✅ Met: {txt}  — matched {len(r['matching_facts'])} fact(s)  — quote: {r['quote'][:80]}")
        else:
            st.warning(f"⚠️ Gap: {txt}  — no matching fact  — quote: {r['quote'][:80]}")
    with st.expander("Stages / deadline / questions"):
        st.write("Deadline:", reqs.get("deadline") or "_unknown_")
        st.write("Stages:", reqs.get("stages"))
        st.write("Right to work mentioned:", reqs.get("right_to_work_mentioned"))
        st.write("Questions detected:", reqs.get("application_questions"))

    # Step 3: evidence plan
    st.subheader("3. Evidence plan")
    included_fids = set()
    for o in plan["overall"]:
        fid = o["fact_id"]
        include = st.checkbox(f"Include fact `{fid}` (score {o['total_score']})", value=True, key=f"inc_{fid}")
        if include:
            included_fids.add(fid)
        # find fact to show source
        for sec in ("education","experience","projects","awards","extracurricular"):
            for e in DEMO_MASTER.get(sec, []):
                for f in e.get("facts", []):
                    if f["id"] == fid:
                        st.caption(f"  Source: {e.get('organisation') or e.get('institution','')} - {e.get('role') or e.get('degree','')} | {f['text']}")
    plan["overall"] = [o for o in plan["overall"] if o["fact_id"] in included_fids]

    # Step 4: Generate
    st.subheader("4. Drafts")
    if st.button("Generate drafts (stand-in)"):
        st.session_state.cv = _standin_build_cv(DEMO_MASTER, plan, job)
        st.session_state.letter = _standin_build_letter(DEMO_MASTER, plan, job, reqs)
        st.session_state.answers = _standin_draft_answers(reqs.get("application_questions", []), DEMO_MASTER, plan, job)
        st.session_state.generated = True

    if st.session_state.get("generated"):
        cv_col, let_col = st.columns(2)
        with cv_col:
            st.markdown("### Draft CV")
            cv = st.session_state.cv
            st.markdown(f"**{cv['header']['name']}**  ")
            st.write(" | ".join(x for x in [cv["header"]["location"], cv["header"]["email"], cv["header"]["phone"]] if x))
            for sec in cv["sections"]:
                st.markdown(f"**{sec['name']}**")
                for entry in sec.get("entries", []):
                    st.markdown(f"*{entry['org']}*, {entry['title']} {('('+entry['grade']+')') if entry.get('grade') else ''}  {entry['dates']}")
                    for b in entry["bullets"]:
                        st.markdown(f"- {b['text']}  `{', '.join(b['fact_ids'])}`")
                for b in sec.get("bullets", []):
                    st.markdown(f"- {b['text']}  `{', '.join(b['fact_ids'])}`")
        with let_col:
            st.markdown("### Draft cover letter")
            letter = st.session_state.letter
            letter_edit = st.text_area("Edit cover letter", letter["full_text"], height=400, key="letter_edit")
            st.caption(f"Word count: {len(letter_edit.split())}")
            # fact ids shown per paragraph
            for p in letter["paragraphs"]:
                st.caption(f"paragraph '{p['kind']}' uses fact ids: {p['fact_ids']}")

        # Step 5: truth-check panel
        st.subheader("5. Truth check")
        all_violations = []
        all_warnings = []
        # Check the CV bullets
        for sec in cv["sections"]:
            for entry in sec.get("entries", []):
                for b in entry["bullets"]:
                    ch = _standin_truth_check(b["text"], b["fact_ids"], DEMO_MASTER)
                    all_violations += ch["violations"]
                    all_warnings += ch["warnings"]
            for b in sec.get("bullets", []):
                ch = _standin_truth_check(b["text"], b["fact_ids"], DEMO_MASTER)
                all_violations += ch["violations"]
                all_warnings += ch["warnings"]
        # Check the edited letter
        ch_letter = _standin_truth_check(letter_edit,
                                         [fid for p in letter["paragraphs"] for fid in p["fact_ids"]],
                                         DEMO_MASTER, job_text=desc)
        all_violations += ch_letter["violations"]
        all_warnings += ch_letter["warnings"]

        if all_violations:
            st.error(f"{len(all_violations)} violation(s):")
            for v in all_violations:
                st.write(f"- **{v['type']}**: '{v['text']}' - {v['why']}")
        else:
            st.success("All checks passed.")
        if all_warnings:
            st.warning("Warnings (do not block approval):")
            for w in all_warnings:
                st.write(f"- {w['type']}: '{w['text']}' - {w['why']}")

        # Step 6: application questions
        st.subheader("6. Application questions")
        answers = st.session_state.answers
        for i, a in enumerate(answers):
            if a["kind"] == "answer_yourself":
                st.error(f"🔴 Answer yourself ({a['category']}): {a['question']}")
            else:
                st.markdown(f"**Q:** {a['question']}")
                new_text = st.text_area("Draft answer", a["text"], key=f"ans_{i}", height=150)
                a["text"] = new_text
                a["word_count"] = len(new_text.split())
                if a["word_limit"]:
                    st.caption(f"Words: {a['word_count']} / {a['word_limit']}")
                    if a["word_count"] > a["word_limit"]:
                        st.warning(f"Over word limit by {a['word_count'] - a['word_limit']}")
                # re-run truth check
                ch = _standin_truth_check(new_text, a["fact_ids"], DEMO_MASTER)
                if ch["violations"]:
                    for v in ch["violations"]:
                        st.error(f"{v['type']}: {v['why']}")

        # Step 7: Approval
        st.subheader("7. Approve and export")
        stale = st.checkbox("Mark drafts as stale (e.g. profile changed)", value=False)
        ok_approve, reason = can_approve(all_violations, stale, snippet_only)
        if ok_approve:
            st.success("Ready to approve.")
        else:
            st.error(f"Cannot approve yet: {reason}")
        approve = st.button("Approve (stand-in)", disabled=not ok_approve)
        if approve:
            # Save as a version (stand-in for piece 3.10)
            ver = {"doc_id": len(st.session_state.versions) + 1,
                   "merged_id": job["merged_id"], "kind": "cv+letter",
                   "version": len(st.session_state.versions) + 1,
                   "created_on": datetime.date.today().isoformat(),
                   "master_hash": master_hash, "job_hash": job_hash,
                   "truth_ok": 1 if ok_approve else 0, "approved": 1,
                   "approved_on": datetime.date.today().isoformat(),
                   "note": "stand-in approval"}
            st.session_state.versions.append(ver)
            st.success(f"Approved and saved as version {ver['version']}. Stand-in export would write:")
            st.code(f"out/{datetime.date.today().isoformat()}_{job['company']}_{job['title']}_CV.docx\n"
                    f"out/{datetime.date.today().isoformat()}_{job['company']}_{job['title']}_CoverLetter.docx")

        # Step 8: version list
        st.subheader("8. Versions (stand-in)")
        if st.session_state.versions:
            for v in reversed(st.session_state.versions):
                v_stale, v_reason = False, ""
                if v["master_hash"] != master_hash:
                    v_stale = True; v_reason = "master profile changed"
                if v["job_hash"] != job_hash:
                    v_stale = True; v_reason = (v_reason + "; " if v_reason else "") + "job text changed"
                label = f"v{v['version']} ({v['created_on']}) - {'approved' if v['approved'] else 'draft'}"
                if v_stale:
                    st.warning(label + f" — STALE: {v_reason}")
                else:
                    st.write(label)
        else:
            st.caption("No versions yet.")
    else:
        st.info("Click 'Generate drafts' above to build drafts from the stand-in logic.")


def run_selftest():
    # can_approve tests
    assert can_approve([], False, False) == (True, "ok")
    assert can_approve([{"type": "x"}], False, False) == (False, "1 truth-check violation(s) remain.")
    assert can_approve([], True, False) == (False, "stale")
    assert can_approve([], False, True) == (False, "snippet")
    assert can_approve([{"type":"a"},{"type":"b"}], False, False)[0] is False
    assert can_approve([{"type":"x"}], True, True)[0] is False
    assert can_approve([], False, False)[0] is True
    assert can_approve([{"type":"never_claim"}], False, False)[0] is False
    print("SELFTEST PASSED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        run_selftest()
    else:
        print("Run this file with: streamlit run page_tailor.py")


if __name__ == "__main__":
    # When run under streamlit, just serve the page; otherwise CLI.
    import sys
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        ctx = get_script_run_ctx()
    except Exception:
        ctx = None
    if ctx is not None:
        run_streamlit()
    else:
        main()
