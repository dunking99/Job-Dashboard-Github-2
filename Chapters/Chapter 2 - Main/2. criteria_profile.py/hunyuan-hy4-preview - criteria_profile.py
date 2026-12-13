"""
=====================================================================
PIECE 2.2  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: one place to say what suits me
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python criteria_profile.py --demo     |     python criteria_profile.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.2 | CHAPTER 2: FILTERING AND SHORTLISTING | one place to say what suits me"

import copy
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

# One place to edit each fixed list. Other pieces have their own copies.
SECTORS = [
    "Investment banking", "Asset management", "Trading and quant", "Risk and compliance",
    "Audit, tax and accounting", "Consulting and strategy", "Central banks and regulators",
    "Fintech", "Insurance", "Public policy", "Think tanks and research",
    "Civil service and government", "Parliament and political offices",
    "Public affairs and lobbying", "Charity and NGO", "Economics research",
]
LEVELS = ["graduate scheme", "internship", "placement", "apprenticeship",
          "trainee", "junior", "analyst", "entry level"]
COMPANY_TYPES = ["bank", "asset manager", "hedge fund / trading firm", "consultancy",
                 "accounting firm", "insurer", "fintech / start-up", "regulator",
                 "central bank", "government department", "think tank", "charity / NGO",
                 "university / research", "recruitment agency", "other"]
WEIGHT_KEYS = ["sector", "level", "location", "salary", "company", "freshness"]
POLICIES = ["include", "exclude", "neutral"]
SCORE_KEYS = ["graduation_year", "target_sectors", "must_have_keywords", "avoid_keywords",
              "levels_wanted", "max_years_experience_required", "locations", "remote_ok",
              "min_annual_salary", "unknown_salary_policy", "use_estimated_salaries",
              "company_types_preferred", "company_types_avoid", "favourite_employers",
              "blocked_employers", "deal_breakers", "weights"]

# Obviously fake sample values. No real personal data is stored in code.
SAMPLE_PROFILE = {
    "version": 1,
    "graduation_year": 2027,
    "target_sectors": ["Investment banking", "Asset management", "Public policy"],
    "must_have_keywords": [],
    "avoid_keywords": ["unpaid", "commission only"],
    "levels_wanted": ["graduate scheme", "internship", "placement", "junior"],
    "max_years_experience_required": 1,
    "locations": [{"place": "London", "weight": 1.0}, {"place": "Edinburgh", "weight": 0.6}],
    "remote_ok": True,
    "min_annual_salary": 25000,
    "unknown_salary_policy": "include",
    "use_estimated_salaries": False,
    "company_types_preferred": ["bank", "asset manager", "regulator", "think tank"],
    "company_types_avoid": ["recruitment agency"],
    "favourite_employers": [],
    "blocked_employers": [],
    "deal_breakers": [],
    "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10,
                "company": 10, "freshness": 5},
}


def _str_list(value):
    """A list must contain only words (strings)."""
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def load_profile(path):
    """Read the profile. If it is missing, use the fake sample so the page still works."""
    p = Path(path)
    if not p.exists():
        return copy.deepcopy(SAMPLE_PROFILE)
    return json.loads(p.read_text(encoding="utf-8"))


def validate_profile(p):
    """Return a list of plain-English problems. An empty list means the profile is fine."""
    if not isinstance(p, dict):
        return ["The whole profile must be a dictionary."]
    problems = []
    if not isinstance(p.get("version"), int):
        problems.append("version: must be a whole number.")
    year = p.get("graduation_year")
    if not isinstance(year, int) or not (1900 <= year <= 2100):
        problems.append("graduation_year: enter a year like 2027.")
    for key in ("target_sectors", "must_have_keywords", "avoid_keywords", "levels_wanted",
                "company_types_preferred", "company_types_avoid", "favourite_employers",
                "blocked_employers", "deal_breakers"):
        if not _str_list(p.get(key, [])):
            problems.append(key + ": must be a list of words.")
    for s in p.get("target_sectors", []) if _str_list(p.get("target_sectors", [])) else []:
        if s not in SECTORS:
            problems.append("target_sectors: '" + s + "' is not in the fixed list.")
    for level in p.get("levels_wanted", []) if _str_list(p.get("levels_wanted", [])) else []:
        if level not in LEVELS:
            problems.append("levels_wanted: '" + level + "' is not in the fixed list.")
    for key in ("company_types_preferred", "company_types_avoid"):
        for item in p.get(key, []) if _str_list(p.get(key, [])) else []:
            if item not in COMPANY_TYPES:
                problems.append(key + ": '" + item + "' is not in the fixed list.")
    years = p.get("max_years_experience_required")
    if not isinstance(years, int) or isinstance(years, bool) or years < 0:
        problems.append("max_years_experience_required: must be zero or more.")
    locs = p.get("locations")
    if not isinstance(locs, list):
        problems.append("locations: must be a list of places with weights.")
    else:
        for item in locs:
            if not isinstance(item, dict) or not str(item.get("place", "")).strip():
                problems.append("locations: each place needs a name.")
            elif not isinstance(item.get("weight"), (int, float)) or not (0 <= item["weight"] <= 1):
                problems.append("locations: each weight must be between 0 and 1.")
    for key in ("remote_ok", "use_estimated_salaries"):
        if not isinstance(p.get(key), bool):
            problems.append(key + ": must be ticked or unticked.")
    salary = p.get("min_annual_salary")
    if not isinstance(salary, (int, float)) or isinstance(salary, bool) or salary < 0:
        problems.append("min_annual_salary: must be zero (no minimum) or more.")
    if p.get("unknown_salary_policy") not in POLICIES:
        problems.append("unknown_salary_policy: choose include, exclude or neutral.")
    w = p.get("weights")
    if not isinstance(w, dict) or set(w.keys()) != set(WEIGHT_KEYS):
        problems.append("weights: all six parts need a number.")
    else:
        numbers_ok = True
        for k, v in w.items():
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
                problems.append("weights." + k + ": must be zero or more.")
                numbers_ok = False
        if numbers_ok and sum(w.values()) != 100:
            problems.append("weights: they add up to " + str(sum(w.values())) + ", but must add up to 100.")
    return problems


def save_profile(p, path):
    """Save atomically: write a temporary file in the same folder, then replace the real one."""
    problems = validate_profile(p)
    if problems:
        raise ValueError("Profile not saved: " + "; ".join(problems))
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmpname = tempfile.mkstemp(prefix=".profile_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, indent=2)
        os.replace(tmpname, target)
    finally:
        if os.path.exists(tmpname):
            os.unlink(tmpname)
    return target


def profile_hash(p):
    """Short hash of the scoring-relevant fields. 'version' is deliberately left out."""
    data = {k: p.get(k) for k in SCORE_KEYS}
    text = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _words(text):
    """Turn a text box of comma/newline separated words into a list."""
    parts = str(text).replace("\n", ",").split(",")
    return [x.strip() for x in parts if x.strip()]


def _lines(items):
    return ", ".join(items)


def _locations_from_text(text):
    """Lines like 'London, 1.0' become place/weight pairs. Bad lines are skipped."""
    out = []
    for line in str(text).splitlines():
        bits = [b.strip() for b in line.split(",")]
        if len(bits) >= 2 and bits[0]:
            try:
                out.append({"place": bits[0], "weight": float(bits[1])})
            except ValueError:
                pass
    return out


def run_page():
    """Streamlit page. Streamlit is imported here so --demo/--selftest need only Python."""
    import streamlit as st

    # First thing on the page: the required coloured banner.
    st.info("**PIECE 2.2 | CHAPTER 2 | one place to say what suits me**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("This page saves your criteria into profile.json next to this file. "
                 "It shows the JSON, checks the settings, and refuses to save unless the "
                 "six weights add up to 100. It does NOT score jobs, show a job list, "
                 "navigate anywhere, or read any other piece.")
    with st.expander("What each setting does"):
        st.write("target_sectors: the kinds of work you want. levels_wanted: the seniority you want. "
                 "must_have_keywords: words a job must contain. avoid_keywords and deal_breakers: "
                 "words that rule a job out. max_years_experience_required: reject jobs asking for more. "
                 "locations: places with a weight from 0 to 1. remote_ok: accept remote or hybrid. "
                 "min_annual_salary: 0 means no minimum. unknown_salary_policy: what to do when pay "
                 "is not stated. use_estimated_salaries: whether to trust day/hour conversions. "
                 "company_types_preferred/avoid and favourite/blocked employers: employer preferences. "
                 "weights: how many of the 100 points each part can earn.")

    profile_path = Path(__file__).resolve().with_name("profile.json")
    if "profile" not in st.session_state:
        st.session_state["profile"] = load_profile(profile_path)
    if not profile_path.exists():
        st.warning("No profile.json found. Showing the fake sample profile. Nothing is written until you press Save.")
    cur = st.session_state["profile"]

    if st.button("Load sample profile"):
        st.session_state["profile"] = copy.deepcopy(SAMPLE_PROFILE)
        st.rerun()
    up = st.file_uploader("Upload profile (checked before it is accepted)", type="json")
    if up is not None:
        try:
            candidate = json.loads(up.read().decode("utf-8"))
            bad = validate_profile(candidate)
            if bad:
                st.error("Upload refused: " + "; ".join(bad))
            else:
                st.session_state["profile"] = candidate
                st.success("Upload accepted. Press Save to write it to profile.json.")
                st.rerun()
        except Exception as exc:
            st.error("Could not read that JSON: " + str(exc))

    st.subheader("My criteria")
    year = st.number_input("Graduation year", min_value=1900, max_value=2100,
                           value=int(cur.get("graduation_year", 2027)))
    targets = st.multiselect("Target sectors", SECTORS, default=cur.get("target_sectors", []))
    must = st.text_area("Must-have keywords (comma separated)", _lines(cur.get("must_have_keywords", [])))
    avoid = st.text_area("Avoid keywords", _lines(cur.get("avoid_keywords", [])))
    levels = st.multiselect("Levels wanted", LEVELS, default=cur.get("levels_wanted", []))
    max_years = st.number_input("Maximum years of experience required", min_value=0, max_value=40,
                                value=int(cur.get("max_years_experience_required", 1)))
    loc_text = "\n".join(f"{x.get('place','')}, {x.get('weight',0)}" for x in cur.get("locations", []))
    loc_text = st.text_area("Locations, one per line as 'Place, weight'", loc_text)
    remote_ok = st.checkbox("Remote or hybrid is OK", value=bool(cur.get("remote_ok", True)))
    min_salary = st.number_input("Minimum annual salary (0 means no minimum)", min_value=0,
                                 value=int(cur.get("min_annual_salary", 25000)))
    st.caption("0 means no minimum. Only a clearly stated annual salary is compared with this.")
    policy = st.selectbox("When salary is unknown", POLICIES,
                          index=POLICIES.index(cur.get("unknown_salary_policy", "include")))
    use_est = st.checkbox("Use estimated salaries from day/hour rates",
                          value=bool(cur.get("use_estimated_salaries", False)))
    pref_types = st.multiselect("Preferred company types", COMPANY_TYPES,
                                default=cur.get("company_types_preferred", []))
    avoid_types = st.multiselect("Company types to avoid", COMPANY_TYPES,
                                 default=cur.get("company_types_avoid", []))
    favourites = st.text_area("Favourite employers", _lines(cur.get("favourite_employers", [])))
    blocked = st.text_area("Blocked employers", _lines(cur.get("blocked_employers", [])))
    breakers = st.text_area("Deal breakers", _lines(cur.get("deal_breakers", [])))

    st.subheader("Weights (must add up to 100)")
    st.caption("Each part can earn up to this many points. A weight of 0 switches that part off.")
    weights = {}
    cols = st.columns(3)
    for i, key in enumerate(WEIGHT_KEYS):
        with cols[i % 3]:
            weights[key] = st.number_input(key, min_value=0, max_value=100,
                                           value=int(cur.get("weights", {}).get(key, 0)))
    total = sum(weights.values())
    st.write("Running total: **" + str(total) + " / 100**")
    if total != 100:
        st.error("The weights add up to " + str(total) + ". Change them to 100 before saving.")

    draft = {
        "version": 1, "graduation_year": int(year), "target_sectors": targets,
        "must_have_keywords": _words(must), "avoid_keywords": _words(avoid),
        "levels_wanted": levels, "max_years_experience_required": int(max_years),
        "locations": _locations_from_text(loc_text), "remote_ok": bool(remote_ok),
        "min_annual_salary": int(min_salary), "unknown_salary_policy": policy,
        "use_estimated_salaries": bool(use_est),
        "company_types_preferred": pref_types, "company_types_avoid": avoid_types,
        "favourite_employers": _words(favourites), "blocked_employers": _words(blocked),
        "deal_breakers": _words(breakers), "weights": weights,
    }
    problems = validate_profile(draft)
    for problem in problems:
        st.caption("Check this: " + problem)
    st.download_button("Download profile", data=json.dumps(draft, indent=2),
                       file_name="profile.json", mime="application/json")
    if st.button("Save", disabled=(total != 100 or bool(problems))):
        save_profile(draft, profile_path)
        st.session_state["profile"] = draft
        st.success("Saved to " + str(profile_path))
    with st.expander("Current profile JSON"):
        st.json(draft)
    st.caption("Profile hash (for spotting out-of-date scores): " + profile_hash(draft))


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    # Own fake sample data, written next to this script.
    target = Path(__file__).resolve().with_name("profile_demo.json")
    save_profile(SAMPLE_PROFILE, target)
    print("Wrote fake profile to", target.name)
    print("Validation problems:", validate_profile(load_profile(target)))
    print("Profile hash:", profile_hash(load_profile(target)))
    print(json.dumps(load_profile(target), indent=2))


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1

    check(validate_profile(SAMPLE_PROFILE) == [], "valid sample passes")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["weights"]["sector"] = 34
    check(any("add up" in p for p in validate_profile(bad)), "weights not 100 fail")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["target_sectors"] = ["Made-up sector"]
    check(any("fixed list" in p for p in validate_profile(bad)), "unknown sector fails")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["target_sectors"] = []
    check(validate_profile(bad) == [], "empty targets allowed")
    h1 = profile_hash(SAMPLE_PROFILE)
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["weights"]["level"] = 24; bad["weights"]["sector"] = 36
    check(profile_hash(bad) != h1, "hash changes when a scoring field changes")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["version"] = 99
    check(profile_hash(bad) == h1, "hash does not change for version only")
    check(len(h1) == 16, "hash is short and stable length")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["unknown_salary_policy"] = "maybe"
    check(validate_profile(bad), "bad policy fails")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["locations"] = [{"place": "Leeds", "weight": 3}]
    check(validate_profile(bad), "bad location weight fails")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad["min_annual_salary"] = -1
    check(validate_profile(bad), "negative minimum salary fails")
    bad = copy.deepcopy(SAMPLE_PROFILE); bad.pop("weights")
    check(validate_profile(bad), "missing weights fails")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "profile.json"
        save_profile(SAMPLE_PROFILE, path)
        check(load_profile(path) == SAMPLE_PROFILE, "save then load roundtrip")
        check(list(Path(folder).glob(".profile_*.tmp")) == [], "atomic save leaves no temp file")
    try:
        save_profile({"weights": {}}, Path(tempfile.gettempdir()) / "should_not_exist.json")
        check(False, "invalid profile is refused")
    except ValueError:
        check(True, "invalid profile is refused")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        run_page()  # streamlit run criteria_profile.py

# Assumptions
# - The fixed sector, level and company-type lists are duplicated in other pieces on purpose.
# - An empty target_sectors list is a valid "no preference" setting.
# - version is excluded from profile_hash; graduation_year is included.
# - Upload loads into the page only; Save is the only step that writes profile.json.
# - The sample profile uses obviously fake values and no real personal data.
