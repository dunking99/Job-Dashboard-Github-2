"""
=====================================================================
PIECE 2.2  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Page to set my criteria; saves profile.json
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python criteria_profile.py --demo     |     python criteria_profile.py --selftest
Depends on: nothing
=====================================================================

What this piece does: lets me write down what kind of job suits me,
checks that the choices make sense, and saves them in profile.json.

What it deliberately does NOT do: it does not score jobs, browse jobs,
or read the merged job list. It does not log in. It is not a home page.
"""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

# This file's own folder. Demo and save files sit next to the script.
HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Fixed choice lists. Edit them here, in this one place.
# ---------------------------------------------------------------------------
SECTORS = [
    "Investment banking",
    "Asset management",
    "Trading and quant",
    "Risk and compliance",
    "Audit, tax and accounting",
    "Consulting and strategy",
    "Central banks and regulators",
    "Fintech",
    "Insurance",
    "Public policy",
    "Think tanks and research",
    "Civil service and government",
    "Parliament and political offices",
    "Public affairs and lobbying",
    "Charity and NGO",
    "Economics research",
]

LEVELS = [
    "graduate scheme",
    "internship",
    "placement",
    "apprenticeship",
    "trainee",
    "junior",
    "analyst",
    "entry level",
]

COMPANY_TYPES = [
    "bank",
    "asset manager",
    "hedge fund / trading firm",
    "consultancy",
    "accounting firm",
    "insurer",
    "fintech / start-up",
    "regulator",
    "central bank",
    "government department",
    "think tank",
    "charity / NGO",
    "university / research",
    "recruitment agency",
    "other",
]

SALARY_POLICIES = ["include", "exclude", "neutral"]

WEIGHT_KEYS = ["sector", "level", "location", "salary", "company", "freshness"]

# Fields that change the score. version is deliberately not in this list,
# so a version bump does not make every saved score look out of date.
SCORING_FIELDS = [
    "graduation_year",
    "target_sectors",
    "must_have_keywords",
    "avoid_keywords",
    "levels_wanted",
    "max_years_experience_required",
    "locations",
    "remote_ok",
    "min_annual_salary",
    "unknown_salary_policy",
    "use_estimated_salaries",
    "company_types_preferred",
    "company_types_avoid",
    "favourite_employers",
    "blocked_employers",
    "deal_breakers",
    "weights",
]


def sample_profile():
    """Obviously fake sample. Not a real person's details."""
    return {
        "version": 1,
        "graduation_year": 2027,
        "target_sectors": ["Investment banking", "Asset management", "Public policy"],
        "must_have_keywords": [],
        "avoid_keywords": ["unpaid", "commission only"],
        "levels_wanted": ["graduate scheme", "internship", "placement", "junior"],
        "max_years_experience_required": 1,
        "locations": [
            {"place": "London", "weight": 1.0},
            {"place": "Edinburgh", "weight": 0.6},
        ],
        "remote_ok": True,
        "min_annual_salary": 25000,
        "unknown_salary_policy": "include",
        "use_estimated_salaries": False,
        "company_types_preferred": ["bank", "asset manager", "regulator", "think tank"],
        "company_types_avoid": ["recruitment agency"],
        "favourite_employers": [],
        "blocked_employers": [],
        "deal_breakers": [],
        "weights": {
            "sector": 35,
            "level": 25,
            "location": 15,
            "salary": 10,
            "company": 10,
            "freshness": 5,
        },
    }


