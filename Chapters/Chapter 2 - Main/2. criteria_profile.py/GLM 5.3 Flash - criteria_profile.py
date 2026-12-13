"""
=====================================================================
PIECE 2.2  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: One place to say what suits me; saves profile.json
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python criteria_profile.py --demo     |     python criteria_profile.py --selftest
             streamlit run criteria_profile.py     (the page)
Depends on: nothing
=====================================================================
"""

import hashlib
import json
import os
import sys
from pathlib import Path

# ---------------------------------------------------------------------
# The fixed lists of choices. Edit them here, in one place.
# ---------------------------------------------------------------------
SECTORS = [
    "Investment banking", "Asset management", "Trading and quant", "Risk and compliance",
    "Audit, tax and accounting", "Consulting and strategy", "Central banks and regulators",
    "Fintech", "Insurance", "Public policy", "Think tanks and research",
    "Civil service and government", "Parliament and political offices",
    "Public affairs and lobbying", "Charity and NGO", "Economics research",
]

LEVELS = [
    "graduate scheme", "internship", "placement", "apprenticeship",
    "trainee", "junior", "analyst", "entry level",
]

COMPANY_TYPES = [
    "bank", "asset manager", "hedge fund / trading firm", "consultancy", "accounting firm",
    "insurer", "fintech / start-up", "regulator", "central bank", "government department",
    "think tank", "charity / NGO", "university / research", "recruitment agency", "other",
]

SCORE_PARTS = ["sector", "level", "location", "salary", "company", "freshness"]
POLICIES = ["include", "exclude", "neutral"]

# A fake sample profile. No real personal data anywhere.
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

# The fields that change a relevance score. Used for the hash.
SCORING_FIELDS = [
    "target_sectors", "must_have_keywords", "avoid_keywords", "levels_wanted",
    "max_years_experience_required", "locations", "remote_ok", "min_annual_salary",
    "unknown_salary_policy", "use_estimated_salaries", "company_types_preferred",
    "company_types_avoid", "favourite_employers", "blocked_employers",
    "deal_breakers", "weights",
]


