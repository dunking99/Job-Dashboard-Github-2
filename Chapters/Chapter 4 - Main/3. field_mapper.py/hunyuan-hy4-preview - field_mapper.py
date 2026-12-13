\"\"\"
=====================================================================
PIECE 4.3  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Match form fields to my profile, only when sure
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python field_mapper.py --demo     |     python field_mapper.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Pure mapping: no browser, no network, no submit, no other piece.
# Small helpers are duplicated here on purpose so this file runs alone.

import argparse
import json
from pathlib import Path

UNKNOWN = '_unknown_'

# Synonym table for every key in piece 4.1. Matching is boring and literal.
SYNONYMS = {
    'first_name': ['first name', 'given name', 'forename'],
    'last_name': ['last name', 'family name', 'surname'],
    'full_name': ['full name', 'fullname', 'your name', 'complete name', 'legal name'],
    'preferred_name': ['preferred name', 'known as'],
    'email': ['email', 'e mail', 'email address', 'e mail address'],
    'phone': ['phone', 'mobile', 'telephone', 'contact number', 'phone number'],
    'phone_country_code': ['country code', 'dialling code', 'dialing code'],
    'town_city': ['town', 'city', 'town city', 'town or city'],
    'postcode': ['postcode', 'post code', 'zip code'],
    'country': ['country', 'country of residence'],
    'linkedin_url': ['linkedin', 'linkedin profile', 'linkedin url'],
    'personal_website': ['personal website', 'website', 'portfolio url'],
    'github_url': ['github', 'github profile', 'github url'],
    'university': ['university', 'college', 'institution'],
    'degree': ['degree', 'qualification'],
    'degree_subject': ['degree subject', 'subject studied', 'course'],
    'grade_expected': ['expected grade', 'grade expected', 'degree grade'],
    'graduation_month_year': ['graduation month year', 'graduation date', 'month year of graduation'],
    'a_levels_summary': ['a levels', 'a level summary', 'qualifications summary'],
    'ucas_points': ['ucas points', 'ucas tariff'],
    'earliest_start_date': ['earliest start date', 'available from', 'start date'],
    'notice_period': ['notice period', 'notice'],
    'willing_to_relocate': ['willing to relocate', 'relocate', 'relocation'],
    'preferred_locations': ['preferred locations', 'preferred location', 'location preferences'],
    'cv_path': ['cv', 'resume', 'curriculum vitae', 'upload cv'],
    'cover_letter_path': ['cover letter', 'covering letter', 'upload cover letter'],
    'how_did_you_hear': ['how did you hear', 'source of application', 'where did you hear'],
    'current_employer': ['current employer', 'employer name', 'present employer'],
    'current_job_title': ['current job title', 'job title', 'current role'],
    'right_to_work_uk': ['right to work uk', 'right to work', 'work authorisation'],
    'requires_sponsorship': ['require sponsorship', 'requires sponsorship', 'visa sponsorship'],
    'criminal_convictions': ['criminal convictions', 'criminal record'],
    'disability': ['disability', 'health condition'],
    'gender': ['gender'],
    'ethnicity': ['ethnicity', 'ethnic origin'],
    'sexual_orientation': ['sexual orientation'],
    'religion': ['religion', 'religious belief'],
    'age_or_dob': ['date of birth', 'dob', 'age'],
    'nationality': ['nationality'],
    'salary_expectation': ['salary expectation', 'expected salary', 'desired salary'],
    'privacy_policy_agreement': ['privacy policy', 'data privacy agreement'],
    'marketing_consent': ['marketing consent', 'receive updates'],
    'terms_and_conditions': ['terms and conditions', 'terms of service'],
    'confirm_information_true': ['i confirm', 'i declare', 'declaration'],
}
AUTOCOMPLETE = {
    'given-name': 'first_name', 'family-name': 'last_name', 'email': 'email',
    'tel': 'phone', 'postal-code': 'postcode', 'country-name': 'country',
    'address-level2': 'town_city', 'bday': 'age_or_dob',
}
SENSITIVE_KEYS = ['right_to_work_uk', 'requires_sponsorship', 'criminal_convictions',
                  'disability', 'gender', 'ethnicity', 'sexual_orientation', 'religion',
                  'age_or_dob', 'nationality', 'salary_expectation']
