\"\"\"
=====================================================================
PIECE 4.1  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: My stored answers for forms
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python apply_profile.py --demo     |     python apply_profile.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Plain-English note: this file stores Alex's form answers. It does not
# fill a form, open a browser, or submit anything. It is one small piece.
# No real personal data is in this file. Demo data is obviously fake.

import argparse
import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
REAL_FILE = BASE / 'apply_profile.json'
DEMO_FILE = BASE / 'apply_profile_demo.json'
UNKNOWN = '_unknown_'

IDENTITY = ['first_name', 'last_name', 'full_name', 'preferred_name', 'email',
            'phone', 'phone_country_code', 'town_city', 'postcode', 'country',
            'linkedin_url', 'personal_website', 'github_url']
EDUCATION = ['university', 'degree', 'degree_subject', 'grade_expected',
             'graduation_month_year', 'a_levels_summary', 'ucas_points']
WORK = ['earliest_start_date', 'notice_period', 'willing_to_relocate', 'preferred_locations']
DOCUMENTS = ['cv_path', 'cover_letter_path']
COMMON = ['how_did_you_hear', 'current_employer', 'current_job_title']
SENSITIVE = ['right_to_work_uk', 'requires_sponsorship', 'criminal_convictions',
             'disability', 'gender', 'ethnicity', 'sexual_orientation', 'religion',
             'age_or_dob', 'nationality', 'salary_expectation']
CONSENT = ['privacy_policy_agreement', 'marketing_consent',
           'terms_and_conditions', 'confirm_information_true']

GROUPS = [
    ('Identity and contact', IDENTITY),
    ('Education', EDUCATION),
    ('Work and availability', WORK),
    ('Documents (chosen per job)', DOCUMENTS),
    ('Common answers', COMMON),
    ('Sensitive answers', SENSITIVE),
    ('Consent (never automatic)', CONSENT),
]
ALL_KEYS = IDENTITY + EDUCATION + WORK + DOCUMENTS + COMMON + SENSITIVE + CONSENT


def make_defaults():
    # Unknown text is always the literal string _unknown_. Dates are ''.
    d = {}
    for key in ALL_KEYS:
        label = key.replace('_', ' ').title()
        if key in CONSENT:
            policy = 'never'
            note = 'Consent is never filled automatically.'
        elif key in DOCUMENTS:
            policy = 'ask'
            note = 'Chosen per job; not stored as a general answer.'
        elif key in SENSITIVE:
            policy = 'ask'
            note = 'Sensitive answer: ask Alex by default.'
        elif key in IDENTITY:
            policy = 'ask'
            note = 'Auto only when a value is filled in.'
        else:
            policy = 'ask'
            note = ''
        value = UNKNOWN
        if key == 'how_did_you_hear':
            value = 'Job board'
        d[key] = {'key': key, 'label': label, 'value': value,
                  'policy': policy, 'note': note}
    return d


def load_apply_profile(path=None):
    # Reads only a file next to this script. If missing, returns defaults.
    path = Path(path).resolve() if path else REAL_FILE
    if path.parent != BASE:
        raise ValueError('Profile files must sit next to this script.')
    if not path.exists():
        return make_defaults()
    raw = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(raw, dict):
        raise ValueError('Profile file must contain a JSON object.')
    d = make_defaults()
    for key in ALL_KEYS:
        if key in raw and isinstance(raw[key], dict):
            item = raw[key]
            d[key] = {
                'key': key,
                'label': str(item.get('label', key.replace('_', ' ').title())),
                'value': str(item.get('value', UNKNOWN)),
                'policy': str(item.get('policy', 'ask')),
                'note': str(item.get('note', '')),
            }
    return d


