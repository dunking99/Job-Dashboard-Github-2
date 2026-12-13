"""
=====================================================================
PIECE 4.1  -  CHAPTER 4: Applying and tracking
REQUIREMENT: my stored answers for forms
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python apply_profile.py --demo     |     python apply_profile.py --selftest
Depends on: nothing
=====================================================================
"""

# The page needs Streamlit: pip install streamlit
# The demo and self-test use only the Python standard library.
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path


HERE = Path(__file__).resolve().parent
PROFILE_PATH = HERE / "apply_profile.json"
DEMO_PATH = HERE / "apply_profile_demo.json"
UNKNOWN = "_unknown_"

# These are the only answers stored by this piece. Documents are chosen per job.
GROUPS = {
    "Identity and contact": [
        ("first_name", "First name"),
        ("last_name", "Last name"),
        ("full_name", "Full name"),
        ("preferred_name", "Preferred name"),
        ("email", "Email"),
        ("phone", "Phone"),
        ("phone_country_code", "Phone country code"),
        ("town_city", "Town / city"),
        ("postcode", "Postcode"),
        ("country", "Country"),
        ("linkedin_url", "LinkedIn URL"),
        ("personal_website", "Personal website"),
        ("github_url", "GitHub URL"),
    ],
    "Education": [
        ("university", "University"),
        ("degree", "Degree"),
        ("degree_subject", "Degree subject"),
        ("grade_expected", "Expected grade"),
        ("graduation_month_year", "Graduation month and year"),
        ("a_levels_summary", "A-levels summary"),
        ("ucas_points", "UCAS points"),
    ],
    "Work and availability": [
        ("earliest_start_date", "Earliest start date"),
        ("notice_period", "Notice period"),
        ("willing_to_relocate", "Willing to relocate"),
        ("preferred_locations", "Preferred locations"),
    ],
    "Common answers": [
        ("how_did_you_hear", "How did you hear about this job?"),
        ("current_employer", "Current employer"),
        ("current_job_title", "Current job title"),
    ],
    "Sensitive answers": [
        ("right_to_work_uk", "Right to work in the UK"),
        ("requires_sponsorship", "Requires sponsorship"),
        ("criminal_convictions", "Criminal convictions"),
        ("disability", "Disability"),
        ("gender", "Gender"),
        ("ethnicity", "Ethnicity"),
        ("sexual_orientation", "Sexual orientation"),
        ("religion", "Religion"),
        ("age_or_dob", "Age or date of birth"),
        ("nationality", "Nationality"),
        ("salary_expectation", "Salary expectation"),
    ],
    "Consent and declarations": [
        ("privacy_policy_agreement", "Privacy policy agreement"),
        ("marketing_consent", "Marketing consent"),
        ("terms_and_conditions", "Terms and conditions"),
        ("confirm_above_true", "I confirm the above is true"),
    ],
}
LABELS = {key: label for group in GROUPS.values() for key, label in group}
IDENTITY_KEYS = {key for key, _ in GROUPS["Identity and contact"]}
SENSITIVE_KEYS = {key for key, _ in GROUPS["Sensitive answers"]}
CONSENT_KEYS = {key for key, _ in GROUPS["Consent and declarations"]}
DATE_KEYS = {"earliest_start_date", "graduation_month_year"}
POLICIES = {"auto", "ask", "never"}
SENSITIVE_WARNING = (
    "Setting this to auto means the tool will tick/answer this for you. "
    "You are legally responsible for the answer."
)


def is_known(value):
    """A blank or the explicit unknown marker is not an answer."""
    return isinstance(value, str) and value.strip() not in ("", UNKNOWN)