CONSENT_KEYS = ['privacy_policy_agreement', 'marketing_consent',
                'terms_and_conditions', 'confirm_information_true']
CONSENT_WORDS = ['privacy', 'consent', 'terms', 'i agree', 'i confirm', 'i declare', 'declaration']
QUESTION_WORDS = ['why', 'how', 'what', 'tell us', 'describe', 'please explain']
NEGATIVE_FOR = {
    'full_name': ['referral', 'referee', 'manager'],
    'first_name': ['referral', 'referee', 'manager'],
    'last_name': ['referral', 'referee', 'manager'],
    'phone': ['employer', 'emergency', 'manager'],
    'email': ['employer', 'manager'],
    'linkedin_url': ['employer', 'manager'],
}
EQUIVALENTS = {
    'y': 'yes', 'yes': 'yes', 'true': 'yes',
    'n': 'no', 'no': 'no', 'false': 'no',
    'uk': 'uk', 'united kingdom': 'uk', 'great britain': 'uk', 'gb': 'uk',
}


def norm(text):
    return ' '.join(''.join(ch if ch.isalnum() else ' ' for ch in str(text or '').lower()).split())


def norm_option(text):
    n = norm(text)
    return EQUIVALENTS.get(n, n)


def get_profile(profile, key):
    # Accepts either piece-4.1-style entries or simple (value, policy) pairs.
    if key not in profile:
        return (UNKNOWN, 'ask')
    item = profile[key]
    if isinstance(item, dict):
        return (item.get('value', UNKNOWN), item.get('policy', 'ask'))
    if isinstance(item, (tuple, list)) and len(item) == 2:
        return (item[0], item[1])
    return (UNKNOWN, 'ask')


def is_question(label):
    text = str(label or '').lower().strip()
    return text.endswith('?') or any(text.startswith(w) for w in QUESTION_WORDS)


def score_field(field):
    label = norm(field.get('label', ''))
    group = norm(field.get('group_label', ''))
    weak = norm(' '.join([field.get('name', ''), field.get('id', ''),
                          field.get('autocomplete', ''), field.get('placeholder', '')]))
    autocomplete = str(field.get('autocomplete') or '').lower().strip()
    if autocomplete in AUTOCOMPLETE:
        return (AUTOCOMPLETE[autocomplete], 0.95, 'strong autocomplete signal')
    best = []
    for key, phrases in SYNONYMS.items():
        for phrase in phrases:
            p = norm(phrase)
            if label and label == p:
                best.append((key, 0.95, 'exact synonym match on label'))
            elif label and p in label:
                best.append((key, 0.85, 'synonym inside longer label'))
            elif p in weak:
                best.append((key, 0.7, 'weak name/id/placeholder signal only'))
    if not best:
        return (None, 0.0, 'no sure match')
    best.sort(key=lambda x: -x[1])
    if len(best) > 1 and best[0][1] == best[1][1] and best[0][0] != best[1][0]:
        return (None, 0.5, 'two keys equally plausible: ' + best[0][0] + ' / ' + best[1][0])
    key, confidence, reason = best[0]
    if key in NEGATIVE_FOR and any(word in label or word in group for word in NEGATIVE_FOR[key]):
        return (None, 0.5, 'negative words in label; could not tell safely')
    return (key, confidence, reason)


def has_first_and_last(fields):
    first = any(norm(f.get('label', '')) in ['first name', 'given name', 'forename'] for f in fields)
    last = any(norm(f.get('label', '')) in ['last name', 'family name', 'surname'] for f in fields)
    return first and last


def option_matches(value, options):
    target = norm_option(value)
    return [o for o in options if norm_option(o) == target]


def plan_item(field, profile_key=None, value='', confidence=0.0, action='ask', reason='', date_format=''):
    return {'field': field, 'profile_key': profile_key, 'value': value,
            'confidence': confidence, 'action': action, 'reason': reason,
            'date_format': date_format}