def validate_apply_profile(d):
    # Returns plain-English problems. It never changes the data.
    problems = []
    if 'password' in d or 'one_time_code' in d:
        problems.append('Passwords and one-time codes must never be stored.')
    for key in ALL_KEYS:
        if key not in d:
            problems.append('Missing key: ' + key)
            continue
        item = d[key]
        if not isinstance(item, dict):
            problems.append('Bad shape for ' + key)
            continue
        if item.get('policy') not in ('auto', 'ask', 'never'):
            problems.append('Bad policy for ' + key)
        if set(item.keys()) != {'key', 'label', 'value', 'policy', 'note'}:
            problems.append('Entry must have exactly five fields: ' + key)
        if item.get('key') != key:
            problems.append('Entry key does not match: ' + key)
    for key in CONSENT:
        if d.get(key, {}).get('policy') != 'never':
            problems.append('Consent key cannot be auto or ask: ' + key)
    for key in SENSITIVE:
        item = d.get(key, {})
        if item.get('policy') == 'auto' and 'confirmed' not in item.get('note', '').lower():
            problems.append('Sensitive auto needs a recorded confirmation: ' + key)
    email = d.get('email', {}).get('value', UNKNOWN)
    if email not in ('', UNKNOWN):
        if '@' not in email or '.' not in email.split('@')[-1]:
            problems.append('Email does not look like an email address.')
    phone = d.get('phone', {}).get('value', UNKNOWN)
    if phone not in ('', UNKNOWN) and sum(ch.isdigit() for ch in phone) < 7:
        problems.append('Phone does not contain enough digits.')
    code = d.get('phone_country_code', {}).get('value', UNKNOWN)
    if code not in ('', UNKNOWN) and not all(ch.isdigit() or ch == '+' for ch in code):
        problems.append('Phone country code should be digits, optionally with +.')
    postcode = d.get('postcode', {}).get('value', UNKNOWN)
    if postcode not in ('', UNKNOWN):
        compact = postcode.replace(' ', '').upper()
        if not (5 <= len(compact) <= 8 and all(ch.isalnum() for ch in compact)):
            problems.append('Postcode shape could not be checked.')
    month = d.get('graduation_month_year', {}).get('value', '')
    if month not in ('', UNKNOWN):
        parts = month.split('/')
        if not (len(parts) == 2 and len(parts[0]) == 2 and parts[0].isdigit()
                and len(parts[1]) == 4 and parts[1].isdigit()):
            problems.append('Graduation month/year must be MM/YYYY or empty.')
    return problems


def save_apply_profile(d, path=None):
    # Atomic save: write a temporary file, then replace the target.
    # The target must be next to this script, never anywhere else.
    path = Path(path).resolve() if path else REAL_FILE
    if path.parent != BASE:
        raise ValueError('Profile files must sit next to this script.')
    problems = validate_apply_profile(d)
    if problems:
        raise ValueError('Refusing to save invalid profile: ' + '; '.join(problems))
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)
    return path


def lookup(d, key):
    # A missing key is unknown and must be asked, never guessed.
    if key not in d:
        return (UNKNOWN, 'ask')
    return (d[key].get('value', UNKNOWN), d[key].get('policy', 'ask'))


def make_demo_profile():
    d = make_defaults()
    fake = {
        'first_name': ('Alex', 'auto', ''),
        'last_name': ('Example', 'auto', ''),
        'full_name': ('Alex Example', 'auto', ''),
        'email': ('alex@example.invalid', 'auto', ''),
        'phone': ('+44 7700 900123', 'auto', ''),
        'phone_country_code': ('+44', 'auto', ''),
        'town_city': ('Example Town', 'auto', ''),
        'postcode': ('XX1 1XX', 'auto', ''),
        'country': ('United Kingdom', 'auto', ''),
        'university': ('Example University', 'ask', ''),
    }
    for key, (value, policy, note) in fake.items():
        d[key]['value'] = value
        d[key]['policy'] = policy
        d[key]['note'] = note
    return d


def run_page():
    # Streamlit is imported here so --demo and --selftest need no Streamlit.
    import streamlit as st
    st.warning('PIECE 4.1 | CHAPTER 4 | My stored answers for forms. Stand-alone piece. It is not the app. It does only this one requirement.')
    with st.expander('What this piece does / does not do'):
        st.write('Stores form-filling answers, each marked auto, ask or never.')
        st.write('Shows identity, education, work, common, sensitive and consent groups.')
        st.write('Does not open a browser, fill a form, ask for a password, or submit anything.')
    with st.expander('What auto / ask / never mean'):
        st.write('auto: this exact stored answer may be typed into a matching field.')
        st.write('ask: leave the field empty and show it to Alex.')
        st.write('never: the tool must not fill this field at all.')
    d = load_apply_profile()
    for group_name, keys in GROUPS:
        st.subheader(group_name)
        for key in keys:
            item = d[key]
            if key in DOCUMENTS:
                st.text_input(item['label'] + ' (chosen per job)', value='', disabled=True, key='doc_' + key)
                continue
            new_value = st.text_input(item['label'], value=item['value'], key='val_' + key)
            if key in CONSENT:
                st.selectbox('Policy for ' + item['label'], ['never'], disabled=True, key='pol_' + key)
                policy = 'never'
            else:
                policy = st.selectbox('Policy for ' + item['label'], ['auto', 'ask', 'never'],
                                      index=['auto', 'ask', 'never'].index(item['policy']),
                                      key='pol_' + key)
            note = item['note']
            if key in SENSITIVE:
                st.warning('Setting this to auto means the tool will tick/answer this for you. You are legally responsible for the answer.')
                confirmed = st.checkbox('I explicitly confirm auto for ' + item['label'],
                                        value='confirmed' in note.lower(), key='conf_' + key)
                if policy == 'auto' and not confirmed:
                    policy = 'ask'
                    st.caption('Auto needs this confirmation; kept as ask.')
                if confirmed:
                    note = 'confirmed auto in page'
            item.update({'value': new_value, 'policy': policy, 'note': note})
    st.subheader('Save, download or upload')
    problems = validate_apply_profile(d)
    for p in problems:
        st.error(p)
    if st.button('Save apply_profile.json', width='stretch'):
        if problems:
            st.error('Not saved: fix the problems above.')
        else:
            save_apply_profile(d)
            st.success('Saved next to this script: apply_profile.json')
    st.download_button('Download profile JSON', json.dumps(d, indent=2),
                       file_name='apply_profile.json', width='stretch')
    uploaded = st.file_uploader('Upload profile JSON', type=['json'])
    if uploaded is not None:
        incoming = json.loads(uploaded.getvalue().decode('utf-8'))
        test = make_defaults()
        for key in ALL_KEYS:
            if key in incoming and isinstance(incoming[key], dict):
                test[key] = incoming[key]
        bad = validate_apply_profile(test)
        if bad:
            st.error('Upload not saved: ' + '; '.join(bad))
        else:
            save_apply_profile(test)
            st.success('Uploaded profile saved next to this script.')


