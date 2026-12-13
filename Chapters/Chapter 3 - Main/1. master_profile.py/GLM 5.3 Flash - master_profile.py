"""
=====================================================================
PIECE 3.1  -  CHAPTER 3: TAILORING
REQUIREMENT: my facts, in one checkable format (master profile + editor page)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python master_profile.py --demo     |     python master_profile.py --selftest
Page:        streamlit run master_profile.py
Depends on: nothing
=====================================================================
"""

import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The real profile is a file Alex points this piece at. The code never holds real details.
REAL_PROFILE = HERE / "master_profile.json"
DEMO_PROFILE = HERE / "master_profile_demo.json"

# The order the sections are shown / written in.
SECTION_KEYS = ["education", "experience", "projects", "awards", "extracurricular"]
SECTION_LABELS = {
    "education": "Education",
    "experience": "Experience",
    "projects": "Projects",
    "awards": "Awards",
    "extracurricular": "Extracurricular",
}
DATE_RE = re.compile(r"^\d{4}-\d{2}$")
# id shape: letters + number, optionally ".f" + number   (exp1, exp1.f2)
ID_RE = re.compile(r"^([a-z]+)(\d+)(?:\.f(\d+))?$")

# ---------------------------------------------------------------------------
# DEMO SAMPLE DATA. Obviously fake. Never real personal data.
# ---------------------------------------------------------------------------
SAMPLE_PROFILE = {
    "version": 1,
    "personal": {
        "name": "Alex Example",
        "email": "alex@example.invalid",
        "phone": "07700 900000",
        "location": "London",
        "availability": "Available from 1 July 2026",
        "links": [{"label": "LinkedIn", "url": ""}],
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
                {"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                 "tags": ["monetary policy", "research"], "numbers": []},
                {"id": "edu1.f2", "text": "Module in econometrics, grade 72.",
                 "tags": ["statistics", "economics"], "numbers": ["72"]},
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
                {"id": "exp1.f1",
                 "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                 "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
                {"id": "exp1.f2",
                 "text": "Built an Excel model comparing council house building programmes.",
                 "tags": ["excel", "financial modelling", "policy"], "numbers": []},
                {"id": "exp1.f3",
                 "text": "Presented findings to a panel of 4 senior researchers.",
                 "tags": ["presentation", "communication"], "numbers": ["4"]},
            ],
        },
        {
            "id": "exp2",
            "role": "Volunteer Research Assistant",
            "organisation": "Example Charity",
            "start": "2024-10",
            "end": "",
            "facts": [
                {"id": "exp2.f1",
                 "text": "Writes a monthly 800-word briefing note for volunteers.",
                 "tags": ["writing", "research"], "numbers": ["800"]},
            ],
        },
    ],
    "projects": [
        {
            "id": "proj1",
            "role": "Data Project",
            "organisation": "Example University Coursework",
            "start": "2025-01",
            "end": "2025-03",
            "facts": [
                {"id": "proj1.f1",
                 "text": "Cleaned and analysed an open dataset in Python and produced 6 charts.",
                 "tags": ["python", "data analysis", "statistics"], "numbers": ["6"]},
            ],
        }
    ],
    "awards": [
        {"id": "aw1", "role": "Essay Prize", "organisation": "Example University",
         "start": "2025-05", "end": "2025-05",
         "facts": [{"id": "aw1.f1", "text": "Won the department essay prize for a paper on fiscal rules.",
                    "tags": ["writing", "fiscal policy"], "numbers": []}]},
    ],
    "extracurricular": [
        {"id": "ec1", "role": "Treasurer", "organisation": "Example University Economics Society",
         "start": "2024-10", "end": "",
         "facts": [{"id": "ec1.f1",
                    "text": "Kept the accounts for a society with 120 members and a budget of 2400 pounds.",
                    "tags": ["finance", "excel", "teamwork"], "numbers": ["120", "2400"]}]},
    ],
    "skills": [
        {"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2", "ec1.f1"], "level_note": ""},
        {"id": "sk2", "name": "Python", "evidence_fact_ids": ["proj1.f1"], "level_note": "basic"},
        {"id": "sk3", "name": "Financial modelling", "evidence_fact_ids": ["exp1.f2"], "level_note": ""},
        {"id": "sk4", "name": "Policy analysis", "evidence_fact_ids": ["exp1.f1"], "level_note": ""},
    ],
    "languages": [{"language": "French", "level": "B2"}],
    "writing_style": {
        "tone": "plain, direct, no cliches",
        "avoid_phrases": ["passionate", "hard-working team player", "dynamic", "fast-paced"],
        "sentence_length": "short",
    },
    "never_claim": ["CFA", "Bloomberg certification"],
    "protected_fields": ["personal"],
}