def map_fields(fields, profile, min_confidence=0.85):
    # Returns a plan and a summary. It never fills anything itself.
    plan = []
    suppress_full_name = has_first_and_last(fields)
    for field in fields:
        typ = field.get('type', 'text')
        label = field.get('label', UNKNOWN)
        if typ in ('password', 'otp'):
            plan.append(plan_item(field, action='skip', reason='never filled: password or one-time code'))
            continue
        if typ == 'hidden':
            plan.append(plan_item(field, action='skip', reason='hidden field'))
            continue
        if typ in ('radio', 'checkbox') and any(w in str(label).lower() for w in CONSENT_WORDS):
            plan.append(plan_item(field, action='ask', reason='consent or declaration: Alex decides'))
            continue
        if typ == 'textarea' and is_question(label):
            plan.append(plan_item(field, action='ask', reason='free text question: belongs to answer drafts'))
            continue
        if typ == 'file':
            low = norm(label)
            if any(x in low for x in ['cv', 'resume', 'curriculum vitae']):
                key = 'cv_path'
            elif 'cover letter' in low or 'covering letter' in low:
                key = 'cover_letter_path'
            else:
                plan.append(plan_item(field, action='ask', reason='file type not mapped: Alex chooses'))
                continue
            value, policy = get_profile(profile, key)
            if value in ('', UNKNOWN) or policy != 'auto':
                plan.append(plan_item(field, key, '', 0.95, 'ask', 'no usable file path or policy is not auto'))
            else:
                plan.append(plan_item(field, key, value, 0.95, 'fill', 'file path stored and policy auto'))
            continue
        key, confidence, reason = score_field(field)
        if suppress_full_name and key == 'full_name':
            plan.append(plan_item(field, key, '', confidence, 'skip', 'form has both first and last name; never use full_name'))
            continue
        if key in CONSENT_KEYS:
            plan.append(plan_item(field, key, '', confidence, 'ask', 'consent key: never automatic'))
            continue
        value, policy = get_profile(profile, key)
        if key is None:
            plan.append(plan_item(field, None, '', confidence, 'ask', reason))
            continue
        if key in SENSITIVE_KEYS and policy != 'auto':
            plan.append(plan_item(field, key, '', confidence, 'ask', 'sensitive answer not marked auto'))
            continue
        if confidence < min_confidence:
            plan.append(plan_item(field, key, '', confidence, 'ask', reason + '; below minimum confidence'))
            continue
        if value in ('', UNKNOWN):
            plan.append(plan_item(field, key, '', confidence, 'ask', 'stored value is empty or unknown'))
            continue
        if policy != 'auto':
            plan.append(plan_item(field, key, '', confidence, 'ask', 'policy is ' + policy))
            continue
        date_format = ''
        if typ == 'date' or 'date' in norm(label) or 'dd' in norm(field.get('placeholder', '')).lower():
            date_format = field.get('placeholder') or ('YYYY-MM-DD' if typ == 'date' else '')
            if not date_format:
                plan.append(plan_item(field, key, '', confidence, 'ask', 'date format could not be told'))
                continue
        if typ in ('select', 'radio', 'checkbox'):
            matches = option_matches(value, field.get('options', []))
            if len(matches) != 1:
                plan.append(plan_item(field, key, '', confidence, 'ask',
                                      'zero or several exact option matches: ' + ', '.join(field.get('options', []))))
                continue
            value = matches[0]
        plan.append(plan_item(field, key, value, confidence, 'fill', reason, date_format))
    counts = {a: sum(1 for p in plan if p['action'] == a) for a in ('fill', 'ask', 'skip')}
    required_unfilled = [p['field'].get('label', UNKNOWN) for p in plan
                         if p['field'].get('required') and p['action'] != 'fill']
    return {'plan': plan, 'summary': {'counts': counts, 'required_unfilled': required_unfilled}}


def field(label, typ='text', name='', id='', autocomplete='', placeholder='', options=None, required=False, group_label=''):
    return {'id': id, 'name': name or id, 'type': typ, 'label': label,
            'placeholder': placeholder, 'aria_label': '', 'required': required,
            'options': options or [], 'group_label': group_label,
            'section': UNKNOWN, 'autocomplete': autocomplete, 'position': 0}