def demo():
    d = make_demo_profile()
    path = save_apply_profile(d, DEMO_FILE)
    print('PIECE 4.1 | CHAPTER 4 | My stored answers for forms')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Wrote fake profile next to script:', path.name)
    print('Entries:', len(d), '| auto:', sum(1 for x in d.values() if x['policy'] == 'auto'))
    print('Sensitive default:', d['right_to_work_uk']['policy'], d['right_to_work_uk']['value'])
    print('Consent default:', d['privacy_policy_agreement']['policy'])
    print('Validation problems:', validate_apply_profile(d))
    print('Lookup example:', lookup(d, 'email'))
    print('Missing key lookup:', lookup(d, 'not_a_real_key'))


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    d = make_defaults()
    check(validate_apply_profile(d) == [], 'defaults should validate')
    check(len(d) == len(ALL_KEYS), 'all keys present')
    check(all(k in d for k in IDENTITY), 'identity keys present')
    check(all(k in d for k in EDUCATION), 'education keys present')
    check(all(k in d for k in WORK), 'work keys present')
    check(all(d[k]['policy'] == 'ask' for k in SENSITIVE), 'sensitive default ask')
    check(all(d[k]['policy'] == 'never' for k in CONSENT), 'consent default never')
    check(d['how_did_you_hear']['value'] == 'Job board', 'common answer stored')
    check('password' not in d, 'no password field')
    check(lookup(d, 'missing_key') == (UNKNOWN, 'ask'), 'missing key returns unknown/ask')
    bad = make_defaults()
    bad['privacy_policy_agreement']['policy'] = 'auto'
    check(any('Consent' in p for p in validate_apply_profile(bad)), 'consent cannot be auto')
    bad = make_defaults()
    bad['right_to_work_uk']['policy'] = 'auto'
    check(any('confirmation' in p for p in validate_apply_profile(bad)), 'sensitive auto needs confirmation')
    bad = make_defaults()
    bad['email']['value'] = 'not-an-email'
    check(any('Email' in p for p in validate_apply_profile(bad)), 'bad email caught')
    bad = make_defaults()
    bad['phone']['value'] = '123'
    check(any('Phone' in p for p in validate_apply_profile(bad)), 'bad phone caught')
    bad = make_defaults()
    bad['postcode']['value'] = '!'
    check(any('Postcode' in p for p in validate_apply_profile(bad)), 'bad postcode caught')
    bad = make_defaults()
    bad['graduation_month_year']['value'] = 'June 2026'
    check(any('Graduation' in p for p in validate_apply_profile(bad)), 'bad month-year caught')
    test_file = BASE / 'apply_profile_selftest.json'
    if test_file.exists():
        test_file.unlink()
    saved = save_apply_profile(make_demo_profile(), test_file)
    check(saved.exists(), 'atomic save wrote file')
    check(not Path(str(saved) + '.tmp').exists(), 'temporary file removed')
    check(load_apply_profile(saved)['email']['value'] == 'alex@example.invalid', 'save/load round trip')
    try:
        save_apply_profile(d, BASE.parent / 'not_allowed.json')
        check(False, 'outside path should be refused')
    except ValueError:
        check(True, 'outside path refused')
    test_file.unlink(missing_ok=True)
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.1 stand-alone apply profile')
    ap.add_argument('--demo', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.demo:
        demo()
    elif args.selftest:
        try:
            selftest()
        except AssertionError as exc:
            print('SELFTEST FAILED:', exc)
            raise
    else:
        try:
            import streamlit  # noqa: F401
        except ImportError:
            print('Run this page with: streamlit run apply_profile.py')
            print('Or try: python apply_profile.py --demo')
        else:
            run_page()


if __name__ == '__main__':
    main()

# Assumptions:
# - Unknown text is _unknown_; unknown dates are empty strings.
# - Sensitive auto requires the word 'confirmed' in the entry note.
# - Consent is fixed to never and is never available as auto.
# - The only writable location is the folder next to this script.