def load_profile(path):
    """Read a profile JSON file and return it as a dict."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError("Profile file not found: %s" % p)
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def validate_profile(profile):
    """Return a list of plain-English problems. Empty list means the profile is fine."""
    problems = []
    if not isinstance(profile, dict):
        return ["The profile must be a JSON object (curly braces), not a list or text."]

    weights = profile.get("weights", {})
    if not isinstance(weights, dict):
        problems.append("'weights' must be an object with the six part names.")
    else:
        for part in SCORE_PARTS:
            if part not in weights:
                problems.append("'weights' is missing '%s'." % part)
            else:
                w = weights[part]
                if not isinstance(w, (int, float)) or isinstance(w, bool):
                    problems.append("Weight for '%s' must be a number." % part)
                elif w < 0 or w > 100:
                    problems.append("Weight for '%s' must be between 0 and 100." % part)
        extra = set(weights) - set(SCORE_PARTS)
        if extra:
            problems.append("'weights' has names I do not know: %s." % ", ".join(sorted(extra)))
        if not problems:
            total = sum(weights.get(p, 0) for p in SCORE_PARTS)
            if total != 100:
                problems.append("The weights add up to %s, not 100. Change them so they add up to 100." % total)

    sectors = profile.get("target_sectors", [])
    if not isinstance(sectors, list):
        problems.append("'target_sectors' must be a list (it is fine for it to be empty).")
    else:
        for s in sectors:
            if s not in SECTORS:
                problems.append("'%s' is not a sector I know. Pick from the list." % s)

    for field, allowed, label in (
        ("levels_wanted", LEVELS, "level"),
        ("company_types_preferred", COMPANY_TYPES, "company type"),
        ("company_types_avoid", COMPANY_TYPES, "company type"),
    ):
        value = profile.get(field, [])
        if not isinstance(value, list):
            problems.append("'%s' must be a list." % field)
        else:
            for v in value:
                if v not in allowed:
                    problems.append("'%s' is not a %s I know." % (v, label))

    for field in ("must_have_keywords", "avoid_keywords", "favourite_employers",
                  "blocked_employers", "deal_breakers"):
        if not isinstance(profile.get(field, []), list):
            problems.append("'%s' must be a list." % field)

    gy = profile.get("graduation_year", "")
    if gy not in ("", None) and not isinstance(gy, int):
        problems.append("'graduation_year' must be a year (a number) or empty.")

    mas = profile.get("min_annual_salary", 0)
    if not isinstance(mas, (int, float)) or isinstance(mas, bool) or mas < 0:
        problems.append("'min_annual_salary' must be 0 or more. 0 means no minimum.")

    if profile.get("unknown_salary_policy") not in POLICIES:
        problems.append("'unknown_salary_policy' must be one of: %s." % ", ".join(POLICIES))

    my = profile.get("max_years_experience_required", 0)
    if not isinstance(my, (int, float)) or isinstance(my, bool) or my < 0:
        problems.append("'max_years_experience_required' must be 0 or more.")

    locs = profile.get("locations", [])
    if not isinstance(locs, list):
        problems.append("'locations' must be a list of {place, weight}.")
    else:
        for item in locs:
            if not isinstance(item, dict) or "place" not in item or "weight" not in item:
                problems.append("Every location needs a 'place' and a 'weight'.")
            else:
                w = item["weight"]
                if not isinstance(w, (int, float)) or isinstance(w, bool) or w < 0 or w > 1:
                    problems.append("Location weight for '%s' must be between 0 and 1." % item["place"])

    for field in ("remote_ok", "use_estimated_salaries"):
        if not isinstance(profile.get(field), bool):
            problems.append("'%s' must be true or false." % field)

    return problems


def save_profile(profile, path):
    """Write the profile safely: to a temporary file first, then swap it in."""
    p = Path(path)
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)
    os.replace(str(tmp), str(p))  # atomic on Windows and Linux
    return p


def profile_hash(profile):
    """A short hash of the fields that change scores.

    Another piece can compare this with the hash stored next to a score to
    tell that the score is out of date.
    """
    slim = {k: profile.get(k) for k in SCORING_FIELDS}
    blob = json.dumps(slim, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def default_profile():
    """A fresh copy of the sample profile (so editing it never spoils the sample)."""
    return json.loads(json.dumps(SAMPLE_PROFILE))


# ---------------------------------------------------------------------
# The Streamlit page.
# ---------------------------------------------------------------------
def run_page(profile_path):
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.2 criteria profile", layout="wide")
    st.info("PIECE 2.2 | CHAPTER 2 | Criteria profile (what suits me)\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.",
            icon="\u2139")

    with st.expander("What this piece does / does not do"):
        st.markdown(
            "DOES: lets you set your criteria in one place and saves them to "
            f"`{profile_path}` (written safely, to a temp file first).\n\n"
            "DOES NOT: read jobs, score jobs, build a shortlist, or connect to any "
            "other piece. There is no menu and no navigation here.")

    # ---- Load what is on disk, or start from the sample. ----
    if "profile" not in st.session_state:
        if Path(profile_path).exists():
            try:
                st.session_state["profile"] = load_profile(profile_path)
                st.success("Loaded the existing file %s." % profile_path)
            except Exception as exc:  # broken JSON etc.
                st.error("Could not read %s (%s). Showing the sample instead." % (profile_path, exc))
                st.session_state["profile"] = default_profile()
        else:
            st.session_state["profile"] = default_profile()
            st.warning("No profile file yet, so the sample profile is shown. Press Save to keep it.")

    p = st.session_state["profile"]

    if st.button("Load sample profile"):
        st.session_state["profile"] = default_profile()
        st.rerun()

    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        with c1:
            graduation_year = st.text_input("Graduation year (blank if not sure)",
                                            value=str(p.get("graduation_year", "")))
            target_sectors = st.multiselect("Target sectors", SECTORS,
                                            default=[s for s in p.get("target_sectors", []) if s in SECTORS])
            levels_wanted = st.multiselect("Levels wanted", LEVELS,
                                           default=[l for l in p.get("levels_wanted", []) if l in LEVELS])
            max_years = st.number_input("Maximum years of experience required",
                                        min_value=0, max_value=20,
                                        value=int(p.get("max_years_experience_required", 1)))
            must_have = st.text_input("Must-have keywords (comma separated)",
                                      value=", ".join(p.get("must_have_keywords", [])))
            avoid = st.text_input("Avoid keywords (comma separated)",
                                  value=", ".join(p.get("avoid_keywords", [])))
            deal_breakers = st.text_input("Deal breakers (comma separated)",
                                          value=", ".join(p.get("deal_breakers", [])))
        with c2:
            min_salary = st.number_input("Minimum annual salary (0 means no minimum)",
                                         min_value=0, value=int(p.get("min_annual_salary", 0)), step=1000)
            policy = st.selectbox("When the salary is unknown", POLICIES,
                                  index=POLICIES.index(p.get("unknown_salary_policy", "include")))
            use_est = st.checkbox("Use estimated salaries (worked out from daily or hourly rates)",
                                  value=bool(p.get("use_estimated_salaries", False)))
            remote_ok = st.checkbox("Remote working is fine", value=bool(p.get("remote_ok", True)))
            places = st.text_area("Places, one per line as: place, weight (weight 0 to 1)",
                                  value="\n".join("%s, %s" % (l.get("place", ""), l.get("weight", ""))
                                                  for l in p.get("locations", [])))
            fav = st.text_input("Favourite employers (comma separated)",
                                value=", ".join(p.get("favourite_employers", [])))
            blocked = st.text_input("Blocked employers (comma separated)",
                                    value=", ".join(p.get("blocked_employers", [])))
            pref_types = st.multiselect("Preferred company types", COMPANY_TYPES,
                                        default=[t for t in p.get("company_types_preferred", [])
                                                 if t in COMPANY_TYPES])
            avoid_types = st.multiselect("Company types to avoid", COMPANY_TYPES,
                                         default=[t for t in p.get("company_types_avoid", [])
                                                  if t in COMPANY_TYPES])

        st.subheader("How much each part of the score counts (must add up to 100)")
        weights = {}
        wcols = st.columns(len(SCORE_PARTS))
        for i, part in enumerate(SCORE_PARTS):
            with wcols[i]:
                weights[part] = st.number_input(part, min_value=0, max_value=100,
                                                value=int(p["weights"].get(part, 0)))
        total = sum(weights.values())
        if total == 100:
            st.success("Weights add up to 100. Good.")
        else:
            st.error("Weights add up to %d. They must add up to 100 before you can save." % total)

        st.subheader("Company type")
        st.caption("Chosen company types above are used when scoring. Types are guesses from the "
                   "employer name, made in piece 2.3.")
        submitted = st.form_submit_button("Save")

    problems = []
    if submitted:
        new_profile = {
            "version": 1,
            "graduation_year": int(graduation_year) if graduation_year.strip().isdigit() else "",
            "target_sectors": target_sectors,
            "must_have_keywords": [k.strip() for k in must_have.split(",") if k.strip()],
            "avoid_keywords": [k.strip() for k in avoid.split(",") if k.strip()],
            "levels_wanted": levels_wanted,
            "max_years_experience_required": int(max_years),
            "locations": [],
            "remote_ok": bool(remote_ok),
            "min_annual_salary": int(min_salary),
            "unknown_salary_policy": policy,
            "use_estimated_salaries": bool(use_est),
            "company_types_preferred": pref_types,
            "company_types_avoid": avoid_types,
            "favourite_employers": [e.strip() for e in fav.split(",") if e.strip()],
            "blocked_employers": [e.strip() for e in blocked.split(",") if e.strip()],
            "deal_breakers": [k.strip() for k in deal_breakers.split(",") if k.strip()],
            "weights": {k: int(v) for k, v in weights.items()},
        }
        for line in places.splitlines():
            line = line.strip()
            if not line:
                continue
            bits = [b.strip() for b in line.split(",")]
            place = bits[0]
            weight = 1.0
            if len(bits) > 1:
                try:
                    weight = float(bits[1])
                except ValueError:
                    pass
            new_profile["locations"].append({"place": place, "weight": weight})

        problems = validate_profile(new_profile)
        if problems:
            for pr in problems:
                st.error(pr)
        else:
            save_profile(new_profile, profile_path)
            st.session_state["profile"] = new_profile
            st.success("Saved to %s" % profile_path)

    with st.expander("What each setting does", expanded=False):
        st.markdown("""