def demo():
    print('PIECE 4.3 | CHAPTER 4 | Match form fields to my profile, only when sure')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    profile = {
        'first_name': ('Alex', 'auto'), 'last_name': ('Example', 'auto'),
        'full_name': ('Alex Example', 'auto'), 'email': ('alex@example.invalid', 'auto'),
        'phone': ('+44 7700 900123', 'auto'), 'country': ('United Kingdom', 'auto'),
        'cv_path': ('C:/fake/cv_demo.txt', 'auto'),
        'right_to_work_uk': (UNKNOWN, 'ask'),
        'privacy_policy_agreement': (UNKNOWN, 'never'),
    }
    fields = [
        field('First name', name='first_name'),
        field('Email address', typ='email', name='email', autocomplete='email'),
        field('Mobile', typ='tel', name='mobile'),
        field('Country', typ='select', name='country', options=['United Kingdom', 'Other']),
        field('Right to work UK', typ='select', name='rtw', options=['Yes', 'No']),
        field('I agree to the privacy policy', typ='checkbox', name='privacy'),
        field('Upload CV', typ='file', name='cv'),
        field('Why do you want this role?', typ='textarea', name='why'),
        field('Password', typ='password', name='pwd'),
    ]
    result = map_fields(fields, profile)
    print('Counts:', result['summary']['counts'])
    print('Required still unfilled:', result['summary']['required_unfilled'])
    for p in result['plan']:
        print(p['field']['label'], '|', p['action'], '|', p['profile_key'], '|', p['reason'])


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    profile = {
        'first_name': ('Alex', 'auto'), 'last_name': ('Example', 'auto'),
        'full_name': ('Alex Example', 'auto'), 'email': ('alex@example.invalid', 'auto'),
        'phone': ('+44 7700 900123', 'auto'), 'country': ('United Kingdom', 'auto'),
        'right_to_work_uk': ('Yes', 'auto'), 'gender': (UNKNOWN, 'ask'),
        'cv_path': ('C:/fake/cv.txt', 'auto'),
        'cover_letter_path': ('C:/fake/letter.txt', 'auto'),
        'privacy_policy_agreement': ('Yes', 'auto'),
        'graduation_month_year': ('06/2026', 'auto'),
    }
    r = map_fields([field('First name')], profile)
    check(r['plan'][0]['action'] == 'fill', 'exact label fills')
    check(r['plan'][0]['profile_key'] == 'first_name', 'exact label key')
    check(r['plan'][0]['confidence'] == 0.95, 'exact label confidence')
    r = map_fields([field('Please enter your email address')], profile)
    check(r['plan'][0]['action'] == 'fill', 'synonym inside longer label fills')
    check(r['plan'][0]['confidence'] == 0.85, 'inside-label confidence')
    r = map_fields([field(UNKNOWN, name='email_addr')], profile)
    check(r['plan'][0]['action'] == 'ask', 'weak signal asks')
    check(r['plan'][0]['confidence'] == 0.7, 'weak signal confidence')
    r = map_fields([field(UNKNOWN, autocomplete='given-name')], profile)
    check(r['plan'][0]['action'] == 'fill', 'autocomplete strong fills')
    check(r['plan'][0]['confidence'] == 0.95, 'autocomplete strong confidence')
    r = map_fields([field('Referral name')], profile)
    check(r['plan'][0]['profile_key'] != 'full_name', 'false positive: referral name not full_name')
    check(r['plan'][0]['action'] == 'ask', 'false positive asks')
    r = map_fields([field("Current employer's phone")], profile)
    check(r['plan'][0]['profile_key'] != 'phone', 'false positive: employer phone not phone')
    check(r['plan'][0]['action'] == 'ask', 'false positive employer phone asks')
    r = map_fields([field('Full name'), field('First name'), field('Last name')], profile)
    full = r['plan'][0]
    check(full['action'] == 'skip', 'full_name suppressed when first and last exist')
    r = map_fields([field('Full name')], profile)
    check(r['plan'][0]['action'] == 'fill', 'full_name alone can fill')
    check(option_matches('Y', ['Yes', 'No']) == ['Yes'], 'Y matches Yes exactly')
    check(option_matches('Maybe', ['Yes', 'No']) == [], 'zero option matches')
    check(len(option_matches('United Kingdom', ['UK', 'United Kingdom', 'Great Britain'])) == 3, 'several option matches')
    r = map_fields([field('Country', typ='select', options=['UK', 'Other'])], profile)
    check(r['plan'][0]['action'] == 'fill', 'one equivalent option fills')
    check(r['plan'][0]['value'] == 'UK', 'exact option text chosen, not nearest')
    r = map_fields([field('Country', typ='select', options=['UK', 'United Kingdom'])], profile)
    check(r['plan'][0]['action'] == 'ask', 'several equivalent options ask')
    r = map_fields([field('Country', typ='select', options=['England', 'Other'])], profile)
    check(r['plan'][0]['action'] == 'ask', 'zero options asks')
    r = map_fields([field('Gender', typ='select', options=['Yes', 'No'])], {'gender': (UNKNOWN, 'ask')})
    check(r['plan'][0]['action'] == 'ask', 'sensitive ask policy asks')
    r = map_fields([field('Right to work UK', typ='select', options=['Yes', 'No'])], profile)
    check(r['plan'][0]['action'] == 'fill', 'sensitive auto policy can fill')
    r = map_fields([field('I agree to the privacy policy', typ='checkbox')], profile)
    check(r['plan'][0]['action'] == 'ask', 'consent checkbox always asks')
    r = map_fields([field('Why do you want this role?', typ='textarea')], profile)
    check(r['plan'][0]['action'] == 'ask', 'free text question always asks')
    r = map_fields([field('Password', typ='password')], profile)
    check(r['plan'][0]['action'] == 'skip', 'password skipped')
    r = map_fields([field('One-time code', typ='otp')], profile)
    check(r['plan'][0]['action'] == 'skip', 'otp skipped')
    r = map_fields([field('Upload CV', typ='file')], profile)
    check(r['plan'][0]['action'] == 'fill', 'CV file fills with stored path')
    r = map_fields([field('Upload transcript', typ='file')], profile)
    check(r['plan'][0]['action'] == 'ask', 'other file input asks')
    r = map_fields([field('Upload CV', typ='file')], {'cv_path': (UNKNOWN, 'auto')})
    check(r['plan'][0]['action'] == 'ask', 'file without path asks')
    r = map_fields([field('Graduation date', typ='date')], profile)
    check(r['plan'][0]['date_format'] == 'YYYY-MM-DD', 'date format from type')
    r = map_fields([field('Start date', typ='text', placeholder='DD/MM/YYYY')], {'earliest_start_date': ('01/09/2026', 'auto')})
    check(r['plan'][0]['date_format'] == 'DD/MM/YYYY', 'date format from placeholder')
    r = map_fields([field('Email address', required=True)], {'email': ('alex@example.invalid', 'ask')})
    check(r['summary']['required_unfilled'] == ['Email address'], 'required unfilled listed')
    r = map_fields([field('Please enter your email address')], profile, min_confidence=0.9)
    check(r['plan'][0]['action'] == 'ask', 'below min confidence asks')
    check(r['summary']['counts']['ask'] == 1, 'summary counts')
    r = map_fields([], profile)
    check(r['plan'] == [], 'empty fields gives empty plan')
    check(r['summary']['counts'] == {'fill': 0, 'ask': 0, 'skip': 0}, 'empty counts')
    check(get_profile({}, 'missing') == (UNKNOWN, 'ask'), 'missing profile key is unknown/ask')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.3 stand-alone field mapper')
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
        print('Try: python field_mapper.py --demo')
        print('Or:  python field_mapper.py --selftest')


if __name__ == '__main__':
    main()

# Assumptions:
# - map_fields returns a dict with plan + summary; the brief asked for a list plus a summary.
# - 'Nearest option' is never used: zero or several exact matches always ask.
# - A date field with no placeholder and no date type is treated as unsure.