def is_iso_date(value):
    """Check both the date's shape and whether the date actually exists."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def new_apply_profile(demo=False):
    """Make a complete blank profile, or an obviously fake example."""
    examples = {
        "first_name": "Alex",
        "last_name": "Example",
        "full_name": "Alex Example",
        "email": "alex@example.invalid",
        "university": "Example University",
    } if demo else {}
    answers = []
    for key, label in LABELS.items():
        value = examples.get(key, "" if key in DATE_KEYS else UNKNOWN)
        if key == "how_did_you_hear":
            value = "Job board"
        policy = "auto" if key in IDENTITY_KEYS and is_known(value) else "ask"
        if key in CONSENT_KEYS:
            policy = "never"
        answers.append({
            "key": key, "label": label, "value": value,
            "policy": policy, "note": "",
        })
    return {"answers": answers}


def validate_apply_profile(data):
    """Return plain-English problems; never change the supplied profile."""
    if not isinstance(data, dict) or not isinstance(data.get("answers"), list):
        return ["The profile must be a JSON object with an answers list."]
    if set(data) != {"answers"}:
        return ["The profile can only contain the answers list; no extra data is discarded."]

    problems = []
    seen = set()
    for entry in data["answers"]:
        if not isinstance(entry, dict):
            problems.append("Each answer must be an object.")
            continue
        if set(entry) != {"key", "label", "value", "policy", "note"}:
            problems.append("Each answer must contain only key, label, value, policy and note.")
        key = entry.get("key")
        if not isinstance(key, str) or key not in LABELS:
            problems.append("An answer has an unknown key; documents are chosen per job.")
            continue
        if key in seen:
            problems.append(f"{LABELS[key]} appears more than once.")
            continue
        seen.add(key)
        label = LABELS[key]
        if entry.get("label") != label:
            problems.append(f"{label}: the label does not match the key.")
        value = entry.get("value")
        policy = entry.get("policy")
        if not isinstance(value, str):
            problems.append(f"{label}: the value must be text.")
            continue
        if not isinstance(entry.get("note"), str):
            problems.append(f"{label}: the note must be text.")
        if not isinstance(policy, str) or policy not in POLICIES:
            problems.append(f"{label}: policy must be auto, ask or never.")
        if key in CONSENT_KEYS and policy != "never":
            problems.append(f"{label}: consent and declarations must always be never.")
        if policy == "auto" and not is_known(value):
            problems.append(f"{label}: an automatic answer cannot be empty.")
        if key in DATE_KEYS and not is_known(value) and value != "":
            problems.append(f"{label}: an unknown date must be empty.")
        if key not in DATE_KEYS and not is_known(value) and value != UNKNOWN:
            problems.append(f"{label}: unknown text must be {UNKNOWN}.")

        if not is_known(value):
            continue
        if key == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            problems.append("Email: enter an address in the form name@example.invalid.")
        if key == "phone":
            digits = re.sub(r"\D", "", value)
            if not re.fullmatch(r"\+?[0-9 ()-]+", value) or not 7 <= len(digits) <= 15:
                problems.append("Phone: use 7 to 15 digits, with optional spaces or punctuation.")
        if key == "phone_country_code" and not re.fullmatch(r"\+?[0-9]{1,4}", value):
            problems.append("Phone country code: use 1 to 4 digits, optionally starting with +.")
        if key == "postcode" and not re.fullmatch(
            r"(?:GIR\s*0AA|[A-Z]{1,2}[0-9][A-Z0-9]?\s*[0-9][A-Z]{2})",
            value, flags=re.IGNORECASE,
        ):
            problems.append("Postcode: enter a UK postcode-shaped value, such as ZZ1 1ZZ.")
        if key == "graduation_month_year":
            if not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", value) or value.startswith("0000-"):
                problems.append("Graduation month and year: use YYYY-MM.")
        if key == "earliest_start_date" and not is_iso_date(value):
            problems.append("Earliest start date: use a real date in YYYY-MM-DD form.")
        if key == "age_or_dob" and re.search(r"[0-9]", value):
            age = re.fullmatch(r"[0-9]{1,3}(?:\s*-\s*[0-9]{1,3}|\+)?(?:\s+years?)?", value, re.IGNORECASE)
            if not age and not is_iso_date(value):
                problems.append("Age or date of birth: use an age, an age range, or a real YYYY-MM-DD date.")

    for key in LABELS:
        if key not in seen:
            problems.append(f"{LABELS[key]} is missing from the profile.")
    return problems


def lookup(data, key):
    """Return (value, policy); a missing answer is never assumed to be auto."""
    if isinstance(data, dict) and isinstance(data.get("answers"), list):
        for entry in data["answers"]:
            if isinstance(entry, dict) and entry.get("key") == key:
                value, policy = entry.get("value"), entry.get("policy")
                if isinstance(value, str) and isinstance(policy, str) and policy in POLICIES:
                    if key in CONSENT_KEYS and policy != "never":
                        return (value, "never")
                    return (value, policy)
    return ("" if key in DATE_KEYS else UNKNOWN, "ask")


def load_apply_profile(path=PROFILE_PATH):
    """Read a profile selected by the caller, and reject an invalid file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read profile: {exc}") from exc
    problems = validate_apply_profile(data)
    if problems:
        raise ValueError("Invalid profile: " + " ".join(problems))
    return data