# ---------------------------------------------------------------------------
# Pure functions (no Streamlit here, so any other piece could reuse the idea)
# ---------------------------------------------------------------------------
def load_master(path):
    """Read a master profile JSON file. Returns None if the file is not there."""
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def save_master(d, path):
    """Atomic save: write to a temp file next to the target, then swap it in.
    If the computer loses power half way through, the old file survives."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def _max_ids(d):
    """Highest entry number and fact number used anywhere in the document."""
    e_max, f_max = 0, 0
    for sec in SECTION_KEYS:
        for e in d.get(sec, []):
            m = ID_RE.match(str(e.get("id", "")))
            if m:
                e_max = max(e_max, int(m.group(2)))
            for f in e.get("facts", []):
                fm = ID_RE.match(str(f.get("id", "")))
                if fm and fm.group(3):
                    f_max = max(f_max, int(fm.group(3)))
    return e_max, f_max


def next_entry_id(d, section):
    """A brand new entry id that has never been used, even after a delete."""
    e_max, _ = _max_ids(d)
    return "%s%d" % (section, e_max + 1)


def next_fact_id(d, entry_id):
    """A brand new fact id inside one entry."""
    _, f_max = _max_ids(d)
    return "%s.f%d" % (entry_id, f_max + 1)


def entry_label(section, e):
    """Human readable label for an entry."""
    if section == "education":
        return "%s - %s" % (e.get("institution", "_unknown_"), e.get("degree", "_unknown_"))
    return "%s - %s" % (e.get("organisation", "_unknown_"), e.get("role", "_unknown_"))


def entry_role(section, e):
    return e.get("degree", "") if section == "education" else e.get("role", "")


def entry_org(section, e):
    return e.get("institution", "") if section == "education" else e.get("organisation", "")


def all_facts(d):
    """Every fact in the profile, keyed by its id, with the context it sits in.
    The context (which entry, which section, which dates) is what the truth
    checker later uses to decide whether a name or date is allowed."""
    out = {}
    for sec in SECTION_KEYS:
        for e in d.get(sec, []):
            for f in e.get("facts", []):
                out[f["id"]] = {
                    "id": f.get("id", ""),
                    "text": f.get("text", ""),
                    "tags": list(f.get("tags", [])),
                    "numbers": [str(n) for n in f.get("numbers", [])],
                    "section": sec,
                    "entry_id": e.get("id", ""),
                    "entry_label": entry_label(sec, e),
                    "role": entry_role(sec, e),
                    "organisation": entry_org(sec, e),
                    "grade": e.get("grade", ""),
                    "start": e.get("start", ""),
                    "end": e.get("end", ""),
                }
    return out


def profile_hash(d):
    """A short fingerprint of the profile. If one fact changes, this changes,
    which is how piece 3.10 later notices that a document is out of date."""
    blob = json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def validate_master(d):
    """Plain-English list of problems. Lines starting 'ERROR:' stop a save.
    Lines starting 'WARNING:' are allowed but shown in amber."""
    msgs = []
    if not isinstance(d, dict):
        return ["ERROR: the profile is not a JSON object."]
    for key in ["personal", "education", "experience", "projects", "awards",
                "extracurricular", "skills", "languages", "writing_style", "never_claim"]:
        if key not in d:
            msgs.append("ERROR: missing section '%s'." % key)

    # personal block
    p = d.get("personal", {})
    if not str(p.get("name", "")).strip():
        msgs.append("ERROR: personal.name is empty.")
    if "@" not in str(p.get("email", "")):
        msgs.append("ERROR: personal.email does not look like an email address.")
    for lnk in p.get("links", []):
        if not str(lnk.get("label", "")).strip():
            msgs.append("WARNING: a link has no label.")

    # ids: unique across the whole document
    seen_ids, seen_texts = {}, {}
    for sec in SECTION_KEYS:
        for e in d.get(sec, []):
            eid = str(e.get("id", ""))
            if not eid:
                msgs.append("ERROR: an entry in '%s' has no id." % sec)
            elif eid in seen_ids:
                msgs.append("ERROR: duplicate id '%s' (also in '%s')." % (eid, seen_ids[eid]))
            else:
                seen_ids[eid] = sec
            if not ID_RE.match(eid):
                msgs.append("WARNING: id '%s' does not look like 'word+number'." % eid)
            for field in ["start", "end"]:
                v = str(e.get(field, ""))
                if v and not DATE_RE.match(v):
                    msgs.append("ERROR: %s.%s is '%s' but dates must be YYYY-MM or empty." % (eid, field, v))
            if str(e.get("start", "")) and not str(e.get("end", "")) and sec != "education":
                pass  # an open-ended entry is fine
            facts = e.get("facts", [])
            if not facts:
                msgs.append("WARNING: entry '%s' has no facts, so nothing can be quoted from it." % eid)
            for f in facts:
                fid = str(f.get("id", ""))
                if not fid:
                    msgs.append("ERROR: a fact in '%s' has no id." % eid)
                elif fid in seen_ids:
                    msgs.append("ERROR: duplicate fact id '%s' (also in '%s')." % (fid, seen_ids[fid]))
                else:
                    seen_ids[fid] = eid
                if not fid.startswith(eid + "."):
                    msgs.append("WARNING: fact id '%s' does not start with its entry id '%s.'" % (fid, eid))
                text = str(f.get("text", "")).strip()
                if not text:
                    msgs.append("ERROR: fact '%s' has no text." % fid)
                if fid not in seen_texts:
                    seen_texts[fid] = text
                has_digit = any(ch.isdigit() for ch in text)
                if has_digit and not [n for n in f.get("numbers", []) if str(n).strip()]:
                    msgs.append("WARNING: fact '%s' mentions a number in its text but its "
                                "'numbers' list is empty." % fid)
                for n in f.get("numbers", []):
                    if str(n) not in text:
                        msgs.append("WARNING: fact '%s' lists number '%s' that is not in its text." % (fid, n))

    # skills must point at real facts
    for sk in d.get("skills", []):
        name = str(sk.get("name", "")).strip()
        if not name:
            msgs.append("ERROR: a skill has no name.")
        ev = [str(x) for x in sk.get("evidence_fact_ids", [])]
        if not ev:
            msgs.append("WARNING: skill '%s' is claimed without proof: it will not be used in documents." % name)
        for x in ev:
            if x not in seen_ids:
                msgs.append("ERROR: skill '%s' points at fact id '%s' which does not exist." % (name, x))

    for lang in d.get("languages", []):
        if not str(lang.get("language", "")).strip():
            msgs.append("WARNING: a language entry has no language name.")
    if not d.get("never_claim"):
        msgs.append("WARNING: 'never_claim' is empty. Anything you do not have should be listed here.")
    return msgs


def hard_errors(msgs):
    return [m for m in msgs if m.startswith("ERROR")]


# ---------------------------------------------------------------------------
# Demo mode: create the demo profile next to the script and show it working
# ---------------------------------------------------------------------------
def demo():
    path = DEMO_PROFILE
    prof = load_master(path) or copy.deepcopy(SAMPLE_PROFILE)
    if not path.exists():
        save_master(prof, path)
    print("PIECE 3.1 - demo. Wrote/used: %s" % path)
    print("Profile hash: %s" % profile_hash(prof))
    msgs = validate_master(prof)
    print("Validation: %d message(s)" % len(msgs))
    for m in msgs:
        print("  " + m)
    facts = all_facts(prof)
    print("Facts: %d  (ids: %s)" % (len(facts), ", ".join(sorted(facts))))
    print("Next entry id would be: %s" % next_entry_id(prof, "experience"))
    print("Next fact id would be: %s" % next_fact_id(prof, "exp1"))

    # Now break a copy on purpose so you can see the warnings working.
    broken = copy.deepcopy(prof)
    broken["experience"][0]["id"] = broken["experience"][1]["id"]          # duplicate id
    broken["skills"].append({"id": "sk9", "name": "Bloomberg", "evidence_fact_ids": [], "level_note": ""})
    broken["education"][0]["facts"].append(
        {"id": "edu1.f9", "text": "Led a team of 5 analysts.", "tags": [], "numbers": []})
    print("\nSame checks on a deliberately broken copy:")
    for m in validate_master(broken):
        print("  " + m)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    tmp = HERE / "_p31_selftest.json"
    if tmp.exists():
        tmp.unlink()
    prof = copy.deepcopy(SAMPLE_PROFILE)

    # 1 valid sample has no ERROR lines
    msgs = validate_master(prof)
    assert hard_errors(msgs) == [], "check 1: valid sample should have no errors: %s" % msgs
    # 2 load/save round trip
    save_master(prof, tmp)
    back = load_master(tmp)
    assert back == prof, "check 2: save then load did not give back the same profile"
    # 3 all_facts returns every fact
    want = len([f for s in SECTION_KEYS for e in prof[s] for f in e["facts"]])
    assert len(all_facts(prof)) == want, "check 3: all_facts missed some facts"
    # 4 a fact carries its context
    f = all_facts(prof)["exp1.f1"]
    assert f["section"] == "experience" and f["entry_label"].startswith("Example Think Tank"), "check 4"
    assert f["numbers"] == ["3", "12"], "check 4b: numbers should survive"
    # 5 duplicate entry id is an ERROR
    bad = copy.deepcopy(prof); bad["experience"][1]["id"] = "exp1"
    assert any("duplicate id 'exp1'" in m for m in validate_master(bad)), "check 5"
    # 6 duplicate fact id is an ERROR
    bad = copy.deepcopy(prof); bad["experience"][1]["facts"][0]["id"] = "exp1.f1"
    assert any("duplicate fact id 'exp1.f1'" in m for m in validate_master(bad)), "check 6"
    # 7 skill with no evidence warns
    bad = copy.deepcopy(prof); bad["skills"].append({"id": "sk9", "name": "CFA", "evidence_fact_ids": []})
    assert any("claimed without proof" in m and "CFA" in m for m in validate_master(bad)), "check 7"
    # 8 skill pointing at a missing fact is an ERROR
    bad = copy.deepcopy(prof); bad["skills"][0]["evidence_fact_ids"] = ["nope.f1"]
    assert any("does not exist" in m for m in validate_master(bad)), "check 8"
    # 9 digit in text but empty numbers list warns
    bad = copy.deepcopy(prof)
    bad["experience"][0]["facts"][0]["numbers"] = []
    assert any("numbers' list is empty" in m for m in validate_master(bad)), "check 9"
    # 10 numbers list containing a number not in the text warns
    bad = copy.deepcopy(prof); bad["experience"][0]["facts"][0]["numbers"] = ["99"]
    assert any("not in its text" in m for m in validate_master(bad)), "check 10"
    # 11 bad date format is an ERROR
    bad = copy.deepcopy(prof); bad["education"][0]["start"] = "Sept 2024"
    assert any("YYYY-MM" in m for m in validate_master(bad)), "check 11"
    # 12 empty name is an ERROR
    bad = copy.deepcopy(prof); bad["personal"]["name"] = ""
    assert any("personal.name" in m for m in validate_master(bad)), "check 12"
    # 13 hash changes when a fact changes
    h1 = profile_hash(prof)
    prof["experience"][0]["facts"][0]["text"] = "Drafted 4 policy briefs on housing."
    h2 = profile_hash(prof)
    assert h1 != h2, "check 13: hash should change when a fact changes"
    # 14 hash is stable for identical content
    assert profile_hash(copy.deepcopy(prof)) == h2, "check 14"
    # 15 generated ids are never reused after a delete
    d2 = copy.deepcopy(SAMPLE_PROFILE)
    d2["experience"] = [e for e in d2["experience"] if e["id"] != "exp2"]
    assert next_entry_id(d2, "experience") != "exp2", "check 15: deleted id was offered again"
    assert next_fact_id(d2, "exp1") not in [f["id"] for f in d2["experience"][0]["facts"]], "check 15b"
    tmp.unlink(missing_ok=True)
    print("SELFTEST PASSED")


# ---------------------------------------------------------------------------
# Streamlit page (imported lazily so --demo/--selftest work without it)
# ---------------------------------------------------------------------------
def page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 3.1 master profile", layout="wide")
    st.info("**PIECE 3.1 | CHAPTER 3 | my facts, in one checkable format**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")

    with st.expander("What this piece does / does not do"):
        st.markdown(
            "**Does:** holds every true fact about you in one JSON file, each fact with a stable id; "
            "lets you add, edit, delete and reorder entries and facts; checks the file and explains "
            "problems in plain English; saves safely; downloads and uploads; loads a fake sample.\n\n"
            "**Does not:** write any CV or cover letter (that is pieces 3.5 and 3.7); read your real "
            "details out of the code; send anything anywhere; link to any other piece.")

    with st.expander("Why facts, and why ids"):
        st.markdown(
            "1. A fact is one short, checkable statement, so it can be checked one at a time.\n"
            "2. Every fact has an id, so a generated sentence can say exactly which facts it came from.\n"
            "3. If a sentence cannot name its facts, it is not allowed in a document.\n"
            "4. Numbers are listed separately so a checker can spot an invented number.\n"
            "5. Nothing is sent anywhere; everything stays in this file on your machine.")

    with st.expander("The master profile format (sample JSON)"):
        st.json(SAMPLE_PROFILE)

    if "profile" not in st.session_state:
        st.session_state["profile"] = load_master(DEMO_PROFILE) or copy.deepcopy(SAMPLE_PROFILE)
    if "saved" not in st.session_state:
        st.session_state["saved"] = ""
    prof = st.session_state["profile"]

    # ---- personal block ------------------------------------------------
    with st.expander("Personal details", expanded=True):
        p = prof.setdefault("personal", {})
        c1, c2 = st.columns(2)
        p["name"] = c1.text_input("Name", p.get("name", ""), key="p_name")
        p["email"] = c2.text_input("Email", p.get("email", ""), key="p_email")
        c3, c4 = st.columns(2)
        p["phone"] = c3.text_input("Phone", p.get("phone", ""), key="p_phone")
        p["location"] = c4.text_input("Location (town only on a CV)", p.get("location", ""), key="p_loc")
        p["availability"] = st.text_input("Availability (used only in a cover letter closing line)",
                                          p.get("availability", ""), key="p_avail")
        links = ["%s | %s" % (l.get("label", ""), l.get("url", "")) for l in p.get("links", [])]
        raw = st.text_area("Links, one per line as  label | url", "\n".join(links), key="p_links")
        p["links"] = []
        for line in raw.splitlines():
            if "|" in line:
                lab, url = line.split("|", 1)
                p["links"].append({"label": lab.strip(), "url": url.strip()})

    # ---- the five entry sections ---------------------------------------
    for sec in SECTION_KEYS:
        entries = prof.setdefault(sec, [])
        with st.expander("%s  (%d entries)" % (SECTION_LABELS[sec], len(entries))):
            ids = [e.get("id", "") for e in entries]
            pick = st.selectbox("Entry", ["(none)"] + ids, key="%s_pick" % sec)
            b1, b2, b3 = st.columns(3)
            if b1.button("Add entry", key="%s_add" % sec):
                fresh = {"id": next_entry_id(prof, sec)}
                if sec == "education":
                    fresh.update({"institution": "_unknown_", "degree": "_unknown_", "grade": "_unknown_"})
                else:
                    fresh.update({"role": "_unknown_", "organisation": "_unknown_"})
                fresh.update({"start": "", "end": "", "facts": []})
                entries.append(fresh)
                st.rerun()
            if pick != "(none)":
                i = ids.index(pick)
                if b2.button("Delete entry", key="%s_del" % sec):
                    entries.pop(i)
                    st.rerun()
                if b3.button("Move up", key="%s_up" % sec) and i > 0:
                    entries.insert(i - 1, entries.pop(i))
                    st.rerun()
            for i, e in enumerate(entries):
                tag = "%s_%d" % (sec, i)
                st.markdown("**%s**" % e.get("id", "?"))
                if sec == "education":
                    e["institution"] = st.text_input("Institution", e.get("institution", ""), key=tag + "i")
                    e["degree"] = st.text_input("Degree", e.get("degree", ""), key=tag + "d")
                    e["grade"] = st.text_input("Grade (keep the word 'predicted' if it is predicted)",
                                               e.get("grade", ""), key=tag + "g")
                else:
                    e["role"] = st.text_input("Role", e.get("role", ""), key=tag + "r")
                    e["organisation"] = st.text_input("Organisation", e.get("organisation", ""), key=tag + "o")
                e["start"] = st.text_input("Start (YYYY-MM or empty)", e.get("start", ""), key=tag + "s")
                e["end"] = st.text_input("End (YYYY-MM, or empty for 'now')", e.get("end", ""), key=tag + "e")
                st.caption("Facts, one per line:  fact text | tag, tag | number, number")
                lines = ["%s | %s | %s" % (f.get("text", ""), ", ".join(f.get("tags", [])),
                                           ", ".join(f.get("numbers", []))) for f in e.get("facts", [])]
                raw = st.text_area("facts", "\n".join(lines), key=tag + "f", label_visibility="collapsed")
                kept = []
                for n, line in enumerate(raw.splitlines()):
                    parts = [x.strip() for x in line.split("|")]
                    text = parts[0] if parts else ""
                    if not text:
                        continue
                    tags = [t for t in (parts[1].split(",") if len(parts) > 1 else []) if t.strip()]
                    nums = [t for t in (parts[2].split(",") if len(parts) > 2 else []) if t.strip()]
                    if n < len(e.get("facts", [])):
                        fid = e["facts"][n].get("id", "")
                    else:
                        fid = next_fact_id(prof, e["id"])
                    kept.append({"id": fid, "text": text, "tags": tags, "numbers": nums})
                e["facts"] = kept

    # ---- skills, languages, style, never claim -------------------------
    with st.expander("Skills (each must point at the facts that prove it)"):
        raw = st.text_area("One per line:  name | evidence fact ids, comma separated | level note",
                           "\n".join("%s | %s | %s" % (s.get("name", ""), ",".join(s.get("evidence_fact_ids", [])),
                                                       s.get("level_note", "")) for s in prof.get("skills", [])),
                           key="sk_raw")
        prof["skills"] = []
        for line in raw.splitlines():
            parts = [x.strip() for x in line.split("|")]
            if not parts or not parts[0]:
                continue
            prof["skills"].append({
                "id": "sk%d" % (len(prof["skills"]) + 1),
                "name": parts[0],
                "evidence_fact_ids": [x for x in (parts[1].split(",") if len(parts) > 1 else []) if x.strip()],
                "level_note": parts[2] if len(parts) > 2 else "",
            })
    with st.expander("Languages"):
        raw = st.text_area("One per line:  language | level",
                           "\n".join("%s | %s" % (l.get("language", ""), l.get("level", ""))
                                     for l in prof.get("languages", [])), key="lang_raw")
        prof["languages"] = []
        for line in raw.splitlines():
            bits = [x.strip() for x in line.split("|")]
            if bits and bits[0]:
                prof["languages"].append({"language": bits[0], "level": bits[1] if len(bits) > 1 else ""})
    with st.expander("Writing style and never_claim"):
        ws = prof.setdefault("writing_style", {})
        ws["tone"] = st.text_input("Tone", ws.get("tone", ""), key="ws_tone")
        ws["avoid_phrases"] = [x.strip() for x in st.text_input(
            "Phrases to avoid, comma separated", ", ".join(ws.get("avoid_phrases", [])), key="ws_av").split(",") if x.strip()]
        ws["sentence_length"] = st.text_input("Sentence length", ws.get("sentence_length", ""), key="ws_len")
        prof["never_claim"] = [x.strip() for x in st.text_input(
            "never_claim (things you do NOT have), comma separated",
            ", ".join(prof.get("never_claim", [])), key="nc").split(",") if x.strip()]

    # ---- validation, save, download, upload ----------------------------
    st.subheader("Checks")
    msgs = validate_master(prof)
    errs = hard_errors(msgs)
    for m in msgs:
        (st.error if m.startswith("ERROR") else st.warning)(m)
    if not msgs:
        st.success("No problems found.")

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("Save", disabled=bool(errs)):
        save_master(prof, DEMO_PROFILE)
        st.session_state["saved"] = "Saved to %s (hash %s)" % (DEMO_PROFILE.name, profile_hash(prof))
    if c2.button("Load sample (fake data)"):
        st.session_state["profile"] = copy.deepcopy(SAMPLE_PROFILE)
        st.rerun()
    if c3.button("New empty profile"):
        blank = copy.deepcopy(SAMPLE_PROFILE)
        for sec in SECTION_KEYS:
            blank[sec] = []
        blank["skills"], blank["languages"] = [], []
        st.session_state["profile"] = blank
        st.rerun()
    if st.session_state["saved"]:
        st.success(st.session_state["saved"])

    st.download_button("Download JSON", json.dumps(prof, indent=2, ensure_ascii=False),
                       file_name="master_profile.json", mime="application/json")
    up = st.file_uploader("Upload a profile JSON", type=["json"])
    if up is not None and st.button("Use uploaded file"):
        try:
            cand = json.loads(up.read().decode("utf-8"))
            bad = hard_errors(validate_master(cand))
            if bad:
                st.error("Not saved: " + " | ".join(bad))
            else:
                st.session_state["profile"] = cand
                st.rerun()
        except Exception as exc:  # a broken upload should not crash the page
            st.error("Could not read that file: %s" % exc)
    st.caption("Profile hash: %s" % profile_hash(prof))


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        page()