def _as_text_list(value):
    """True if value is a list of strings."""
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def validate_profile(data):
    """
    Check a profile dict. Returns a list of plain-English problems.
    An empty list means the profile is fine.
    """
    problems = []
    if not isinstance(data, dict):
        return ["The profile is not a JSON object."]

    if "version" not in data:
        problems.append("Missing version.")
    elif not isinstance(data.get("version"), int):
        problems.append("version must be a whole number.")

    year = data.get("graduation_year")
    if isinstance(year, bool) or not isinstance(year, int):
        problems.append("graduation_year must be a whole number, for example 2027.")
    elif year < 2000 or year > 2045:
        problems.append("graduation_year looks unlikely. Use a year between 2000 and 2045.")

    sectors = data.get("target_sectors")
    if not _as_text_list(sectors):
        problems.append("target_sectors must be a list of sector names. An empty list is allowed.")
    else:
        for name in sectors:
            if name not in SECTORS:
                problems.append("Unknown sector: %s. Pick one from the fixed list." % name)

    for key in ("must_have_keywords", "avoid_keywords", "favourite_employers", "blocked_employers", "deal_breakers"):
        if not _as_text_list(data.get(key)):
            problems.append("%s must be a list of words. An empty list is allowed." % key)

    levels = data.get("levels_wanted")
    if not _as_text_list(levels):
        problems.append("levels_wanted must be a list. An empty list is allowed.")
    else:
        for name in levels:
            if name not in LEVELS:
                problems.append("Unknown level: %s." % name)

    years = data.get("max_years_experience_required")
    if isinstance(years, bool) or not isinstance(years, int) or years < 0:
        problems.append("max_years_experience_required must be a whole number, 0 or more.")

    locations = data.get("locations")
    if not isinstance(locations, list):
        problems.append("locations must be a list of places with weights.")
    else:
        for index, item in enumerate(locations):
            if not isinstance(item, dict):
                problems.append("Location %s must be an object with place and weight." % (index + 1))
                continue
            place = item.get("place")
            weight = item.get("weight")
            if not isinstance(place, str) or place.strip() == "":
                problems.append("Location %s needs a place name." % (index + 1))
            if isinstance(weight, bool) or not isinstance(weight, (int, float)):
                problems.append("Location %s needs a weight between 0 and 1." % (index + 1))
            elif weight < 0 or weight > 1:
                problems.append("Location weight for %s must be between 0 and 1." % (place or index + 1))

    if not isinstance(data.get("remote_ok"), bool):
        problems.append("remote_ok must be true or false.")

    salary = data.get("min_annual_salary")
    if isinstance(salary, bool) or not isinstance(salary, (int, float)) or salary < 0:
        problems.append("min_annual_salary must be 0 or more. Use 0 if you have no minimum.")

    if data.get("unknown_salary_policy") not in SALARY_POLICIES:
        problems.append("unknown_salary_policy must be include, exclude, or neutral.")

    if not isinstance(data.get("use_estimated_salaries"), bool):
        problems.append("use_estimated_salaries must be true or false.")

    for key in ("company_types_preferred", "company_types_avoid"):
        values = data.get(key)
        if not _as_text_list(values):
            problems.append("%s must be a list of company types." % key)
        else:
            for name in values:
                if name not in COMPANY_TYPES:
                    problems.append("Unknown company type in %s: %s." % (key, name))

    weights = data.get("weights")
    if not isinstance(weights, dict):
        problems.append("weights must be an object with sector, level, location, salary, company, freshness.")
    else:
        total = 0
        for key in WEIGHT_KEYS:
            value = weights.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                problems.append("Weight for %s must be a number." % key)
            elif value < 0:
                problems.append("Weight for %s cannot be negative." % key)
            else:
                total += value
        missing = [key for key in WEIGHT_KEYS if key not in weights]
        if missing:
            problems.append("Weights are missing: %s." % ", ".join(missing))
        elif not any(isinstance(weights.get(key), bool) for key in WEIGHT_KEYS):
            if abs(total - 100) > 0.001:
                problems.append("Weights must add up to 100. They currently add up to %s." % total)

    return problems


def profile_hash(data):
    """
    Stable hash of the fields that affect a score.
    Changing only version does not change this hash.
    """
    scoring = {}
    for key in SCORING_FIELDS:
        scoring[key] = data.get(key)
    payload = json.dumps(scoring, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_profile(path):
    """Read a profile JSON file. Raises FileNotFoundError if it is missing."""
    file_path = Path(path)
    # utf-8-sig tolerates a BOM if the file was saved from some editors.
    raw = file_path.read_text(encoding="utf-8-sig")
    return json.loads(raw)


def save_profile(data, path):
    """
    Write the profile atomically: a temporary file, then replace.
    If the computer stops halfway, the old file is left in place.
    """
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    problems = validate_profile(data)
    if problems:
        raise ValueError("Profile is not valid: " + " ".join(problems))

    text = json.dumps(data, indent=2, ensure_ascii=True) + "\n"
    # Temporary file in the same folder so replace() stays on one drive.
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        dir=str(file_path.parent),
        prefix=file_path.name + ".",
        suffix=".tmp",
        delete=False,
    )
    tmp_name = handle.name
    try:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        os.replace(tmp_name, file_path)
    except Exception:
        handle.close()
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise
    if os.path.exists(tmp_name):
        # replace() should have removed it. If it is still here, clean up.
        os.remove(tmp_name)


def _lines(text):
    """Split a text box into clean lines. Blank lines are dropped."""
    lines = []
    for line in (text or "").splitlines():
        item = line.strip()
        if item:
            lines.append(item)
    return lines


