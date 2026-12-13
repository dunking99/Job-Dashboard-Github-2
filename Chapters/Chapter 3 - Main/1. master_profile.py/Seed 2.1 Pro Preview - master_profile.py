"""
=====================================================================
PIECE 3.1  -  CHAPTER 3: Tailoring
REQUIREMENT: My facts, in one checkable format, with a Streamlit editor.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python master_profile.py --demo     |     python master_profile.py --selftest
             streamlit run master_profile.py
Depends on: nothing
=====================================================================
"""
from __future__ import annotations
import json, sys, hashlib, re, copy, argparse
from pathlib import Path
from typing import Any

# ---------- Constants ----------
DEMO_PROFILE: dict = {
    "version": 1,
    "personal": {
        "name": "Alex Example",
        "email": "alex@example.invalid",
        "phone": "07700 900123",
        "location": "London",
        "links": [{"label": "LinkedIn", "url": "https://www.linkedin.com/in/alexexample"}],
    },
    "education": [
        {
            "id": "edu1",
            "institution": "Example University",
            "degree": "BA Politics and Economics",
            "grade": "2:1 (predicted)",
            "start": "2024-09",
            "end": "2027-06",
            "facts": [
                {"id": "edu1.f1", "text": "Dissertation on central bank independence and monetary policy committees.", "tags": ["monetary policy", "research", "economics"], "numbers": []},
                {"id": "edu1.f2", "text": "Modules include macroeconomics, public policy, and quantitative methods.", "tags": ["economics", "policy", "quantitative"], "numbers": []},
            ],
        }
    ],
    "experience": [
        {
            "id": "exp1",
            "role": "Summer Intern",
            "organisation": "Example Think Tank",
            "start": "2025-06",
            "end": "2025-08",
            "facts": [
                {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.", "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
                {"id": "exp1.f2", "text": "Analysed survey data in Excel for 2 reports on regional inequality.", "tags": ["excel", "analysis", "data"], "numbers": ["2"]},
            ],
        }
    ],
    "projects": [],
    "awards": [],
    "extracurricular": [],
    "skills": [
        {"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""},
        {"id": "sk2", "name": "Python", "evidence_fact_ids": [], "level_note": ""},
    ],
    "languages": [{"language": "French", "level": "B2"}],
    "writing_style": {
        "tone": "plain, direct, no cliches",
        "avoid_phrases": ["passionate", "hard-working team player", "dynamic", "fast-paced environment"],
        "sentence_length": "short",
    },
    "never_claim": ["CFA", "Bloomberg certification"],
    "protected_fields": ["personal"],
}

EMPTY_PROFILE: dict = {
    "version": 1,
    "personal": {"name": "", "email": "", "phone": "", "location": "", "links": []},
    "education": [], "experience": [], "projects": [], "awards": [], "extracurricular": [],
    "skills": [], "languages": [],
    "writing_style": {"tone": "plain", "avoid_phrases": [], "sentence_length": "short"},
    "never_claim": [], "protected_fields": ["personal"],
}

NUMBER_RE = re.compile(r"\d[\d,]*%?|\d+:\d+")


# ---------- Pure functions ----------
def load_master(path: str | Path) -> dict:
    """Load master profile JSON from disk."""
    p = Path(path)
    if not p.exists():
        # Return a blank profile if not found (caller decides what to do)
        return copy.deepcopy(EMPTY_PROFILE)
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_master(path: str | Path, d: dict) -> None:
    """Atomically save the profile: write to .tmp then rename."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    tmp.replace(p)


def validate_master(d: Any) -> list[str]:
    """Return a list of error/warning strings. Empty list means OK."""
    issues: list[str] = []
    if not isinstance(d, dict):
        return ["Profile is not a JSON object."]
    if d.get("version") != 1:
        issues.append("version should be 1.")
    # Required top-level sections
    for sec in ["personal", "education", "experience", "projects", "awards",
                "extracurricular", "skills", "languages", "writing_style",
                "never_claim", "protected_fields"]:
        if sec not in d:
            issues.append(f"Missing section: {sec}")

    seen_ids: dict[str, str] = {}  # id -> where seen
    def check_id(fid: str, where: str):
        if not fid:
            issues.append(f"Empty id in {where}")
        elif fid in seen_ids:
            issues.append(f"Duplicate fact/entry id '{fid}' in {where} (already in {seen_ids[fid]})")
        else:
            seen_ids[fid] = where

    # Check entries in list sections
    list_sections = ["education", "experience", "projects", "awards", "extracurricular"]
    for sec in list_sections:
        entries = d.get(sec, [])
        if not isinstance(entries, list):
            issues.append(f"Section {sec} should be a list.")
            continue
        for idx, entry in enumerate(entries):
            if not isinstance(entry, dict):
                issues.append(f"{sec}[{idx}] is not an object.")
                continue
            eid = entry.get("id", "")
            check_id(eid, f"{sec}[{idx}]")
            # Facts
            facts = entry.get("facts", [])
            if not isinstance(facts, list):
                issues.append(f"{sec}[{idx}].facts should be a list.")
                continue
            for fi, fact in enumerate(facts):
                if not isinstance(fact, dict):
                    issues.append(f"{sec}[{idx}].facts[{fi}] is not an object.")
                    continue
                fid = fact.get("id", "")
                check_id(fid, f"{sec}[{idx}].facts[{fi}]")
                text = fact.get("text", "")
                if not text or not isinstance(text, str):
                    issues.append(f"{sec}[{idx}].facts[{fi}] has empty/non-string text.")
                nums = fact.get("numbers", [])
                if not isinstance(nums, list):
                    issues.append(f"{fid}: numbers must be a list.")
                # Numbers in text but not listed?
                text_nums = NUMBER_RE.findall(text or "")
                # Normalise found numbers (strip commas and % for comparison)
                norm_found = {n.rstrip("%").replace(",", "") for n in text_nums}
                norm_listed = {str(n).replace(",", "") for n in nums}
                missing = norm_found - norm_listed
                if missing:
                    issues.append(f"{fid}: numbers mentioned in text but not in numbers list: {sorted(missing)}")
                tags = fact.get("tags", [])
                if not isinstance(tags, list):
                    issues.append(f"{fid}: tags must be a list.")

    # Skills
    skills = d.get("skills", [])
    if not isinstance(skills, list):
        issues.append("skills should be a list.")
    else:
        for si, sk in enumerate(skills):
            if not isinstance(sk, dict):
                issues.append(f"skills[{si}] is not an object.")
                continue
            sid = sk.get("id", f"skills[{si}]")
            ev = sk.get("evidence_fact_ids", [])
            if not isinstance(ev, list):
                issues.append(f"{sid}: evidence_fact_ids must be a list.")
            elif not ev:
                issues.append(f"WARNING: skill '{sk.get('name', sid)}' claimed without evidence_fact_ids; it will not be used.")

    # Personal
    pers = d.get("personal", {})
    if not isinstance(pers, dict):
        issues.append("personal must be an object.")

    # Never claim
    nc = d.get("never_claim", [])
    if not isinstance(nc, list):
        issues.append("never_claim must be a list.")

    return issues


def all_facts(d: dict) -> dict[str, dict]:
    """Return a dict: fact_id -> {text, tags, numbers, section, entry_id, entry_role_or_title, entry_org_or_inst}."""
    out: dict[str, dict] = {}
    list_sections = ["education", "experience", "projects", "awards", "extracurricular"]
    for sec in list_sections:
        for entry in d.get(sec, []):
            if not isinstance(entry, dict):
                continue
            eid = entry.get("id", "")
            # Context label
            if sec == "education":
                ctx_title = entry.get("degree", "")
                ctx_org = entry.get("institution", "")
            else:
                ctx_title = entry.get("role", "")
                ctx_org = entry.get("organisation", "")
            start = entry.get("start", "")
            end = entry.get("end", "")
            for fact in entry.get("facts", []):
                if not isinstance(fact, dict):
                    continue
                fid = fact.get("id", "")
                out[fid] = {
                    "id": fid,
                    "text": fact.get("text", ""),
                    "tags": fact.get("tags", []),
                    "numbers": fact.get("numbers", []),
                    "section": sec,
                    "entry_id": eid,
                    "entry_title": ctx_title,
                    "entry_org": ctx_org,
                    "entry_start": start,
                    "entry_end": end,
                }
    return out


def profile_hash(d: dict) -> str:
    """Short stable hash of the profile content (ignores nothing - covers everything)."""
    blob = json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]


# ---------- ID generation (deterministic, never reuses within a session) ----------
def new_entry_id(section: str, existing: set[str]) -> str:
    """Generate a new entry id like exp3, edu2, etc."""
    prefix_map = {
        "education": "edu", "experience": "exp", "projects": "proj",
        "awards": "awd", "extracurricular": "xtra",
    }
    prefix = prefix_map.get(section, section[:3])
    n = 1
    while True:
        cand = f"{prefix}{n}"
        if cand not in existing:
            return cand
        n += 1


def new_fact_id(entry_id: str, existing_fact_ids: set[str]) -> str:
    n = 1
    while True:
        cand = f"{entry_id}.f{n}"
        if cand not in existing_fact_ids:
            return cand
        n += 1


# ---------- Demo / Selftest ----------
def run_demo() -> None:
    """Create a demo profile file, validate it, print facts, hash."""
    demo_path = Path(__file__).parent / "master_profile_demo.json"
    save_master(demo_path, DEMO_PROFILE)
    print(f"[demo] wrote {demo_path}")
    d = load_master(demo_path)
    issues = validate_master(d)
    print(f"[demo] validation issues: {len(issues)}")
    for i in issues:
        print("  -", i)
    facts = all_facts(d)
    print(f"[demo] all_facts count: {len(facts)}")
    for fid, f in facts.items():
        print(f"  {fid}: {f['text'][:70]}... [{f['section']}]")
    h1 = profile_hash(d)
    # Mutate one fact
    d2 = copy.deepcopy(d)
    d2["experience"][0]["facts"][0]["text"] = "drafted 4 policy briefs"
    h2 = profile_hash(d2)
    print(f"[demo] hash before: {h1}")
    print(f"[demo] hash after edit: {h2}")
    assert h1 != h2
    print("[demo] ok")


def run_selftest() -> None:
    # 1. Valid sample passes
    issues = validate_master(DEMO_PROFILE)
    # The demo has one skill (Python) without evidence -> 1 warning expected
    assert any("claimed without evidence" in i for i in issues), "expected unproven skill warning"
    assert not any("Duplicate" in i for i in issues)

    # 2. Duplicate ids fail
    bad = copy.deepcopy(DEMO_PROFILE)
    bad["education"][0]["facts"][1]["id"] = "edu1.f1"
    issues2 = validate_master(bad)
    assert any("Duplicate" in i for i in issues2), "duplicate id not caught"

    # 3. A fact with a digit but no numbers entry warns
    bad2 = copy.deepcopy(DEMO_PROFILE)
    bad2["experience"][0]["facts"].append({
        "id": "exp1.f9", "text": "Led a team of 5 people", "tags": ["teamwork"], "numbers": []
    })
    issues3 = validate_master(bad2)
    assert any("numbers mentioned" in i and "exp1.f9" in i for i in issues3), issues3

    # 4. all_facts returns every fact
    facts = all_facts(DEMO_PROFILE)
    assert "edu1.f1" in facts
    assert "exp1.f1" in facts
    assert facts["exp1.f1"]["section"] == "experience"
    assert facts["edu1.f1"]["section"] == "education"

    # 5. Hash changes when a fact changes
    h1 = profile_hash(DEMO_PROFILE)
    d2 = copy.deepcopy(DEMO_PROFILE)
    d2["experience"][0]["facts"][0]["text"] = "different"
    h2 = profile_hash(d2)
    assert h1 != h2

    # 6. Hash stable on same data
    assert profile_hash(DEMO_PROFILE) == h1

    # 7. Empty profile validates (no entries)
    issues_empty = validate_master(EMPTY_PROFILE)
    # Should have the unproven-skill? EMPTY has no skills. Should be clean enough.
    critical = [i for i in issues_empty if "WARNING" not in i and "Missing" not in i]
    # EMPTY_PROFILE has all sections, so no missing
    assert all("WARNING" in i or not i.startswith("Section") for i in issues_empty)

    # 8. Profile not a dict
    assert validate_master("hello") == ["Profile is not a JSON object."]

    # 9. Missing version
    bad3 = copy.deepcopy(DEMO_PROFILE); bad3["version"] = 2
    assert any("version" in i for i in validate_master(bad3))

    # 10. Skill without evidence -> warning (checked in #1)
    # 11. Save/load round-trip
    import tempfile, os
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "p.json"
        save_master(p, DEMO_PROFILE)
        loaded = load_master(p)
        assert loaded == DEMO_PROFILE
        # tmp file should not exist after replace
        assert not (Path(td) / "p.json.tmp").exists()

    # 12. new_entry_id picks next unused
    existing = {"exp1", "exp2", "edu1"}
    assert new_entry_id("experience", existing) == "exp3"
    assert new_fact_id("exp1", {"exp1.f1"}) == "exp1.f2"

    print("SELFTEST PASSED")


# ---------- Streamlit page (only runs when invoked via streamlit) ----------
def run_streamlit() -> None:
    import streamlit as st
    st.set_page_config(page_title="Piece 3.1 - Master Profile", layout="wide")
    st.info("**PIECE 3.1 | CHAPTER 3: Tailoring | My master profile (facts with ids)**\n\nStand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.markdown("""
        **Does:** edits a single `master_profile.json` file where every bullet is a fact with a stable id.
        Shows validation warnings, atomically saves, lets you download/upload and load sample data.
        **Does not:** generate a CV, call a model, or navigate anywhere else.
        """)

    default_path = Path(__file__).parent / "master_profile.json"
    # Check a URL param or just use default
    path = st.text_input("Profile file path", value=str(default_path))
    p = Path(path)

    if "profile" not in st.session_state or st.session_state.get("_profile_path") != str(p):
        # Try load; if not found, empty
        if p.exists():
            st.session_state.profile = load_master(p)
        else:
            st.session_state.profile = copy.deepcopy(EMPTY_PROFILE)
        st.session_state._profile_path = str(p)

    col1, col2, col3, col4 = st.columns([1,1,1,1])
    with col1:
        if st.button("Load sample (Alex Example)"):
            st.session_state.profile = copy.deepcopy(DEMO_PROFILE)
            st.rerun()
    with col2:
        if st.button("Validate only"):
            st.rerun()
    with col3:
        if st.button("Save (atomic)"):
            issues = validate_master(st.session_state.profile)
            errs = [i for i in issues if not i.startswith("WARNING")]
            if errs:
                for e in errs:
                    st.error(e)
            else:
                save_master(p, st.session_state.profile)
                st.success(f"Saved to {p}")
                for w in [i for i in issues if i.startswith("WARNING")]:
                    st.warning(w)
    with col4:
        st.download_button("Download JSON", json.dumps(st.session_state.profile, indent=2),
                           file_name=p.name or "master_profile.json", mime="application/json")
    uploaded = st.file_uploader("Upload JSON", type="json")
    if uploaded is not None:
        try:
            st.session_state.profile = json.load(uploaded)
            st.success("Loaded upload.")
        except Exception as e:
            st.error(f"Bad JSON: {e}")

    issues = validate_master(st.session_state.profile)
    if issues:
        st.subheader("Validation")
        for i in issues:
            if i.startswith("WARNING"):
                st.warning(i)
            else:
                st.error(i)
    else:
        st.success("Validation: no issues.")

    with st.expander("Why facts, and why ids?"):
        st.markdown("""
        1. Every claim on every CV/cover letter is one short checkable sentence (a "fact").
        2. Each fact has a stable id (like `exp1.f1`) so we can trace every bullet back to its source.
        3. Numbers inside a fact are listed separately so a rewriter can't slip in a bigger number.
        4. The truth checker (piece 3.6) refuses any sentence that adds a name, number, or skill not in the cited facts.
        5. That way nothing can be invented, even when a language model rewrites for style.
        """)

    prof = st.session_state.profile
    st.subheader("Personal")
    pers = prof.setdefault("personal", {})
    c1, c2, c3 = st.columns(3)
    with c1:
        pers["name"] = st.text_input("Name", pers.get("name", ""))
        pers["email"] = st.text_input("Email", pers.get("email", ""))
    with c2:
        pers["phone"] = st.text_input("Phone", pers.get("phone", ""))
        pers["location"] = st.text_input("Location (town only)", pers.get("location", ""))
    with c3:
        st.caption("Links")
        links = pers.setdefault("links", [])
        for li, link in enumerate(links):
            lc1, lc2, lc3 = st.columns([1,3,1])
            with lc1: link["label"] = st.text_input(f"Label {li}", link.get("label",""), key=f"lnklab{li}")
            with lc2: link["url"] = st.text_input(f"URL {li}", link.get("url",""), key=f"lnkurl{li}")
            with lc3:
                if st.button("Remove", key=f"lnkrm{li}"):
                    links.pop(li); st.rerun()
        if st.button("Add link"):
            links.append({"label": "", "url": ""}); st.rerun()

    # Lists of entries
    def edit_entry(sec_key: str, label: str, org_key: str, title_label: str, org_label: str):
        st.subheader(label)
        entries = prof.setdefault(sec_key, [])
        existing_ids = {e.get("id") for e in entries if isinstance(e, dict)}
        for ei, entry in enumerate(entries):
            if not isinstance(entry, dict): continue
            with st.expander(f"{entry.get('id', '?')}: {entry.get(org_key,'')} - {entry.get('role', entry.get('degree',''))}", expanded=(ei==0)):
                ec1, ec2, ec3, ec4 = st.columns([2,2,1,1])
                with ec1:
                    if org_key == "institution":
                        entry["institution"] = st.text_input(org_label, entry.get("institution",""), key=f"{sec_key}_org_{ei}")
                        entry["degree"] = st.text_input("Degree", entry.get("degree",""), key=f"{sec_key}_deg_{ei}")
                    else:
                        entry["organisation"] = st.text_input(org_label, entry.get("organisation",""), key=f"{sec_key}_org_{ei}")
                        entry["role"] = st.text_input(title_label, entry.get("role",""), key=f"{sec_key}_role_{ei}")
                with ec2:
                    entry["start"] = st.text_input("Start (YYYY-MM)", entry.get("start",""), key=f"{sec_key}_start_{ei}")
                    entry["end"] = st.text_input("End (YYYY-MM)", entry.get("end",""), key=f"{sec_key}_end_{ei}")
                with ec3:
                    if org_key == "institution":
                        entry["grade"] = st.text_input("Grade", entry.get("grade",""), key=f"{sec_key}_grade_{ei}")
                with ec4:
                    if st.button("Remove entry", key=f"rment{sec_key}_{ei}"):
                        entries.pop(ei); st.rerun()
                # Facts
                st.markdown("**Facts** (one short checkable sentence each; list any numbers)")
                facts = entry.setdefault("facts", [])
                for fi, fact in enumerate(facts):
                    with st.container(border=True):
                        fc1, fc2 = st.columns([5, 1])
                        with fc1:
                            fact["text"] = st.text_area(f"Fact {fact.get('id','?')}", fact.get("text",""), key=f"ft_{sec_key}_{ei}_{fi}", height=70)
                            t1, t2 = st.columns([2,2])
                            with t1:
                                tags_str = st.text_input("Tags (comma-sep)", ", ".join(fact.get("tags", [])), key=f"f_tags_{sec_key}_{ei}_{fi}")
                                fact["tags"] = [t.strip() for t in tags_str.split(",") if t.strip()]
                            with t2:
                                nums_str = st.text_input("Numbers (comma-sep)", ", ".join(str(n) for n in fact.get("numbers", [])), key=f"f_nums_{sec_key}_{ei}_{fi}")
                                fact["numbers"] = [n.strip() for n in nums_str.split(",") if n.strip()]
                        with fc2:
                            st.caption(f"id: {fact.get('id','?')}")
                            if st.button("Remove fact", key=f"rmfact_{sec_key}_{ei}_{fi}"):
                                facts.pop(fi); st.rerun()
                if st.button("+ Add fact", key=f"addfact_{sec_key}_{ei}"):
                    existing_fids = {f.get("id") for f in facts if isinstance(f, dict)}
                    fid = new_fact_id(entry["id"], existing_fids)
                    facts.append({"id": fid, "text": "", "tags": [], "numbers": []})
                    st.rerun()
        if st.button(f"+ Add {label[:-1] if label.endswith('s') else label} entry", key=f"addentry_{sec_key}"):
            eid = new_entry_id(sec_key, existing_ids)
            if org_key == "institution":
                entries.append({"id": eid, "institution": "", "degree": "", "grade": "", "start": "", "end": "", "facts": []})
            else:
                entries.append({"id": eid, "organisation": "", "role": "", "start": "", "end": "", "facts": []})
            st.rerun()

    edit_entry("education", "Education", "institution", "Degree", "Institution")
    edit_entry("experience", "Experience", "organisation", "Role", "Organisation")
    edit_entry("projects", "Projects", "organisation", "Title", "Organisation")
    edit_entry("awards", "Awards", "organisation", "Award", "Body")
    edit_entry("extracurricular", "Extracurricular", "organisation", "Role", "Body")

    st.subheader("Skills")
    skills = prof.setdefault("skills", [])
    all_fact_ids = set(all_facts(prof).keys())
    for si, sk in enumerate(skills):
        sc1, sc2, sc3, sc4 = st.columns([2,3,1,1])
        with sc1: sk["name"] = st.text_input("Skill", sk.get("name",""), key=f"sk_name_{si}")
        with sc2:
            ev_str = st.text_input("evidence_fact_ids (comma-sep)", ", ".join(sk.get("evidence_fact_ids", [])), key=f"sk_ev_{si}")
            sk["evidence_fact_ids"] = [x.strip() for x in ev_str.split(",") if x.strip()]
            missing = [f for f in sk["evidence_fact_ids"] if f not in all_fact_ids]
            if missing:
                st.warning(f"These fact ids don't exist: {missing}")
            if not sk["evidence_fact_ids"]:
                st.warning("Claimed without proof: will not be used in documents.")
        with sc3: sk["level_note"] = st.text_input("Level", sk.get("level_note",""), key=f"sk_lvl_{si}")
        with sc4:
            if st.button("Remove", key=f"rmsk_{si}"):
                skills.pop(si); st.rerun()
    if st.button("+ Add skill"):
        skills.append({"id": f"sk{len(skills)+1}", "name": "", "evidence_fact_ids": [], "level_note": ""})
        st.rerun()

    st.subheader("Languages")
    langs = prof.setdefault("languages", [])
    for li, lg in enumerate(langs):
        lc1, lc2, lc3 = st.columns([2,2,1])
        with lc1: lg["language"] = st.text_input("Language", lg.get("language",""), key=f"lg_lang_{li}")
        with lc2: lg["level"] = st.text_input("Level (e.g. B2, native)", lg.get("level",""), key=f"lg_lvl_{li}")
        with lc3:
            if st.button("Remove", key=f"rmlg_{li}"):
                langs.pop(li); st.rerun()
    if st.button("+ Add language"):
        langs.append({"language": "", "level": ""}); st.rerun()

    st.subheader("Writing style")
    ws = prof.setdefault("writing_style", {})
    ws["tone"] = st.text_input("Tone", ws.get("tone","plain"))
    ap_str = st.text_input("Avoid phrases (comma-sep)", ", ".join(ws.get("avoid_phrases", [])))
    ws["avoid_phrases"] = [p.strip() for p in ap_str.split(",") if p.strip()]
    ws["sentence_length"] = st.selectbox("Sentence length", ["short","medium","long"],
        index=["short","medium","long"].index(ws.get("sentence_length","short")))

    st.subheader("Never claim")
    nc_str = st.text_area("Things you do NOT have (comma or newline separated)",
                          "\n".join(prof.get("never_claim", [])))
    prof["never_claim"] = [x.strip() for x in nc_str.replace(",","\n").splitlines() if x.strip()]

    st.subheader("Profile hash")
    st.code(profile_hash(prof))


# ---------- CLI ----------
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.demo:
        run_demo()
    elif args.selftest:
        run_selftest()
    else:
        print("No flag given. Use --demo or --selftest, or run with streamlit.")


if __name__ == "__main__":
    # Detect if we are being run under streamlit without importing it first
    try:
        if sys.argv[0].endswith("streamlit") or "streamlit" in sys.modules:
            raise RuntimeError("streamlit path handled")
        main()
    except (RuntimeError, SystemExit):
        # When run via streamlit, Streamlit imports this file and executes it, then main() is
        # not called because args look wrong. So we detect streamlit runtime:
        if "streamlit" in sys.modules:
            run_streamlit()
        else:
            raise
    # Extra guard: when streamlit run is used, the file is executed with no args.
    # Detect that:
    if len(sys.argv) == 1 and "streamlit.runtime.scriptrunner" in sys.modules.get("__name__", ""):
        run_streamlit()