def save_apply_profile(data, path=PROFILE_PATH):
    """Validate, then replace a file next to this script in one atomic step."""
    problems = validate_apply_profile(data)
    if problems:
        raise ValueError("Invalid profile: " + " ".join(problems))
    target = Path(path)
    if not target.is_absolute():
        target = HERE / target
    if target.resolve().parent != HERE:
        raise ValueError("Profiles can only be saved next to apply_profile.py.")
    allowed_name = target.name in {"apply_profile.json", "apply_profile_demo.json"}
    test_name = re.fullmatch(r"\.apply_profile_selftest_[A-Za-z0-9_]+\.json", target.name)
    if not allowed_name and not test_name:
        raise ValueError("This piece only writes its own profile and self-test files.")

    # Write and close a temporary neighbour before replacing the previous file.
    fd, temporary = tempfile.mkstemp(prefix=".apply_profile_", suffix=".tmp", dir=HERE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return target


def run_selftest():
    """Use only fake data; remove the temporary test profile afterwards."""
    blank = new_apply_profile()
    demo = new_apply_profile(demo=True)
    assert not validate_apply_profile(blank), "blank profile must validate"
    assert not validate_apply_profile(demo), "fake example must validate"
    assert lookup(blank, "first_name") == (UNKNOWN, "ask"), "empty identity defaults to ask"
    assert lookup(demo, "first_name") == ("Alex", "auto"), "filled identity defaults to auto"
    assert lookup(demo, "university") == ("Example University", "ask"), "education defaults to ask"
    assert lookup(blank, "how_did_you_hear") == ("Job board", "ask"), "job board is not automatic"
    assert all(lookup(demo, k)[1] == "ask" for k in SENSITIVE_KEYS), "sensitive defaults"
    assert all(lookup(demo, k)[1] == "never" for k in CONSENT_KEYS), "consent defaults"
    assert lookup(demo, "missing_key") == (UNKNOWN, "ask"), "missing keys must ask"
    assert lookup(demo, "cv_path")[1] == "ask", "documents are chosen per job"

    def changed(key, value=None, policy=None):
        result = copy.deepcopy(demo)
        item = next(item for item in result["answers"] if item["key"] == key)
        if value is not None:
            item["value"] = value
        if policy is not None:
            item["policy"] = policy
        return result

    assert validate_apply_profile(changed("privacy_policy_agreement", "Yes", "auto")), "consent cannot be auto"
    assert validate_apply_profile(changed("marketing_consent", "Yes", "ask")), "consent must be never"
    assert validate_apply_profile(changed("email", "not-an-email")), "bad email"
    assert not validate_apply_profile(changed("email", "alex@example.invalid")), "valid email"
    assert validate_apply_profile(changed("phone", "12x45")), "phone must contain digits"
    assert not validate_apply_profile(changed("phone", "+44 7700 900123")), "valid phone shape"
    assert validate_apply_profile(changed("postcode", "not a postcode")), "bad postcode"
    assert not validate_apply_profile(changed("postcode", "ZZ1 1ZZ")), "valid postcode shape"
    assert validate_apply_profile(changed("graduation_month_year", "2027-13")), "bad month"
    assert not validate_apply_profile(changed("graduation_month_year", "2027-06")), "valid month"
    assert validate_apply_profile(changed("earliest_start_date", "2027-02-29")), "bad date"
    assert not validate_apply_profile(changed("earliest_start_date", "2028-02-29")), "leap date"
    assert validate_apply_profile(changed("email", UNKNOWN, "auto")), "auto needs a value"
    assert validate_apply_profile(changed("graduation_month_year", UNKNOWN)), "unknown date is empty"
    assert validate_apply_profile(changed("phone", "   ")), "unknown text uses its marker"
    assert validate_apply_profile(changed("earliest_start_date", "   ")), "unknown dates are empty"
    assert not validate_apply_profile(changed("age_or_dob", "25-34")), "age range"
    assert not validate_apply_profile(changed("age_or_dob", "2000-02-29")), "date of birth"
    assert validate_apply_profile(changed("age_or_dob", "29/02/2000")), "date of birth must be ISO"
    extra = copy.deepcopy(demo)
    extra["unexpected"] = "not discarded"
    assert validate_apply_profile(extra), "unexpected profile data is not silently discarded"
    assert lookup(changed("privacy_policy_agreement", "Yes", "auto"), "privacy_policy_agreement")[1] == "never", "lookup protects consent"

    fd, test_name = tempfile.mkstemp(prefix=".apply_profile_selftest_", suffix=".json", dir=HERE)
    os.close(fd)
    test_path = Path(test_name)
    try:
        save_apply_profile(demo, test_path)
        assert load_apply_profile(test_path) == demo, "saved fake profile must round-trip"
        before = test_path.read_bytes()
        previous_temps = set(HERE.glob(".apply_profile_*.tmp"))
        old_replace = os.replace

        def fail_replace(*_args):
            raise OSError("Simulated replace failure")

        try:
            os.replace = fail_replace
            try:
                save_apply_profile(changed("first_name", "Sam"), test_path)
                raise AssertionError("the simulated failure was not raised")
            except OSError:
                pass
        finally:
            os.replace = old_replace
        assert test_path.read_bytes() == before, "failed replacement must preserve the old file"
        assert set(HERE.glob(".apply_profile_*.tmp")) == previous_temps, "temporary file must be removed"
        try:
            save_apply_profile(demo, HERE.parent / "outside_apply_profile.json")
            raise AssertionError("saving outside the script folder must fail")
        except ValueError:
            pass
        try:
            save_apply_profile(demo, HERE / "merged.sqlite")
            raise AssertionError("saving over another file must fail")
        except ValueError:
            pass
    finally:
        test_path.unlink(missing_ok=True)
    print("SELFTEST PASSED")


def show_page():
    try:
        import streamlit as st
    except ImportError:
        print("The page needs Streamlit. Install it with: pip install streamlit")
        return

    st.info(
        "PIECE 4.1 | CHAPTER 4 | My stored answers for forms\n\n"
        "Stand-alone piece. It is not the app. It does only this one requirement."
    )
    with st.expander("What this piece does / does not do"):
        st.write("Edit answers and decide which ones may be filled automatically.")
        st.write("This piece does not open forms, apply for jobs or submit anything.")
    with st.expander("What auto / ask / never mean"):
        st.write("**Auto:** an exact saved answer may be filled by a later piece.")
        st.write("**Ask:** you must answer or decide yourself. **Never:** do not fill it.")
        st.write("Consent and declarations are always never. Documents are chosen per job.")

    # Widget state is kept locally in this Streamlit session until Save is pressed.
    def put_in_session(profile, source):
        for entry in profile["answers"]:
            key = entry["key"]
            value = entry["value"]
            st.session_state[f"value_{key}"] = "" if value == UNKNOWN else value
            st.session_state[f"policy_{key}"] = entry["policy"]
            st.session_state[f"note_{key}"] = entry["note"]
            default = "auto" if key in IDENTITY_KEYS and is_known(value) else "ask"
            st.session_state[f"manual_{key}"] = entry["policy"] != default
            if key in SENSITIVE_KEYS:
                # Saved automatic choices are visible, but require fresh confirmation.
                st.session_state[f"confirm_{key}"] = False
        st.session_state["profile_source"] = source
        st.session_state["profile_error"] = ""
        st.session_state["profile_initialised"] = True

    def value_changed(key):
        value = st.session_state[f"value_{key}"]
        policy_key = f"policy_{key}"
        if key in SENSITIVE_KEYS:
            # A confirmation for the old answer never covers a changed answer.
            st.session_state[f"confirm_{key}"] = False
            if st.session_state[policy_key] == "auto":
                st.session_state[policy_key] = "ask"
            st.session_state["profile_notice"] = (
                f"{LABELS[key]} changed. Confirm the new answer before choosing auto."
            )
        elif not is_known(value) and st.session_state[policy_key] == "auto":
            st.session_state[policy_key] = "ask"
        elif key in IDENTITY_KEYS and not st.session_state[f"manual_{key}"]:
            st.session_state[policy_key] = "auto" if is_known(value) else "ask"

    def policy_changed(key):
        st.session_state[f"manual_{key}"] = True

    def confirmation_changed(key):
        if not st.session_state[f"confirm_{key}"]:
            if st.session_state[f"policy_{key}"] == "auto":
                st.session_state[f"policy_{key}"] = "ask"

    if not st.session_state.get("profile_initialised"):
        if PROFILE_PATH.exists():
            try:
                put_in_session(load_apply_profile(), "apply_profile.json")
            except ValueError as exc:
                put_in_session(new_apply_profile(demo=True), "fake demo data")
                st.session_state["profile_error"] = str(exc)
        else:
            put_in_session(new_apply_profile(demo=True), "fake demo data")

    st.title("Application answers")
    st.write("Keep the answers you choose to reuse, and decide who answers each field.")
    st.caption("Loading a blank profile, demo or another file replaces unsaved changes in this page, not saved files.")
    if st.button("Start a blank profile"):
        put_in_session(new_apply_profile(), "blank profile")
        st.session_state["profile_notice"] = "Blank profile loaded. The Job board default remains set to ask. No file was written."
    if st.button("Load fake demo data"):
        put_in_session(new_apply_profile(demo=True), "fake demo data")
        st.session_state["profile_notice"] = "Fake demo data loaded. No file was written."

    uploaded = st.file_uploader("Upload a profile JSON file", type=["json"])
    if uploaded is not None:
        raw = uploaded.getvalue()
        signature = hashlib.sha256(raw).hexdigest()
        if signature != st.session_state.get("last_upload"):
            st.session_state["last_upload"] = signature
            try:
                imported = json.loads(raw.decode("utf-8"))
                errors = validate_apply_profile(imported)
                if errors:
                    raise ValueError(" ".join(errors))
                put_in_session(imported, "uploaded profile")
                st.session_state["profile_notice"] = "Profile loaded. No file was written."
            except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
                st.session_state["profile_notice"] = f"Upload not loaded: {exc}"

    st.caption(f"Currently showing: {st.session_state['profile_source']}. Changes are not saved until you press Save.")
    if st.session_state.get("profile_error"):
        st.error("The existing profile could not be opened. It has not been changed. " + st.session_state["profile_error"])
        st.warning("Load a valid profile or explicitly choose the demo before saving.")
    if st.session_state.get("profile_notice"):
        st.info(st.session_state["profile_notice"])
    if st.session_state["profile_source"] == "fake demo data":
        st.caption("Demo data saves only to apply_profile_demo.json. Start a blank profile for your own answers.")

    for group, fields in GROUPS.items():
        if group == "Common answers":
            with st.expander("Documents"):
                st.write("CV: chosen per job. Not stored in this profile.")
                st.write("Cover letter: chosen per job. Not stored in this profile.")
        with st.expander(group, expanded=(group == "Identity and contact")):
            if group == "Sensitive answers":
                st.caption("Each answer starts as ask. Confirm the exact answer before choosing auto.")
            if group == "Consent and declarations":
                st.caption("These are fixed to never and cannot be filled automatically.")
            for key, label in fields:
                st.markdown(f"**{label}**")
                if key in SENSITIVE_KEYS:
                    st.warning(SENSITIVE_WARNING)
                    if st.session_state[f"policy_{key}"] == "auto" and not st.session_state[f"confirm_{key}"]:
                        st.warning("This saved auto answer needs your confirmation before saving or downloading.")
                    st.checkbox(
                        f"I confirm the exact answer for {label} may be filled automatically.",
                        key=f"confirm_{key}", on_change=confirmation_changed, args=(key,),
                    )
                value_col, policy_col = st.columns([3, 1])
                with value_col:
                    help_text = None
                    if key == "graduation_month_year":
                        help_text = "Use YYYY-MM, or leave empty if unknown."
                    elif key == "earliest_start_date":
                        help_text = "Use YYYY-MM-DD, or leave empty if unknown."
                    elif key == "age_or_dob":
                        help_text = "Use an age, an age range, a text-only choice, or a date in YYYY-MM-DD form."
                    st.text_input(
                        f"Answer for {label}", key=f"value_{key}", help=help_text,
                        on_change=value_changed, args=(key,),
                    )
                with policy_col:
                    if key in CONSENT_KEYS:
                        options = ["never"]
                    elif (key in SENSITIVE_KEYS and not st.session_state[f"confirm_{key}"]
                          and st.session_state[f"policy_{key}"] != "auto"):
                        options = ["ask", "never"]
                    else:
                        options = ["auto", "ask", "never"]
                    st.selectbox(
                        f"Policy for {label}", options, key=f"policy_{key}",
                        disabled=(key in CONSENT_KEYS), on_change=policy_changed, args=(key,),
                    )
                st.text_input(f"Note for {label} (optional)", key=f"note_{key}")
                st.divider()

    draft = {"answers": []}
    for key, label in LABELS.items():
        value = st.session_state[f"value_{key}"]
        if not value.strip():
            value = "" if key in DATE_KEYS else UNKNOWN
        draft["answers"].append({
            "key": key, "label": label, "value": value,
            "policy": st.session_state[f"policy_{key}"],
            "note": st.session_state[f"note_{key}"],
        })
    errors = validate_apply_profile(draft)
    for key in SENSITIVE_KEYS:
        if st.session_state[f"policy_{key}"] == "auto" and not st.session_state[f"confirm_{key}"]:
            errors.append(f"{LABELS[key]}: confirm this exact automatic answer before saving.")
    if errors:
        st.error("Please correct these fields before saving or downloading:")
        for error in errors:
            st.write(f"- {error}")
    can_write = not errors and not st.session_state.get("profile_error")
    save_path = DEMO_PATH if st.session_state["profile_source"] == "fake demo data" else PROFILE_PATH
    if st.button(f"Save {save_path.name} next to this script", disabled=not can_write):
        try:
            save_apply_profile(draft, save_path)
            st.success(f"Saved {save_path.name} next to this script. No form was filled or submitted.")
        except (OSError, ValueError) as exc:
            st.error(f"Profile was not saved: {exc}")
    st.download_button(
        "Download profile JSON", data=json.dumps(draft, ensure_ascii=False, indent=2) + "\n",
        file_name=save_path.name, mime="application/json", disabled=not can_write,
        width="stretch",
    )
    st.caption("The Save button writes next to this script. Your browser chooses the download location.")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        try:
            run_selftest()
        except Exception as exc:
            print(f"SELFTEST FAILED: {exc}")
            sys.exit(1)
    elif "--demo" in sys.argv:
        try:
            print("PIECE 4.1 | CHAPTER 4 | My stored answers for forms")
            if DEMO_PATH.exists():
                print(f"Demo file already exists and was not changed: {DEMO_PATH}")
                print("Move or delete that demo file to create a fresh fake example.")
            else:
                path = save_apply_profile(new_apply_profile(demo=True), DEMO_PATH)
                print(f"Created fake demo profile: {path}")
                print("Sensitive answers: ask. Consent: never. No form was filled or submitted.")
        except (OSError, ValueError) as exc:
            print(f"Demo could not be created: {exc}")
            sys.exit(1)
    else:
        show_page()