def _parse_locations(text):
    """
    One place per line: London, 1.0
    Returns (locations, problems).
    """
    locations = []
    problems = []
    for line in _lines(text):
        if "," not in line:
            problems.append("Each place needs a comma and a weight, for example: London, 1.0")
            continue
        place, weight_text = line.rsplit(",", 1)
        place = place.strip()
        try:
            weight = float(weight_text.strip())
        except ValueError:
            problems.append("Could not read the weight for %s." % (place or line))
            continue
        locations.append({"place": place, "weight": weight})
    return locations, problems


def _locations_text(locations):
    rows = []
    for item in locations or []:
        rows.append("%s, %s" % (item.get("place", ""), item.get("weight", "")))
    return "\n".join(rows)


def run_demo():
    """Write a fake sample profile to profile_demo.json and print the checks."""
    path = HERE / "profile_demo.json"
    data = sample_profile()
    save_profile(data, path)
    loaded = load_profile(path)
    print("PIECE 2.2 demo - criteria profile")
    print("Wrote sample profile to: " + str(path))
    print("Validation problems: %s" % (validate_profile(loaded) or "none"))
    print("Profile hash: " + profile_hash(loaded))
    print("Graduation year in the sample is fake: %s" % loaded["graduation_year"])
    print("")
    print("Assumptions:")
    print("- The page writes profile.json. --demo writes profile_demo.json so it does not overwrite a real profile.")
    print("- An empty target-sector list is allowed. It means 'no sector preference yet', not 'match everything'.")
    print("- min_annual_salary of 0 means there is no minimum.")
    print("- Only the fields listed in SCORING_FIELDS affect the hash. version does not.")