- **Target sectors** - the kinds of work you want. Jobs tagged with these score highest.
- **Levels wanted** - graduate scheme, internship and so on. 'Analyst' and 'entry level' get half marks even when not listed.
- **Maximum years of experience** - if an advert asks for more years than this, the job is excluded.
- **Must-have keywords** - words that add a little extra to the score when they appear.
- **Avoid keywords / deal breakers** - if these appear in the title or description the job is excluded.
- **Minimum annual salary** - 0 means you do not care. Below it the salary part of the score falls away to nothing.
- **Unknown salary policy** - include gives half the salary points, exclude removes the job, neutral gives half.
- **Use estimated salaries** - off means daily, hourly, weekly and monthly rates are ignored for scoring.
- **Places and weights** - 1.0 is perfect, 0.6 means good but not perfect. Unknown places get 40% of the points.
- **Remote working is fine** - if the job says remote or hybrid you get the full location points.
- **Favourite / blocked employers** - favourites get full company points; blocked employers are excluded.
- **Company types** - preferred types get 70% of the company points; avoided types are excluded when the type is known for sure.
- **Weights** - how much of the 100 each part is worth. A weight of 0 switches that part off.
""")

    with st.expander("The profile as JSON (this is exactly what is saved)"):
        st.json(st.session_state["profile"])
        st.caption("Profile hash (changes when a scoring field changes): %s"
                   % profile_hash(st.session_state["profile"]))

    st.download_button("Download profile",
                       data=json.dumps(st.session_state["profile"], indent=2, ensure_ascii=False),
                       file_name="profile.json", mime="application/json")

    uploaded = st.file_uploader("Upload a profile (checked before it is used)", type=["json"])
    if uploaded is not None:
        try:
            candidate = json.loads(uploaded.read().decode("utf-8"))
        except Exception as exc:
            st.error("That file is not valid JSON (%s)." % exc)
            candidate = None
        if candidate is not None:
            ups = validate_profile(candidate)
            if ups:
                st.error("Not accepted. Fix these and upload again:")
                for u in ups:
                    st.error(u)
            else:
                st.session_state["profile"] = candidate
                save_profile(candidate, profile_path)
                st.success("Uploaded profile checked and saved.")
                st.rerun()


def run_demo():
    """Write a sample profile next to this script so you can see the file it makes."""
    target = Path("profile_demo.json")
    save_profile(default_profile(), target)
    print("PIECE 2.2 demo")
    print("Wrote a sample profile to %s" % target.resolve())
    print("Problems found by the validator: %s" % (validate_profile(default_profile()) or "none"))
    print("Profile hash: %s" % profile_hash(default_profile()))
    print("Open the page with:  streamlit run criteria_profile.py")


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    good = default_profile()
    ck("sample profile is valid", validate_profile(good) == [])

    bad = default_profile()
    bad["weights"]["sector"] = 40          # now the weights add up to 105
    ck("weights not 100 are rejected", any("not 100" in p for p in validate_profile(bad)))

    bad = default_profile()
    bad["target_sectors"] = ["Space farming"]
    ck("unknown sector rejected", any("Space farming" in p for p in validate_profile(bad)))

    empty = default_profile()
    empty["target_sectors"] = []
    ck("empty target sectors allowed", validate_profile(empty) == [])

    bad = default_profile()
    bad["unknown_salary_policy"] = "perhaps"
    ck("bad salary policy rejected", validate_profile(bad) != [])

    bad = default_profile()
    bad["locations"] = [{"place": "London", "weight": 3.0}]
    ck("location weight over 1 rejected", validate_profile(bad) != [])

    h1 = profile_hash(good)
    changed = default_profile()
    changed["min_annual_salary"] = 99999
    ck("hash changes when a scoring field changes", profile_hash(changed) != h1)

    other = default_profile()
    other["version"] = 99
    ck("hash ignores version", profile_hash(other) == h1)

    other = default_profile()
    other["graduation_year"] = 1990
    ck("hash ignores graduation year", profile_hash(other) == h1)

    target = Path("profile_demo_selftest.json")
    if target.exists():
        target.unlink()
    save_profile(good, target)
    ck("atomic save writes the file", target.exists())
    ck("atomic save leaves no temp file", not Path(str(target) + ".tmp").exists())
    back = load_profile(target)
    ck("saved file reads back the same", back == good)
    target.unlink()

    try:
        load_profile("definitely_not_here.json")
        ck("load_profile raises on a missing file", False)
    except FileNotFoundError:
        ck("load_profile raises on a missing file", True)

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    # Under "streamlit run" the word --selftest / --demo is not in the arguments,
    # so this falls through to the page.
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        run_page("profile_demo.json" if "--demo-page" in sys.argv else "profile.json")