def run_selftest():
    """At least 10 checks. Uses a temporary folder, never a real profile."""
    try:
        sample = sample_profile()
        assert validate_profile(sample) == [], "valid sample passes"

        bad_weights = sample_profile()
        bad_weights["weights"] = {
            "sector": 30, "level": 20, "location": 10, "salary": 10, "company": 10, "freshness": 5,
        }
        weight_problems = validate_profile(bad_weights)
        assert any("add up to 100" in item for item in weight_problems), "weights not summing to 100 fail"

        bad_sector = sample_profile()
        bad_sector["target_sectors"] = ["Space mining"]
        assert any("Unknown sector" in item for item in validate_profile(bad_sector)), "unknown sector fails"

        empty_targets = sample_profile()
        empty_targets["target_sectors"] = []
        empty_targets["levels_wanted"] = []
        assert validate_profile(empty_targets) == [], "empty targets allowed"

        changed = sample_profile()
        changed["target_sectors"] = ["Fintech"]
        assert profile_hash(changed) != profile_hash(sample), "hash changes when a scoring field changes"

        version_only = sample_profile()
        version_only["version"] = 99
        assert profile_hash(version_only) == profile_hash(sample), "hash ignores version"

        negative = sample_profile()
        negative["min_annual_salary"] = -1
        assert any("min_annual_salary" in item for item in validate_profile(negative)), "negative salary fails"

        bad_policy = sample_profile()
        bad_policy["unknown_salary_policy"] = "maybe"
        assert any("unknown_salary_policy" in item for item in validate_profile(bad_policy)), "bad policy fails"

        heavy = sample_profile()
        heavy["locations"] = [{"place": "London", "weight": 1.4}]
        assert any("between 0 and 1" in item for item in validate_profile(heavy)), "location weight above 1 fails"

        folder = Path(tempfile.mkdtemp(prefix="piece_2_2_"))
        target = folder / "profile.json"
        save_profile(sample, target)
        assert target.exists(), "save wrote the file"
        leftovers = list(folder.glob("*.tmp"))
        assert leftovers == [], "atomic save leaves no temp file"
        loaded = load_profile(target)
        assert loaded["graduation_year"] == 2027, "round trip keeps the year"
        assert profile_hash(loaded) == profile_hash(sample), "round trip keeps the hash"

        # A failed save must not leave a temp file either.
        try:
            save_profile(bad_weights, folder / "bad.json")
            raise AssertionError("invalid profile should not save")
        except ValueError:
            pass
        assert list(folder.glob("*.tmp")) == [], "failed save leaves no temp file"
        assert not (folder / "bad.json").exists(), "invalid profile was not written"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def _render_page():
    """The Streamlit page. Imported only when we are actually showing the page."""
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.2 criteria profile", layout="wide")
    st.info(
        "PIECE 2.2 | CHAPTER 2 | Page to set my criteria; saves profile.json\n\n"
        "Stand-alone piece. It is not the app. It does only this one requirement."
    )
    with st.expander("What this piece does / does not do"):
        st.write(
            "This page is where you say what suits you: sectors, level, places, "
            "pay, employers to avoid, and how important each part is. "
            "Save writes profile.json next to this script. "
            "It does not score jobs, does not browse the merged list, and does not apply to anything."
        )

    profile_path = HERE / "profile.json"

    if "form_nonce" not in st.session_state:
        st.session_state["form_nonce"] = 0

    if "profile" not in st.session_state:
        if profile_path.exists():
            try:
                st.session_state["profile"] = load_profile(profile_path)
                st.session_state["load_note"] = "Loaded existing profile.json."
            except (OSError, json.JSONDecodeError) as error:
                st.session_state["profile"] = sample_profile()
                st.session_state["load_note"] = "Could not read profile.json (%s). Showing the sample in memory only." % error
        else:
            st.session_state["profile"] = sample_profile()
            st.session_state["load_note"] = "No profile.json yet. Showing the sample in memory. Nothing is written until you press Save."

    def fresh_form(note, profile):
        # A new nonce makes Streamlit build new widgets, so loaded values show up.
        st.session_state["profile"] = profile
        st.session_state["load_note"] = note
        st.session_state["form_nonce"] = st.session_state["form_nonce"] + 1

    if st.button("Load sample profile"):
        fresh_form("Sample loaded into the form. Not saved until you press Save.", sample_profile())
        st.rerun()

    nonce = st.session_state["form_nonce"]

    st.caption(st.session_state.get("load_note", ""))
    current = st.session_state["profile"]

    with st.expander("Profile JSON (the exact shape this piece saves)"):
        st.code(json.dumps(current, indent=2), language="json")

    with st.expander("What each setting does"):
        st.markdown(
            """
- **Graduation year** is stored for later pieces. This page does not use it to reject jobs.
- **Target sectors** are the fields you want. Leave empty if you have not decided.
- **Must-have keywords** are extra words you want in the job text. They are not a hard block on this page.
- **Avoid keywords** are words that should later exclude a job, such as unpaid.
- **Levels wanted** are entry routes such as graduate scheme or internship.
- **Max years required** is the most experience a posting may demand before it is too senior.
- **Locations and weights** say where you will go. 1 is best, 0.6 is acceptable. Weights are not the score weights.
- **Remote ok** means a remote or hybrid job can still score well on place.
- **Minimum salary** of 0 means no minimum. Unknown salaries follow the policy: include, exclude, or neutral.
- **Use estimated salaries** lets a later piece use day/hour conversions. Leave it off if you only trust a stated yearly figure.
- **Company types** are a preference and an avoid list. A guess about company type is not enough to avoid a firm.
- **Favourite / blocked employers** are names you type. Blocked is a hard stop for the scorer later.
- **Deal breakers** are phrases that should later exclude a job.
- **Weights** must add up to 100. They decide how many points each part of the score can contribute.
            """
        )

    left, right = st.columns(2)
    with left:
        year = st.number_input(
            "Graduation year",
            min_value=2000,
            max_value=2045,
            value=int(current.get("graduation_year") or 2027),
            step=1,
            help="A whole year. The sample uses 2027 because it is fake.",
            key="year_%s" % nonce,
        )
        sectors = st.multiselect(
            "Target sectors",
            SECTORS,
            default=[item for item in current.get("target_sectors", []) if item in SECTORS],
            key="sectors_%s" % nonce,
        )
        levels = st.multiselect(
            "Levels wanted",
            LEVELS,
            default=[item for item in current.get("levels_wanted", []) if item in LEVELS],
            key="levels_%s" % nonce,
        )
        max_years = st.number_input(
            "Maximum years of experience a job may require",
            min_value=0,
            max_value=40,
            value=int(current.get("max_years_experience_required") or 0),
            step=1,
            key="max_years_%s" % nonce,
        )
        remote_ok = st.checkbox(
            "Remote or hybrid is ok",
            value=bool(current.get("remote_ok")),
            key="remote_%s" % nonce,
        )
        min_salary = st.number_input(
            "Minimum yearly salary in pounds (0 means no minimum)",
            min_value=0,
            max_value=500000,
            value=int(current.get("min_annual_salary") or 0),
            step=500,
            key="min_salary_%s" % nonce,
        )
        policy = st.selectbox(
            "If the salary is unknown",
            SALARY_POLICIES,
            index=SALARY_POLICIES.index(current.get("unknown_salary_policy", "include"))
            if current.get("unknown_salary_policy") in SALARY_POLICIES else 0,
            key="policy_%s" % nonce,
        )
        use_estimated = st.checkbox(
            "Use estimated yearly figures (day, hour, week, month conversions)",
            value=bool(current.get("use_estimated_salaries")),
            key="use_est_%s" % nonce,
        )
    with right:
        must_have = st.text_area(
            "Must-have keywords (one per line)",
            value="\n".join(current.get("must_have_keywords") or []),
            height=90,
            key="must_%s" % nonce,
        )
        avoid = st.text_area(
            "Avoid keywords (one per line)",
            value="\n".join(current.get("avoid_keywords") or []),
            height=90,
            key="avoid_%s" % nonce,
        )
        preferred = st.multiselect(
            "Company types preferred",
            COMPANY_TYPES,
            default=[item for item in current.get("company_types_preferred", []) if item in COMPANY_TYPES],
            key="preferred_%s" % nonce,
        )
        avoided_types = st.multiselect(
            "Company types to avoid",
            COMPANY_TYPES,
            default=[item for item in current.get("company_types_avoid", []) if item in COMPANY_TYPES],
            key="avoided_types_%s" % nonce,
        )
        favourites = st.text_area(
            "Favourite employers (one per line)",
            value="\n".join(current.get("favourite_employers") or []),
            height=80,
            key="favourites_%s" % nonce,
        )
        blocked = st.text_area(
            "Blocked employers (one per line)",
            value="\n".join(current.get("blocked_employers") or []),
            height=80,
            key="blocked_%s" % nonce,
        )
        deal_breakers = st.text_area(
            "Deal-breaker phrases (one per line)",
            value="\n".join(current.get("deal_breakers") or []),
            height=80,
            key="deals_%s" % nonce,
        )

    st.subheader("Places")
    st.caption("One place per line, then a comma, then a weight from 0 to 1. Example: London, 1.0")
    location_text = st.text_area(
        "Locations",
        value=_locations_text(current.get("locations")),
        height=100,
        label_visibility="collapsed",
        key="locations_%s" % nonce,
    )
    locations, location_problems = _parse_locations(location_text)
    for problem in location_problems:
        st.warning(problem)

    st.subheader("Score weights")
    st.caption("These six numbers must add up to 100. A zero turns that part of the score off.")
    existing_weights = current.get("weights") or {}
    weight_cols = st.columns(6)
    weights = {}
    for column, key in zip(weight_cols, WEIGHT_KEYS):
        with column:
            weights[key] = int(column.number_input(
                key,
                min_value=0,
                max_value=100,
                value=int(existing_weights.get(key) or 0),
                step=1,
                key="weight_%s_%s" % (key, nonce),
            ))
    weight_total = sum(weights.values())
    if weight_total == 100:
        st.success("Weights add up to 100.")
    else:
        st.error("Weights add up to %s. They must add up to 100 before you can save." % weight_total)

    draft = {
        "version": int(current.get("version") or 1),
        "graduation_year": int(year),
        "target_sectors": list(sectors),
        "must_have_keywords": _lines(must_have),
        "avoid_keywords": _lines(avoid),
        "levels_wanted": list(levels),
        "max_years_experience_required": int(max_years),
        "locations": locations,
        "remote_ok": bool(remote_ok),
        "min_annual_salary": int(min_salary),
        "unknown_salary_policy": policy,
        "use_estimated_salaries": bool(use_estimated),
        "company_types_preferred": list(preferred),
        "company_types_avoid": list(avoided_types),
        "favourite_employers": _lines(favourites),
        "blocked_employers": _lines(blocked),
        "deal_breakers": _lines(deal_breakers),
        "weights": weights,
    }
    problems = validate_profile(draft)
    for problem in problems:
        st.warning(problem)

    st.caption("Scoring hash (changes when a scoring field changes, not when only version changes):")
    st.code(profile_hash(draft))

    can_save = (not problems) and weight_total == 100
    if st.button("Save", disabled=not can_save):
        save_profile(draft, profile_path)
        st.session_state["profile"] = draft
        st.success("Saved to %s" % profile_path)

    st.download_button(
        "Download profile",
        data=json.dumps(draft, indent=2).encode("utf-8"),
        file_name="profile.json",
        mime="application/json",
        disabled=not can_save,
    )

    uploaded = st.file_uploader("Upload profile", type=["json"])
    if uploaded is not None:
        try:
            incoming = json.loads(uploaded.getvalue().decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            st.error("That file is not valid JSON. Nothing was accepted.")
            incoming = None
        if incoming is not None:
            upload_problems = validate_profile(incoming)
            if upload_problems:
                st.error("Upload refused. Fix these and try again:")
                for problem in upload_problems:
                    st.write("- " + problem)
            else:
                fresh_form(
                    "Upload accepted into the form. Press Save if you want it written to profile.json.",
                    incoming,
                )
                st.rerun()


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        _render_page()


if __name__ == "__main__":
    main()
